"""Notification Routes - API endpoints for notification management."""

from fastapi import APIRouter, Depends, HTTPException, status

from models.user import User
from utils.auth_dependency import get_current_user
from services.notification import notification_service
from schemas.notification import (
    NotificationListResponse,
    NotificationCountResponse,
    NotificationActionResponse,
    NotificationResponse,
)

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=NotificationListResponse)
def get_notifications(
    limit: int = 50,
    current_user: User = Depends(get_current_user)
):
    """Get pending notifications for current user."""
    notifications = notification_service.get_pending_notifications(
        user_id=current_user.id,
        limit=limit
    )
    total = notification_service.get_notification_count(current_user.id)

    return NotificationListResponse(
        notifications=notifications,
        count=len(notifications),
        total=total
    )


@router.get("/count", response_model=NotificationCountResponse)
def get_notification_count(
    current_user: User = Depends(get_current_user)
):
    """Get count of pending notifications."""
    count = notification_service.get_notification_count(current_user.id)
    return NotificationCountResponse(count=count)


@router.post("/{notification_id}/read", response_model=NotificationActionResponse)
def mark_notification_read(
    notification_id: str,
    current_user: User = Depends(get_current_user)
):
    """Mark a notification as read."""
    success = notification_service.mark_as_read(
        user_id=current_user.id,
        notification_id=notification_id
    )

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Notification not found"
        )

    return NotificationActionResponse(message="Notification marked as read")


@router.post("/read-all", response_model=NotificationActionResponse)
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user)
):
    """Mark all notifications as read."""
    count = notification_service.mark_all_as_read(current_user.id)
    return NotificationActionResponse(
        message="All notifications marked as read",
        count=count
    )


@router.delete("", response_model=NotificationActionResponse)
def clear_all_notifications(
    current_user: User = Depends(get_current_user)
):
    """Clear all notifications for current user."""
    count = notification_service.clear_notifications(current_user.id)
    return NotificationActionResponse(
        message="All notifications cleared",
        count=count
    )
