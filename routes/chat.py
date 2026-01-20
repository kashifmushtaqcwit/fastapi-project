from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from database import get_db
from schemas.chat import (
    CreateRoomRequest,
    CreateRoomResponse,
    AddUsersRequest,
    AddUsersResponse,
    RoomMembersResponse,
    UserRoomsResponse,
    SendMessageRequest,
    SendMessageResponse,
    GetMessagesResponse,
    MessageResponse
)
from services.chat import (
    create_room,
    add_users_to_room,
    remove_user_from_room,
    leave_room,
    get_user_rooms,
    get_room_members,
    send_message,
    get_messages
)
from utils.auth_dependency import get_current_user
from models.user import User

router = APIRouter(prefix="/chat", tags=["Chat"])


# ============== ROOM ENDPOINTS ==============

@router.post("/rooms", response_model=CreateRoomResponse)
def create_chat_room(
    payload: CreateRoomRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Create a new chat room."""
    return create_room(
        db=db,
        current_user_id=current_user.id,
        room_type=payload.type,
        name=payload.name,
        user_ids=payload.user_ids
    )


@router.get("/rooms", response_model=UserRoomsResponse)
def get_my_rooms(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all rooms for the current user."""
    rooms = get_user_rooms(db, current_user.id)
    return {"rooms": rooms}


@router.post("/rooms/{room_id}/users", response_model=AddUsersResponse)
def add_users(
    room_id: int,
    payload: AddUsersRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Add users to a room (admin only)."""
    return add_users_to_room(
        db=db,
        room_id=room_id,
        admin_id=current_user.id,
        user_ids=payload.user_ids
    )


@router.delete("/rooms/{room_id}/users/{user_id}", response_model=MessageResponse)
def remove_user(
    room_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Remove a user from a room (admin only)."""
    return remove_user_from_room(
        db=db,
        room_id=room_id,
        admin_id=current_user.id,
        user_id=user_id
    )


@router.post("/rooms/{room_id}/leave", response_model=MessageResponse)
def leave_chat_room(
    room_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Leave a chat room."""
    return leave_room(db, room_id, current_user.id)


@router.get("/rooms/{room_id}/members", response_model=RoomMembersResponse)
def get_members(
    room_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all members of a room."""
    members = get_room_members(db, room_id, current_user.id)
    return {"room_id": room_id, "members": members}


# ============== MESSAGE ENDPOINTS ==============

@router.post("/messages", response_model=SendMessageResponse)
def send_chat_message(
    payload: SendMessageRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Send a message to a chat room."""
    return send_message(
        db=db,
        room_id=payload.room_id,
        sender_id=current_user.id,
        message=payload.message
    )


@router.get("/rooms/{room_id}/messages", response_model=GetMessagesResponse)
def fetch_messages(
    room_id: int,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get messages from a chat room."""
    messages = get_messages(db, room_id, current_user.id, page, limit)
    return {
        "room_id": room_id,
        "page": page,
        "limit": limit,
        "messages": messages
    }
