"""
WebSocket Event Handlers - Processes incoming WebSocket messages.

Responsibilities:
- Parse and validate incoming messages
- Route events to appropriate handlers
- Coordinate with services, Redis, and connection manager
- Send responses back to clients
- Trigger notifications for offline users
"""

import re
import json
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone
from fastapi import WebSocket

from database import SessionLocal
from models.user import User
from services.chat import (
    get_room_by_id,
    get_membership,
    send_message as db_send_message,
    get_messages
)
from redis_manager import message_queue, pubsub_manager, rate_limiter
from config.constants import WSEvent, WSResponse, ErrorMessage
from config.logging_config import get_logger

from .connection_manager import connection_manager

logger = get_logger(__name__)


class WebSocketHandler:
    """
    Handles WebSocket events for a single connection.

    Each WebSocket connection gets its own handler instance.
    """

    def __init__(self, websocket: WebSocket, user: User, session_id: Optional[str] = None):
        self.websocket = websocket
        self.user = user
        self.user_id = user.id
        self.session_id = session_id
        self._active_rooms: set = set()

    async def handle_message(self, raw_data: str) -> None:
        """
        Parse and route incoming WebSocket message.

        Args:
            raw_data: Raw JSON string from client
        """
        try:
            data = json.loads(raw_data)
        except json.JSONDecodeError:
            await self._send_error(ErrorMessage.WS_INVALID_MESSAGE)
            return

        event = data.get("event")
        payload = data.get("data", {})

        if not event:
            await self._send_error(ErrorMessage.WS_INVALID_MESSAGE)
            return

        # Route to appropriate handler
        handlers = {
            WSEvent.JOIN_ROOM: self._handle_join_room,
            WSEvent.LEAVE_ROOM: self._handle_leave_room,
            WSEvent.SEND_MESSAGE: self._handle_send_message,
            WSEvent.TYPING: self._handle_typing,
            WSEvent.MARK_READ: self._handle_mark_read,
            WSEvent.PING: self._handle_ping,
        }

        handler = handlers.get(event)
        if handler:
            try:
                await handler(payload)
            except Exception as e:
                logger.error(f"Error handling event '{event}': {type(e).__name__}: {e}")
                import traceback
                logger.error(traceback.format_exc())
                await self._send_error(f"Error processing {event}")
        else:
            await self._send_error(f"{ErrorMessage.WS_UNKNOWN_EVENT}: {event}")

    # ============== EVENT HANDLERS ==============

    async def _handle_join_room(self, payload: Dict[str, Any]) -> None:
        """Handle join_room event."""
        room_id = payload.get("room_id")

        if not room_id:
            await self._send_error("room_id is required")
            return

        # Validate membership in DB
        db = SessionLocal()
        try:
            room = get_room_by_id(db, room_id)
            if not room:
                await self._send_error(ErrorMessage.ROOM_NOT_FOUND)
                return

            membership = get_membership(db, room_id, self.user_id)
            if not membership:
                await self._send_error(ErrorMessage.NOT_ROOM_MEMBER)
                return

            # Join room in connection manager
            await connection_manager.join_room(self.user_id, room_id)
            self._active_rooms.add(room_id)

            # Get pending messages for this user
            pending = message_queue.get_pending_messages(self.user_id, limit=50)

            # Get unread count
            unread_count = message_queue.get_unread_count(self.user_id, room_id)

            # Send confirmation
            await self._send_response(WSResponse.ROOM_JOINED, {
                "room_id": room_id,
                "room_name": room.name,
                "room_type": room.type,
                "pending_messages": len(pending),
                "unread_count": unread_count
            })

            # Notify room members that user joined
            await connection_manager.broadcast_to_room(
                room_id,
                {
                    "event": WSResponse.USER_ONLINE,
                    "data": {
                        "user_id": self.user_id,
                        "username": self.user.username,
                        "room_id": room_id
                    }
                },
                exclude_user=self.user_id
            )

        finally:
            db.close()

    async def _handle_leave_room(self, payload: Dict[str, Any]) -> None:
        """Handle leave_room event."""
        room_id = payload.get("room_id")

        if not room_id:
            await self._send_error("room_id is required")
            return

        if room_id not in self._active_rooms:
            await self._send_error("You are not in this room")
            return

        # Leave room in connection manager
        await connection_manager.leave_room(self.user_id, room_id)
        self._active_rooms.discard(room_id)

        # Send confirmation
        await self._send_response(WSResponse.ROOM_LEFT, {
            "room_id": room_id
        })

        # Notify room members
        await connection_manager.broadcast_to_room(
            room_id,
            {
                "event": WSResponse.USER_OFFLINE,
                "data": {
                    "user_id": self.user_id,
                    "username": self.user.username,
                    "room_id": room_id
                }
            }
        )

    async def _handle_send_message(self, payload: Dict[str, Any]) -> None:
        """Handle send_message event."""
        room_id = payload.get("room_id")
        message_text = payload.get("message")

        if not room_id or not message_text:
            await self._send_error("room_id and message are required")
            return

        # Rate limit check (global per user)
        user_limit = rate_limiter.check_message_user(self.user_id)
        if not user_limit.allowed:
            await self._send_error(f"Too many messages. Slow down. Try again in {user_limit.retry_after}s")
            return

        # Rate limit check (per room)
        room_limit = rate_limiter.check_message_room(self.user_id, room_id)
        if not room_limit.allowed:
            await self._send_error(f"Too many messages in this room. Wait {room_limit.retry_after}s")
            return

        # Save to database
        db = SessionLocal()
        try:
            # Validate membership
            membership = get_membership(db, room_id, self.user_id)
            if not membership:
                await self._send_error(ErrorMessage.NOT_ROOM_MEMBER)
                return

            # Get room info for notifications
            room = get_room_by_id(db, room_id)
            room_name = room.name if room else None

            # Save message to PostgreSQL (encrypted)
            message_result = db_send_message(db, room_id, self.user_id, message_text)

            # Message data for broadcasting (plaintext returned from send_message)
            message_data = {
                "message_id": message_result["id"],
                "room_id": room_id,
                "sender_id": self.user_id,
                "sender_name": self.user.username,
                "message": message_text,
                "created_at": message_result["created_at"].isoformat() if hasattr(message_result["created_at"], 'isoformat') else str(message_result["created_at"])
            }

            # Send confirmation to sender
            await self._send_response(WSResponse.MESSAGE_SENT, message_data)

            # Broadcast to room (via Redis for multi-server)
            pubsub_manager.broadcast_new_message(
                room_id=room_id,
                message_id=message_result["id"],
                sender_id=self.user_id,
                message=message_text,
                sender_name=self.user.username
            )

            # Send to ALL online room members (not just those who "joined" via WS)
            await self._broadcast_to_all_room_members(
                db, room_id, message_data
            )

            # Queue for offline users, send notifications, and update unread counts
            await self._queue_and_notify_offline_users(
                db, room_id, room_name, message_result["id"], message_text
            )

            # Check for @mentions and send mention notifications
            await self._handle_mentions(
                db, room_id, room_name, message_result["id"], message_text
            )

        finally:
            db.close()

    async def _handle_typing(self, payload: Dict[str, Any]) -> None:
        """Handle typing indicator event."""
        room_id = payload.get("room_id")
        is_typing = payload.get("is_typing", True)

        if not room_id:
            await self._send_error("room_id is required")
            return

        if room_id not in self._active_rooms:
            return  # Silently ignore if not in room

        # Rate limit typing (throttle to prevent spam)
        typing_limit = rate_limiter.check_typing(self.user_id, room_id)
        if not typing_limit.allowed:
            return  # Silently ignore (throttle)

        # Broadcast typing status via Redis
        pubsub_manager.broadcast_typing(room_id, self.user_id, is_typing)

        # Broadcast locally
        await connection_manager.broadcast_to_room(
            room_id,
            {
                "event": WSResponse.USER_TYPING,
                "data": {
                    "user_id": self.user_id,
                    "username": self.user.username,
                    "room_id": room_id,
                    "is_typing": is_typing
                }
            },
            exclude_user=self.user_id
        )

    async def _handle_mark_read(self, payload: Dict[str, Any]) -> None:
        """Handle mark messages as read event."""
        room_id = payload.get("room_id")

        if not room_id:
            await self._send_error("room_id is required")
            return

        # Reset unread count in Redis
        message_queue.reset_unread(self.user_id, room_id)

        # Send confirmation
        await self._send_response(WSResponse.MESSAGES_READ, {
            "room_id": room_id
        })

    async def _handle_ping(self, payload: Dict[str, Any]) -> None:
        """Handle ping event (keepalive)."""
        await self._send_response(WSResponse.PONG, {
            "timestamp": datetime.now(timezone.utc).isoformat()
        })

    # ============== HELPER METHODS ==============

    async def _broadcast_to_all_room_members(
        self,
        db,
        room_id: int,
        message_data: Dict[str, Any]
    ) -> None:
        """
        Send NEW_MESSAGE to ALL online room members.

        This sends to all members who are connected to WebSocket,
        regardless of whether they've "joined" the room.
        """
        from models.chat_room_user import ChatRoomUser

        # Get all room members except sender
        members = db.query(ChatRoomUser.user_id).filter(
            ChatRoomUser.room_id == room_id,
            ChatRoomUser.user_id != self.user_id
        ).all()

        for member in members:
            member_id = member.user_id

            # Send to online users
            if connection_manager.is_user_online(member_id):
                await connection_manager.send_personal(
                    member_id,
                    {
                        "event": WSResponse.NEW_MESSAGE,
                        "data": message_data
                    }
                )

    async def _queue_and_notify_offline_users(
        self,
        db,
        room_id: int,
        room_name: Optional[str],
        message_id: int,
        message_text: str
    ) -> None:
        """Queue message for offline users and send notifications."""
        from models.chat_room_user import ChatRoomUser
        from services.notification import send_new_message_notification

        # Get all room members except sender
        members = db.query(ChatRoomUser.user_id).filter(
            ChatRoomUser.room_id == room_id,
            ChatRoomUser.user_id != self.user_id
        ).all()

        for member in members:
            member_id = member.user_id

            # Check if user is online
            if not connection_manager.is_user_online(member_id):
                # Queue message for offline user
                message_queue.queue_message(
                    user_id=member_id,
                    room_id=room_id,
                    message_id=message_id,
                    sender_id=self.user_id,
                    message=message_text
                )

                # Send notification to offline user
                try:
                    await send_new_message_notification(
                        recipient_id=member_id,
                        sender_id=self.user_id,
                        sender_name=self.user.username,
                        room_id=room_id,
                        room_name=room_name,
                        message_preview=message_text,
                        message_id=message_id
                    )
                    logger.debug(f"Notification sent to offline user {member_id}")
                except Exception as e:
                    logger.error(f"Failed to send notification to user {member_id}: {e}")

            # Increment unread count for all users except sender
            message_queue.increment_unread(member_id, room_id)

    async def _handle_mentions(
        self,
        db,
        room_id: int,
        room_name: Optional[str],
        message_id: int,
        message_text: str
    ) -> None:
        """Detect @mentions in message and send notifications."""
        from services.notification import send_mention_notification

        # Find all @username mentions in message
        mentions = re.findall(r'@(\w+)', message_text)
        if not mentions:
            return

        # Get mentioned users from database
        mentioned_users = db.query(User).filter(
            User.username.in_(mentions),
            User.deleted_at.is_(None)
        ).all()

        for mentioned_user in mentioned_users:
            # Don't notify yourself
            if mentioned_user.id == self.user_id:
                continue

            try:
                await send_mention_notification(
                    recipient_id=mentioned_user.id,
                    sender_id=self.user_id,
                    sender_name=self.user.username,
                    room_id=room_id,
                    room_name=room_name,
                    message_preview=message_text,
                    message_id=message_id
                )
                logger.debug(f"Mention notification sent to user {mentioned_user.username}")
            except Exception as e:
                logger.error(f"Failed to send mention notification: {e}")

    async def _send_response(self, event: str, data: Dict[str, Any]) -> None:
        """Send a response to the client."""
        try:
            await self.websocket.send_json({
                "event": event,
                "data": data
            })
        except Exception:
            pass  # Connection might be closed

    async def _send_error(self, message: str) -> None:
        """Send an error response to the client."""
        await self._send_response(WSResponse.ERROR, {
            "message": message
        })

    async def on_disconnect(self) -> None:
        """Cleanup when connection closes."""
        # Notify all active rooms that user went offline
        for room_id in self._active_rooms:
            await connection_manager.broadcast_to_room(
                room_id,
                {
                    "event": WSResponse.USER_OFFLINE,
                    "data": {
                        "user_id": self.user_id,
                        "username": self.user.username
                    }
                }
            )

        # Connection manager handles the rest of cleanup
        self._active_rooms.clear()
