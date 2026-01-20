from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from typing import Optional, List

from models.chat_room import ChatRoom
from models.chat_room_user import ChatRoomUser
from models.chat_message import ChatMessage
from models.user import User
from config.constants import RoomType, RoomRole, ErrorMessage
from config.logging_config import get_logger

logger = get_logger(__name__)


# ============== VALIDATION HELPERS ==============

def validate_users_exist(db: Session, user_ids: List[int]) -> None:
    """Validate that all user IDs exist in the database."""
    existing_users = db.query(User.id).filter(
        User.id.in_(user_ids),
        User.deleted_at.is_(None)
    ).all()
    existing_ids = {u.id for u in existing_users}
    missing_ids = set(user_ids) - existing_ids
    if missing_ids:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{ErrorMessage.USERS_NOT_FOUND}: {list(missing_ids)}"
        )


def get_room_by_id(db: Session, room_id: int) -> ChatRoom | None:
    """Get room by ID."""
    return db.query(ChatRoom).filter(ChatRoom.id == room_id).first()


def validate_room_exists(db: Session, room_id: int) -> ChatRoom:
    """Validate that a room exists and return it."""
    room = get_room_by_id(db, room_id)
    if not room:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=ErrorMessage.ROOM_NOT_FOUND
        )
    return room


def get_membership(db: Session, room_id: int, user_id: int) -> ChatRoomUser | None:
    """Get user's membership in a room."""
    return db.query(ChatRoomUser).filter(
        ChatRoomUser.room_id == room_id,
        ChatRoomUser.user_id == user_id
    ).first()


def validate_room_membership(db: Session, room_id: int, user_id: int) -> ChatRoomUser:
    """Validate that a user is a member of the room."""
    membership = get_membership(db, room_id, user_id)
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=ErrorMessage.NOT_ROOM_MEMBER
        )
    return membership


def validate_room_admin(db: Session, room_id: int, user_id: int) -> ChatRoomUser:
    """Validate that a user is an admin of the room."""
    membership = validate_room_membership(db, room_id, user_id)
    if membership.role != RoomRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=ErrorMessage.NOT_ROOM_ADMIN
        )
    return membership


# ============== ROOM OPERATIONS ==============

def create_room(db: Session, current_user_id: int, room_type: str, name: Optional[str], user_ids: List[int]) -> ChatRoom:
    """Create a new chat room with the current user as admin."""
    if room_type not in RoomType.all():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=ErrorMessage.INVALID_ROOM_TYPE
        )

    all_user_ids = list(set(user_ids + [current_user_id]))
    validate_users_exist(db, all_user_ids)

    if room_type == RoomType.PRIVATE and len(all_user_ids) != 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=ErrorMessage.PRIVATE_ROOM_USER_LIMIT
        )

    # Get inviter info for notifications
    inviter = db.query(User).filter(User.id == current_user_id).first()

    room = ChatRoom(
        type=room_type,
        name=name,
        created_by=current_user_id
    )
    db.add(room)
    db.commit()
    db.refresh(room)

    db.add(ChatRoomUser(
        room_id=room.id,
        user_id=current_user_id,
        role=RoomRole.ADMIN
    ))

    # Track users to notify
    users_to_notify = []

    for uid in user_ids:
        if uid != current_user_id:
            db.add(ChatRoomUser(
                room_id=room.id,
                user_id=uid,
                role=RoomRole.MEMBER
            ))
            users_to_notify.append(uid)

    db.commit()

    # Send room invite notifications to added users
    _send_room_invite_notifications(
        recipient_ids=users_to_notify,
        inviter_id=current_user_id,
        inviter_name=inviter.username if inviter else "Someone",
        room_id=room.id,
        room_name=name
    )

    return room


def add_users_to_room(db: Session, room_id: int, admin_id: int, user_ids: List[int]) -> dict:
    """Add users to a room (admin only)."""
    room = validate_room_exists(db, room_id)
    validate_room_admin(db, room_id, admin_id)

    if room.type == RoomType.PRIVATE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot add users to a private room"
        )

    validate_users_exist(db, user_ids)

    # Get inviter info for notifications
    inviter = db.query(User).filter(User.id == admin_id).first()

    added_users = []
    already_members = []

    for uid in user_ids:
        existing = get_membership(db, room_id, uid)
        if existing:
            already_members.append(uid)
        else:
            db.add(ChatRoomUser(
                room_id=room_id,
                user_id=uid,
                role=RoomRole.MEMBER
            ))
            added_users.append(uid)

    db.commit()

    # Send room invite notifications to newly added users
    if added_users:
        _send_room_invite_notifications(
            recipient_ids=added_users,
            inviter_id=admin_id,
            inviter_name=inviter.username if inviter else "Someone",
            room_id=room_id,
            room_name=room.name
        )

    return {
        "added_users": added_users,
        "already_members": already_members
    }


