"""
APScheduler Configuration - Background job scheduler for FastAPI.

Handles:
- Session cleanup
- Stale user status cleanup
- Old pending messages cleanup
- Redis maintenance tasks
- Notification reminders
- Log file cleanup
"""

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger

from redis_manager.cron_jobs import redis_cron
from config.constants import NotificationConfig
from config.logging_config import get_logger

logger = get_logger(__name__)

# Create scheduler instance
scheduler = AsyncIOScheduler()


# ============== JOB FUNCTIONS ==============

async def job_cleanup_stale_statuses():
    """Clean up stale user statuses (runs every 5 minutes)."""
    try:
        result = redis_cron.cleanup_stale_user_statuses(timeout_minutes=10)
        if result["statuses_updated"] > 0:
            logger.info(f"Cleaned stale statuses: {result}")
    except Exception as e:
        logger.error(f"Error in cleanup_stale_statuses: {e}")


async def job_cleanup_expired_sessions():
    """Clean up expired sessions (runs every hour)."""
    try:
        result = redis_cron.cleanup_expired_sessions()
        if result["sessions_cleaned"] > 0:
            logger.info(f"Cleaned expired sessions: {result}")
    except Exception as e:
        logger.error(f"Error in cleanup_expired_sessions: {e}")


async def job_cleanup_old_pending_messages():
    """Clean up old pending messages (runs daily at 3 AM)."""
    try:
        result = redis_cron.cleanup_old_pending_messages(max_age_days=7)
        if result["messages_removed"] > 0:
            logger.info(f"Cleaned old pending messages: {result}")
    except Exception as e:
        logger.error(f"Error in cleanup_old_pending_messages: {e}")


async def job_log_redis_stats():
    """Log Redis stats (runs every 30 minutes)."""
    try:
        stats = redis_cron.get_redis_stats()
        logger.info(f"Redis stats: {stats}")
    except Exception as e:
        logger.error(f"Error getting Redis stats: {e}")


async def job_send_unread_reminders():
    """Send reminder notifications for unread messages (runs every 15 minutes)."""
    try:
        from services.notification import send_unread_reminder, get_unread_counts_for_user

        # Get users with pending messages
        users_with_pending = redis_cron.get_users_with_pending_messages()

        sent_count = 0
        for user_data in users_with_pending:
            user_id = user_data["user_id"]
            unread_counts = get_unread_counts_for_user(user_id)

            if unread_counts:
                success = await send_unread_reminder(user_id, unread_counts)
                if success:
                    sent_count += 1

        if sent_count > 0:
            logger.info(f"Sent {sent_count} unread reminders")

    except Exception as e:
        logger.error(f"Error in send_unread_reminders: {e}")


async def job_cleanup_old_notifications():
    """Clean up old notifications (runs daily at 4 AM)."""
    try:
        from services.notification import notification_service
        from redis_manager.connection import get_redis

        redis = get_redis()
        pattern = "notification:queue:*"
        cursor = 0
        total_cleaned = 0

        while True:
            cursor, keys = redis.scan(cursor, match=pattern, count=100)
            for key in keys:
                user_id = int(key.split(":")[-1])
                removed = notification_service.remove_old_notifications(
                    user_id, max_age_hours=48
                )
                total_cleaned += removed
            if cursor == 0:
                break

        if total_cleaned > 0:
            logger.info(f"Cleaned {total_cleaned} old notifications")

    except Exception as e:
        logger.error(f"Error in cleanup_old_notifications: {e}")


async def job_cleanup_old_logs():
    """Clean up log files older than 30 days (runs daily at 5 AM)."""
    try:
        from config.logging_config import cleanup_old_logs

        removed = cleanup_old_logs()
        if removed > 0:
            logger.info(f"Cleaned {removed} old log files")

    except Exception as e:
        logger.error(f"Error in cleanup_old_logs: {e}")


# ============== SCHEDULER LIFECYCLE ==============

def register_jobs():
    """Register all scheduled jobs."""

    # Clean stale user statuses - every 5 minutes
    scheduler.add_job(
        job_cleanup_stale_statuses,
        trigger=IntervalTrigger(minutes=5),
        id="cleanup_stale_statuses",
        name="Clean stale user statuses",
        replace_existing=True
    )

    # Clean expired sessions - every hour
    scheduler.add_job(
        job_cleanup_expired_sessions,
        trigger=IntervalTrigger(hours=1),
        id="cleanup_expired_sessions",
        name="Clean expired sessions",
        replace_existing=True
    )

    # Clean old pending messages - daily at 3 AM
    scheduler.add_job(
        job_cleanup_old_pending_messages,
        trigger=CronTrigger(hour=3, minute=0),
        id="cleanup_old_pending_messages",
        name="Clean old pending messages",
        replace_existing=True
    )

    # Log Redis stats - every 30 minutes
    scheduler.add_job(
        job_log_redis_stats,
        trigger=IntervalTrigger(minutes=30),
        id="log_redis_stats",
        name="Log Redis statistics",
        replace_existing=True
    )

    # Send unread message reminders - every 15 minutes
    scheduler.add_job(
        job_send_unread_reminders,
        trigger=IntervalTrigger(minutes=NotificationConfig.FIRST_REMINDER_MINUTES),
        id="send_unread_reminders",
        name="Send unread message reminders",
        replace_existing=True
    )

    # Clean old notifications - daily at 4 AM
    scheduler.add_job(
        job_cleanup_old_notifications,
        trigger=CronTrigger(hour=4, minute=0),
        id="cleanup_old_notifications",
        name="Clean old notifications",
        replace_existing=True
    )

    # Clean old log files - daily at 5 AM
    scheduler.add_job(
        job_cleanup_old_logs,
        trigger=CronTrigger(hour=5, minute=0),
        id="cleanup_old_logs",
        name="Clean old log files (30 days retention)",
        replace_existing=True
    )


def start_scheduler():
    """Start the scheduler with all registered jobs."""
    register_jobs()
    scheduler.start()
    logger.info("APScheduler started with jobs:")
    for job in scheduler.get_jobs():
        logger.info(f"  - {job.name} (ID: {job.id})")


def shutdown_scheduler():
    """Gracefully shutdown the scheduler."""
    if scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("APScheduler shutdown complete")
