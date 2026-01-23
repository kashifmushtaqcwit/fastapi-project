"""
Message Queue - Handles pending message delivery in Redis.
Ensures messages are not lost if WebSocket connection fails.
"""

import json
from datetime import datetime, timezone
from typing import Optional, List, Dict

from redis_manager.connection import get_redis
from config.constants import RedisKey, RedisExpiry


class MessageQueue:
    """
    Manages message queue in Redis for fail-safe delivery.

    Features:
    - Queue messages for offline users
    - FIFO order guarantee
    - Auto-expiry for old messages
    - Batch delivery on reconnect
    """

    def __init__(self):
        self._redis = get_redis()

    def _get_queue_key(self, user_id: int) -> str:
        """Get Redis key for user's message queue."""
        return RedisKey.PENDING_MESSAGES.format(user_id=user_id)

    def _get_unread_key(self, user_id: int, room_id: int) -> str:
        """Get Redis key for unread count."""
        return RedisKey.UNREAD_COUNT.format(user_id=user_id, room_id=room_id)

    def queue_message(
        self,
        user_id: int,
        room_id: int,
        message_id: int,
        sender_id: int,
        message: str
    ) -> None:
        """
        Add message to user's pending queue.

        Args:
            user_id: Recipient user ID
            room_id: Chat room ID
            message_id: Message ID from database
            sender_id: Sender user ID
            message: Message content
        """
        queue_key = self._get_queue_key(user_id)

        message_data = {
            "message_id": message_id,
            "room_id": room_id,
            "sender_id": sender_id,
            "message": message,
            "queued_at": datetime.now(timezone.utc).isoformat()
        }

        # Add to end of list (FIFO)
        self._redis.rpush(queue_key, json.dumps(message_data))
        self._redis.expire(queue_key, RedisExpiry.PENDING_MESSAGE)

        # NOTE: Don't increment unread here!
        # Unread count is handled by _queue_and_notify_offline_users in handlers.py
        # to avoid double counting

    def get_pending_messages(self, user_id: int, limit: int = 100) -> List[Dict]:
        """
        Get pending messages for user without removing them.

        Args:
            user_id: User ID
            limit: Max messages to fetch

        Returns:
            List of message dicts
        """
        queue_key = self._get_queue_key(user_id)
        messages = self._redis.lrange(queue_key, 0, limit - 1)

        return [json.loads(msg) for msg in messages]

    def deliver_messages(self, user_id: int, count: int = 0) -> List[Dict]:
        """
        Get and remove pending messages (on successful delivery).

        Args:
            user_id: User ID
            count: Number of messages to deliver (0 = all)

        Returns:
            List of delivered message dicts
        """
        queue_key = self._get_queue_key(user_id)

        if count == 0:
            # Get all messages
            messages = self._redis.lrange(queue_key, 0, -1)
            self._redis.delete(queue_key)
        else:
            # Get specific count
            messages = []
            for _ in range(count):
                msg = self._redis.lpop(queue_key)
                if msg:
                    messages.append(msg)
                else:
                    break

        return [json.loads(msg) for msg in messages]

    def get_pending_count(self, user_id: int) -> int:
        """
        Get count of pending messages for user.

        Args:
            user_id: User ID

        Returns:
            Number of pending messages
        """
        queue_key = self._get_queue_key(user_id)
        return self._redis.llen(queue_key)

    def clear_queue(self, user_id: int) -> int:
        """
        Clear all pending messages for user.

        Args:
            user_id: User ID

        Returns:
            Number of messages cleared
        """
        queue_key = self._get_queue_key(user_id)
        count = self._redis.llen(queue_key)
        self._redis.delete(queue_key)
        return count

    # ============== UNREAD COUNTS ==============

    def increment_unread(self, user_id: int, room_id: int) -> int:
        """
        Increment unread message count for user in room.

        Args:
            user_id: User ID
            room_id: Room ID

        Returns:
            New unread count
        """
        unread_key = self._get_unread_key(user_id, room_id)
        count = self._redis.incr(unread_key)
        self._redis.expire(unread_key, RedisExpiry.PENDING_MESSAGE)
        return count

    def get_unread_count(self, user_id: int, room_id: int) -> int:
        """
        Get unread message count for user in room.

        Args:
            user_id: User ID
            room_id: Room ID

        Returns:
            Unread count
        """
        unread_key = self._get_unread_key(user_id, room_id)
        count = self._redis.get(unread_key)
        return int(count) if count else 0

    def reset_unread(self, user_id: int, room_id: int) -> None:
        """
        Reset unread count (when user reads messages).

        Args:
            user_id: User ID
            room_id: Room ID
        """
        unread_key = self._get_unread_key(user_id, room_id)
        self._redis.delete(unread_key)

    def get_all_unread_counts(self, user_id: int, room_ids: List[int]) -> Dict[int, int]:
        """
        Get unread counts for multiple rooms.

        Args:
            user_id: User ID
            room_ids: List of room IDs

        Returns:
            Dict mapping room_id to unread count
        """
        result = {}
        for room_id in room_ids:
            result[room_id] = self.get_unread_count(user_id, room_id)
        return result


# Singleton instance
message_queue = MessageQueue()