def remove_user_from_room(db: Session, room_id: int, admin_id: int, user_id: int) -> dict:
    """Remove a user from a room (admin only)."""
    validate_room_exists(db, room_id)
    validate_room_admin(db, room_id, admin_id)

    if admin_id == user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=ErrorMessage.CANNOT_REMOVE_SELF
        )

    membership = get_membership(db, room_id, user_id)
    if not membership:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=ErrorMessage.USER_NOT_FOUND
        )

    if membership.role == RoomRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=ErrorMessage.CANNOT_REMOVE_ADMIN
        )

    db.delete(membership)
    db.commit()

    return {"message": "User removed from room successfully"}


def leave_room(db: Session, room_id: int, user_id: int) -> dict:
    """Leave a chat room."""
    validate_room_exists(db, room_id)
    membership = validate_room_membership(db, room_id, user_id)

    if membership.role == RoomRole.ADMIN:
        admin_count = db.query(ChatRoomUser).filter(
            ChatRoomUser.room_id == room_id,
            ChatRoomUser.role == RoomRole.ADMIN
        ).count()

        if admin_count == 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=ErrorMessage.ADMIN_CANNOT_LEAVE
            )

    db.delete(membership)
    db.commit()

    return {"message": "You have left the room successfully"}


def get_user_rooms(db: Session, user_id: int) -> List[ChatRoom]:
    """Get all rooms for a user."""
    room_ids = db.query(ChatRoomUser.room_id).filter(
        ChatRoomUser.user_id == user_id
    ).all()

    room_ids = [r.room_id for r in room_ids]

    return db.query(ChatRoom).filter(
        ChatRoom.id.in_(room_ids)
    ).all()


def get_room_members(db: Session, room_id: int, user_id: int) -> List[dict]:
    """Get all members of a room (only if user is a member)."""
    validate_room_exists(db, room_id)
    validate_room_membership(db, room_id, user_id)

    members = db.query(ChatRoomUser, User).join(
        User, ChatRoomUser.user_id == User.id
    ).filter(
        ChatRoomUser.room_id == room_id
    ).all()

    return [
        {
            "user_id": member.ChatRoomUser.user_id,
            "username": member.User.username,
            "role": member.ChatRoomUser.role,
            "joined_at": member.ChatRoomUser.joined_at
        }
        for member in members
    ]


# ============== MESSAGE OPERATIONS ==============

def send_message(db: Session, room_id: int, sender_id: int, message: str) -> ChatMessage:
    """Send a message to a chat room (only if user is a member)."""
    validate_room_exists(db, room_id)
    validate_room_membership(db, room_id, sender_id)

    message_obj = ChatMessage(
        room_id=room_id,
        sender_id=sender_id,
        message=message
    )
    db.add(message_obj)
    db.commit()
    db.refresh(message_obj)
    return message_obj


def get_messages(db: Session, room_id: int, user_id: int, page: int, limit: int) -> List[ChatMessage]:
    """Get messages from a chat room (only if user is a member)."""
    validate_room_exists(db, room_id)
    validate_room_membership(db, room_id, user_id)

    offset = (page - 1) * limit
    return db.query(ChatMessage)\
        .filter(ChatMessage.room_id == room_id)\
        .order_by(ChatMessage.created_at.desc())\
        .offset(offset)\
        .limit(limit)\
        .all()


# ============== NOTIFICATION HELPERS ==============

def _send_room_invite_notifications(
    recipient_ids: List[int],
    inviter_id: int,
    inviter_name: str,
    room_id: int,
    room_name: Optional[str]
) -> None:
    """Send room invite notifications to users (runs in background)."""
    import asyncio
    from services.notification import send_room_invite_notification

    async def send_notifications():
        for recipient_id in recipient_ids:
            try:
                await send_room_invite_notification(
                    recipient_id=recipient_id,
                    inviter_id=inviter_id,
                    inviter_name=inviter_name,
                    room_id=room_id,
                    room_name=room_name
                )
                logger.debug(f"Room invite notification sent to user {recipient_id}")
            except Exception as e:
                logger.error(f"Failed to send room invite notification to user {recipient_id}: {e}")

    # Run notifications in background
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.create_task(send_notifications())
        else:
            loop.run_until_complete(send_notifications())
    except RuntimeError:
        # No event loop, create new one
        asyncio.run(send_notifications())
