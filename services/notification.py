"""
Notification Service - Handles all notification operations.

This service manages:
- Creating notifications
- Retrieving notifications
- Updating notification status
- Delivering notifications via WebSocket
- Notification cooldown/rate limiting
"""

import json
import uuid
import logging
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

from redis_manager.connection import get_redis
from config.constants import (
    RedisKey,
    RedisExpiry,
    NotificationType,
    NotificationPriority,
    NotificationStatus,
    NotificationChannel,
)

logger = logging.getLogger(__name__)


class NotificationService:
    """Centralized notification service."""

    def __init__(self):
        self._redis = get_redis()

    # ============== CREATE NOTIFICATIONS ==============

    def create(
        self,
        user_id: int,
        notification_type: str,
        title: str,
        body: str,
        data: Optional[Dict[str, Any]] = None,
        priority: str = NotificationPriority.NORMAL,
        channel: str = NotificationChannel.IN_APP,
    ) -> Dict[str, Any]:
        """Create and queue a new notification."""
        notification = {
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "type": notification_type,
            "title": title,
            "body": body,
            "data": data or {},
            "priority": priority,
            "channel": channel,
            "status": NotificationStatus.PENDING,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "sent_at": None,
            "read_at": None,
        }

        queue_key = RedisKey.NOTIFICATION_QUEUE.format(user_id=user_id)
        self._redis.lpush(queue_key, json.dumps(notification))
        self._redis.expire(queue_key, RedisExpiry.NOTIFICATION_QUEUE)

        return notification

    # ============== RETRIEVE NOTIFICATIONS ==============

    def get_pending_notifications(self, user_id: int, limit: int = 50) -> List[Dict]:
        """Get pending notifications for a user."""
        queue_key = RedisKey.NOTIFICATION_QUEUE.format(user_id=user_id)
        raw_list = self._redis.lrange(queue_key, 0, limit - 1)

        notifications = []
        for raw in raw_list:
            try:
                notifications.append(json.loads(raw))
            except json.JSONDecodeError:
                continue

        return notifications

    def get_notification_count(self, user_id: int) -> int:
        """Get count of pending notifications."""
        queue_key = RedisKey.NOTIFICATION_QUEUE.format(user_id=user_id)
        return self._redis.llen(queue_key)

    # ============== UPDATE STATUS ==============

    def mark_as_sent(self, user_id: int, notification_id: str) -> bool:
        """Mark notification as sent."""
        return self._update_status(user_id, notification_id, NotificationStatus.SENT, "sent_at")

    def mark_as_read(self, user_id: int, notification_id: str) -> bool:
        """Mark notification as read and remove from queue."""
        queue_key = RedisKey.NOTIFICATION_QUEUE.format(user_id=user_id)
        raw_list = self._redis.lrange(queue_key, 0, -1)

        for raw in raw_list:
            try:
                notification = json.loads(raw)
                if notification.get("id") == notification_id:
                    # Remove notification completely (don't re-add)
                    self._redis.lrem(queue_key, 1, raw)
                    return True
            except json.JSONDecodeError:
                continue

        return False

    def mark_all_as_read(self, user_id: int) -> int:
        """Mark all notifications as read (clears the queue)."""
        queue_key = RedisKey.NOTIFICATION_QUEUE.format(user_id=user_id)
        count = self._redis.llen(queue_key)
        self._redis.delete(queue_key)
        return count

    def _update_status(self, user_id: int, notification_id: str, status: str, time_field: str) -> bool:
        """Update notification status."""
        queue_key = RedisKey.NOTIFICATION_QUEUE.format(user_id=user_id)
        raw_list = self._redis.lrange(queue_key, 0, -1)

        for raw in raw_list:
            try:
                notification = json.loads(raw)
                if notification.get("id") == notification_id:
                    notification["status"] = status
                    notification[time_field] = datetime.now(timezone.utc).isoformat()
                    self._redis.lrem(queue_key, 1, raw)
                    self._redis.rpush(queue_key, json.dumps(notification))
                    return True
            except json.JSONDecodeError:
                continue

        return False

    # ============== CLEANUP ==============

    def clear_notifications(self, user_id: int) -> int:
        """Clear all notifications for a user."""
        queue_key = RedisKey.NOTIFICATION_QUEUE.format(user_id=user_id)
        count = self._redis.llen(queue_key)
        self._redis.delete(queue_key)
        return count

    def remove_old_notifications(self, user_id: int, max_age_hours: int = 48) -> int:
        """Remove notifications older than max_age_hours."""
        from datetime import timedelta

        queue_key = RedisKey.NOTIFICATION_QUEUE.format(user_id=user_id)
        raw_list = self._redis.lrange(queue_key, 0, -1)
        cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_hours)
        removed = 0

        for raw in raw_list:
            try:
                notification = json.loads(raw)
                created_at = datetime.fromisoformat(notification.get("created_at", ""))
                if created_at < cutoff:
                    self._redis.lrem(queue_key, 1, raw)
                    removed += 1
            except (json.JSONDecodeError, ValueError):
                self._redis.lrem(queue_key, 1, raw)
                removed += 1

        return removed

    # ============== COOLDOWN ==============

    def can_send(self, user_id: int, room_id: int) -> bool:
        """Check if notification can be sent (cooldown check)."""
        sent_key = RedisKey.NOTIFICATION_SENT.format(user_id=user_id, room_id=room_id)
        return not self._redis.exists(sent_key)

    def set_cooldown(self, user_id: int, room_id: int) -> None:
        """Set cooldown after sending notification."""
        sent_key = RedisKey.NOTIFICATION_SENT.format(user_id=user_id, room_id=room_id)
        self._redis.set(sent_key, "1")
        self._redis.expire(sent_key, RedisExpiry.NOTIFICATION_COOLDOWN)

    # ============== DELIVERY ==============

    async def deliver(self, user_id: int, notification: Dict[str, Any]) -> bool:
        """Deliver notification via WebSocket."""
        try:
            from websocket.connection_manager import connection_manager

            if not connection_manager.is_user_online(user_id):
                return False

            message = {
                "event": "notification",
                "data": {
                    "id": notification.get("id"),
                    "type": notification.get("type"),
                    "title": notification.get("title"),
                    "body": notification.get("body"),
                    "data": notification.get("data", {}),
                    "priority": notification.get("priority"),
                    "created_at": notification.get("created_at"),
                }
            }

            sent = await connection_manager.send_personal(user_id, message)
            if sent > 0:
                self.mark_as_sent(user_id, notification.get("id", ""))
                return True

            return False

        except Exception as e:
            logger.error(f"Failed to deliver notification to user {user_id}: {e}")
            return False

    async def deliver_pending(self, user_id: int, limit: int = 50) -> Dict[str, int]:
        """Deliver all pending notifications for a user."""
        pending = self.get_pending_notifications(user_id, limit)
        delivered = 0
        failed = 0

        for notification in pending:
            if notification.get("status") == NotificationStatus.PENDING:
                success = await self.deliver(user_id, notification)
                if success:
                    delivered += 1
                else:
                    failed += 1

        return {"delivered": delivered, "failed": failed}


