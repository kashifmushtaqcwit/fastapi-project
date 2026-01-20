"""Notification schemas for request/response validation."""

from typing import Optional, Dict, Any, List
from datetime import datetime
from pydantic import BaseModel

from config.constants import (
    NotificationType,
    NotificationPriority,
    NotificationStatus,
    NotificationChannel,
)


# ============== BASE SCHEMAS ==============

class NotificationBase(BaseModel):
    """Base notification schema."""
    type: str
    title: str
    body: str
    priority: str = NotificationPriority.NORMAL
    data: Optional[Dict[str, Any]] = None


# ============== RESPONSE SCHEMAS ==============

class NotificationResponse(BaseModel):
    """Single notification response."""
    id: str
    user_id: int
    type: str
    title: str
    body: str
    data: Dict[str, Any]
    priority: str
    channel: str
    status: str
    created_at: str
    sent_at: Optional[str] = None
    read_at: Optional[str] = None

    class Config:
        from_attributes = True


class NotificationListResponse(BaseModel):
    """List of notifications response."""
    notifications: List[NotificationResponse]
    count: int
    total: int


class NotificationCountResponse(BaseModel):
    """Notification count response."""
    count: int


class NotificationActionResponse(BaseModel):
    """Response for notification actions."""
    message: str
    count: Optional[int] = None


# ============== REQUEST SCHEMAS ==============

class MarkReadRequest(BaseModel):
    """Mark notification as read request."""
    notification_id: str


# ============== INTERNAL SCHEMAS (for service layer) ==============

class CreateNotificationData(BaseModel):
    """Data for creating a notification."""
    user_id: int
    type: str
    title: str
    body: str
    data: Optional[Dict[str, Any]] = None
    priority: str = NotificationPriority.NORMAL
    channel: str = NotificationChannel.IN_APP


class NewMessageNotificationData(BaseModel):
    """Data for new message notification."""
    recipient_id: int
    sender_id: int
    sender_name: str
    room_id: int
    room_name: Optional[str] = None
    message_preview: str
    message_id: int


class UnreadReminderData(BaseModel):
    """Data for unread reminder notification."""
    user_id: int
    unread_counts: Dict[int, int]  # room_id -> count


class RoomInviteNotificationData(BaseModel):
    """Data for room invite notification."""
    recipient_id: int
    inviter_id: int
    inviter_name: str
    room_id: int
    room_name: Optional[str] = None


class MentionNotificationData(BaseModel):
    """Data for mention notification."""
    recipient_id: int
    sender_id: int
    sender_name: str
    room_id: int
    room_name: Optional[str] = None
    message_preview: str
    message_id: int
