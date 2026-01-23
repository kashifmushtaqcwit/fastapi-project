"""
Pub/Sub Manager - Handles real-time message broadcasting via Redis.
Supports multi-server deployment.
"""

import json
from typing import Callable, Optional, Dict, Any
from datetime import datetime, timezone
import threading

from redis_manager.connection import get_redis
from config.constants import RedisKey


class PubSubManager:
    """
    Manages Redis Pub/Sub for real-time broadcasting.

    Features:
    - Room-based message broadcasting
    - User-specific notifications
    - Multi-server support
    - Async message handling (future WebSocket integration)
    """

    def __init__(self):
        self._redis = get_redis()
        self._pubsub = None
        self._subscriptions: Dict[str, Callable] = {}
        self._listener_thread: Optional[threading.Thread] = None
        self._running = False

    def _get_room_channel(self, room_id: int) -> str:
        """Get Redis channel name for room."""
        return RedisKey.ROOM_CHANNEL.format(room_id=room_id)

    def _get_user_channel(self, user_id: int) -> str:
        """Get Redis channel name for user notifications."""
        return RedisKey.USER_CHANNEL.format(user_id=user_id)

    # ============== PUBLISHING ==============

    def publish_to_room(
        self,
        room_id: int,
        event_type: str,
        data: Dict[str, Any],
        sender_id: Optional[int] = None
    ) -> int:
        """
        Publish message to a room channel.

        Args:
            room_id: Room ID
            event_type: Type of event (message, typing, etc.)
            data: Event data
            sender_id: Optional sender ID

        Returns:
            Number of subscribers that received the message
        """
        channel = self._get_room_channel(room_id)

        payload = {
            "event": event_type,
            "room_id": room_id,
            "sender_id": sender_id,
            "data": data,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }

        return self._redis.publish(channel, json.dumps(payload))

    def publish_to_user(
        self,
        user_id: int,
        event_type: str,
        data: Dict[str, Any]
    ) -> int:
        """
        Publish notification to a specific user.

        Args:
            user_id: User ID
            event_type: Type of event
            data: Event data

        Returns:
            Number of subscribers that received the message
        """
        channel = self._get_user_channel(user_id)

        payload = {
            "event": event_type,
            "user_id": user_id,
            "data": data,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }

        return self._redis.publish(channel, json.dumps(payload))

    def broadcast_new_message(
        self,
        room_id: int,
        message_id: int,
        sender_id: int,
        message: str,
        sender_name: Optional[str] = None
    ) -> int:
        """
        Broadcast a new chat message to room.

        Args:
            room_id: Room ID
            message_id: Message ID
            sender_id: Sender user ID
            message: Message content
            sender_name: Optional sender username

        Returns:
            Number of subscribers
        """
        return self.publish_to_room(
            room_id=room_id,
            event_type="new_message",
            data={
                "message_id": message_id,
                "message": message,
                "sender_name": sender_name
            },
            sender_id=sender_id
        )

    def broadcast_typing(self, room_id: int, user_id: int, is_typing: bool) -> int:
        """
        Broadcast typing indicator.

        Args:
            room_id: Room ID
            user_id: User who is typing
            is_typing: True if started typing, False if stopped

        Returns:
            Number of subscribers
        """
        return self.publish_to_room(
            room_id=room_id,
            event_type="typing",
            data={"is_typing": is_typing},
            sender_id=user_id
        )

    def broadcast_user_joined(self, room_id: int, user_id: int, username: str) -> int:
        """
        Broadcast when user joins a room.

        Args:
            room_id: Room ID
            user_id: User ID who joined
            username: Username

        Returns:
            Number of subscribers
        """
        return self.publish_to_room(
            room_id=room_id,
            event_type="user_joined",
            data={
                "user_id": user_id,
                "username": username
            }
        )

    def broadcast_user_left(self, room_id: int, user_id: int, username: str) -> int:
        """
        Broadcast when user leaves a room.

        Args:
            room_id: Room ID
            user_id: User ID who left
            username: Username

        Returns:
            Number of subscribers
        """
        return self.publish_to_room(
            room_id=room_id,
            event_type="user_left",
            data={
                "user_id": user_id,
                "username": username
            }
        )

    # ============== SUBSCRIBING (For WebSocket integration) ==============

    def subscribe_to_room(self, room_id: int, callback: Callable) -> None:
        """
        Subscribe to room channel.

        Args:
            room_id: Room ID
            callback: Function to call when message received
        """
        channel = self._get_room_channel(room_id)
        self._subscribe(channel, callback)

    def subscribe_to_user(self, user_id: int, callback: Callable) -> None:
        """
        Subscribe to user notification channel.

        Args:
            user_id: User ID
            callback: Function to call when notification received
        """
        channel = self._get_user_channel(user_id)
        self._subscribe(channel, callback)

    def unsubscribe_from_room(self, room_id: int) -> None:
        """Unsubscribe from room channel."""
        channel = self._get_room_channel(room_id)
        self._unsubscribe(channel)

    def unsubscribe_from_user(self, user_id: int) -> None:
        """Unsubscribe from user notification channel."""
        channel = self._get_user_channel(user_id)
        self._unsubscribe(channel)

    def _subscribe(self, channel: str, callback: Callable) -> None:
        """Internal subscribe method."""
        if self._pubsub is None:
            self._pubsub = self._redis.pubsub()

        self._subscriptions[channel] = callback
        self._pubsub.subscribe(**{channel: self._handle_message})

    def _unsubscribe(self, channel: str) -> None:
        """Internal unsubscribe method."""
        if self._pubsub and channel in self._subscriptions:
            self._pubsub.unsubscribe(channel)
            del self._subscriptions[channel]

    def _handle_message(self, message: Dict) -> None:
        """Handle incoming Pub/Sub message."""
        if message["type"] == "message":
            channel = message["channel"]
            if channel in self._subscriptions:
                data = json.loads(message["data"])
                self._subscriptions[channel](data)

    def start_listening(self) -> None:
        """Start background listener thread."""
        if not self._running and self._pubsub:
            self._running = True
            self._listener_thread = threading.Thread(
                target=self._listen,
                daemon=True
            )
            self._listener_thread.start()

    def stop_listening(self) -> None:
        """Stop background listener."""
        self._running = False
        if self._pubsub:
            self._pubsub.close()
            self._pubsub = None

    def _listen(self) -> None:
        """Background listener loop."""
        while self._running and self._pubsub:
            try:
                message = self._pubsub.get_message(timeout=1.0)
                if message and message["type"] == "message":
                    self._handle_message(message)
            except Exception:
                if self._running:
                    continue
                break


# Singleton instance
pubsub_manager = PubSubManager()