# Singleton instance
notification_service = NotificationService()


# ============== NOTIFICATION SENDERS ==============

async def send_new_message_notification(
    recipient_id: int,
    sender_id: int,
    sender_name: str,
    room_id: int,
    room_name: Optional[str],
    message_preview: str,
    message_id: int,
) -> bool:
    """Send notification for a new message."""
    if not notification_service.can_send(recipient_id, room_id):
        return False

    preview = message_preview[:97] + "..." if len(message_preview) > 100 else message_preview
    title = f"{sender_name} in {room_name}" if room_name else f"New message from {sender_name}"

    notification = notification_service.create(
        user_id=recipient_id,
        notification_type=NotificationType.NEW_MESSAGE,
        title=title,
        body=preview,
        data={"room_id": room_id, "sender_id": sender_id, "message_id": message_id},
    )

    result = await notification_service.deliver(recipient_id, notification)
    notification_service.set_cooldown(recipient_id, room_id)
    return result


async def send_unread_reminder(user_id: int, unread_counts: Dict[int, int]) -> bool:
    """Send reminder for unread messages."""
    total = sum(unread_counts.values())
    room_count = len(unread_counts)

    if total == 0:
        return False

    title = "You have unread messages"
    body = f"{total} unread message(s) in {room_count} conversation(s)"

    notification = notification_service.create(
        user_id=user_id,
        notification_type=NotificationType.UNREAD_REMINDER,
        title=title,
        body=body,
        data={"total_unread": total, "room_count": room_count, "rooms": unread_counts},
        priority=NotificationPriority.LOW,
    )

    return await notification_service.deliver(user_id, notification)


async def send_room_invite_notification(
    recipient_id: int,
    inviter_id: int,
    inviter_name: str,
    room_id: int,
    room_name: Optional[str],
) -> bool:
    """Send notification when user is added to a room."""
    # Check if room invite notification already exists for this room
    existing = notification_service.get_pending_notifications(recipient_id, limit=100)
    for notif in existing:
        if (notif.get("type") == NotificationType.ROOM_INVITE and
            notif.get("data", {}).get("room_id") == room_id):
            # Already sent notification for this room, skip
            return False

    notification = notification_service.create(
        user_id=recipient_id,
        notification_type=NotificationType.ROOM_INVITE,
        title="You've been added to a chat",
        body=f"{inviter_name} added you to {room_name or 'a conversation'}",
        data={"room_id": room_id, "inviter_id": inviter_id},
    )

    return await notification_service.deliver(recipient_id, notification)


async def send_mention_notification(
    recipient_id: int,
    sender_id: int,
    sender_name: str,
    room_id: int,
    room_name: Optional[str],
    message_preview: str,
    message_id: int,
) -> bool:
    """Send notification when user is mentioned."""
    preview = message_preview[:97] + "..." if len(message_preview) > 100 else message_preview

    notification = notification_service.create(
        user_id=recipient_id,
        notification_type=NotificationType.MENTION,
        title=f"{sender_name} mentioned you",
        body=preview,
        data={"room_id": room_id, "sender_id": sender_id, "message_id": message_id},
        priority=NotificationPriority.HIGH,
    )

    return await notification_service.deliver(recipient_id, notification)


# ============== HELPER FUNCTIONS ==============

def get_unread_counts_for_user(user_id: int) -> Dict[int, int]:
    """Get unread message counts per room for a user."""
    redis = get_redis()
    pattern = f"unread:{user_id}:*"
    unread_counts = {}

    cursor = 0
    while True:
        cursor, keys = redis.scan(cursor, match=pattern, count=100)
        for key in keys:
            room_id = int(key.split(":")[-1])
            count = int(redis.get(key) or 0)
            if count > 0:
                unread_counts[room_id] = count
        if cursor == 0:
            break

    return unread_counts
