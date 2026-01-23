"""
Redis Cron Jobs - Scheduled cleanup and maintenance tasks.
These jobs should be run periodically (e.g., via celery, APScheduler, or cron).
"""

from datetime import datetime, timezone, timedelta
from typing import List, Dict

from redis_manager.connection import get_redis
from config.constants import RedisKey, RedisExpiry


class RedisCronJobs:
    """
    Scheduled jobs for Redis maintenance.

    Jobs:
    - Clean expired sessions
    - Clean old pending messages
    - Update stale user statuses
    - Generate unread message reminders
    """

    def __init__(self):
        self._redis = get_redis()

    def cleanup_expired_sessions(self) -> Dict[str, int]:
        """
        Clean up expired sessions.
        Note: Redis handles expiry automatically, but this ensures consistency.

        Returns:
            Stats about cleanup
        """
        # Redis TTL handles most expiry, but we can scan for orphaned keys
        pattern = "session:*"
        cursor = 0
        cleaned = 0

        while True:
            cursor, keys = self._redis.scan(cursor, match=pattern, count=100)
            for key in keys:
                ttl = self._redis.ttl(key)
                if ttl == -1:  # No expiry set (shouldn't happen)
                    self._redis.expire(key, RedisExpiry.SESSION)
                    cleaned += 1
            if cursor == 0:
                break

        return {"sessions_cleaned": cleaned}

    def cleanup_stale_user_statuses(self, timeout_minutes: int = 10) -> Dict[str, int]:
        """
        Mark users as offline if their status hasn't been refreshed.

        Args:
            timeout_minutes: Minutes of inactivity before marking offline

        Returns:
            Stats about updates
        """
        pattern = "user:status:*"  #show redis key whoes store user status
        cursor = 0
        updated = 0

        while True:
            cursor, keys = self._redis.scan(cursor, match=pattern, count=100)
            for key in keys:
                ttl = self._redis.ttl(key)
                # If TTL is very low or expired, status is stale
                if ttl < 60:  # Less than 1 minute left
                    # Extract user_id from key
                    user_id = key.split(":")[-1]
                    last_seen_key = RedisKey.USER_LAST_SEEN.format(user_id=user_id)

                    # Set offline and last seen
                    self._redis.set(key, "offline")
                    self._redis.set(
                        last_seen_key,
                        datetime.now(timezone.utc).isoformat()
                    )
                    self._redis.expire(last_seen_key, RedisExpiry.LAST_SEEN)
                    updated += 1

            if cursor == 0:
                break

        return {"statuses_updated": updated}
    
    ##just tell us how much pending sms of users
    def get_users_with_pending_messages(self) -> List[Dict]:
        """
        Get list of users with pending messages (for reminder notifications).

        Returns:
            List of user_ids with pending message counts
        """
        pattern = "chat:pending:*"
        cursor = 0
        users = []

        while True:
            cursor, keys = self._redis.scan(cursor, match=pattern, count=100)
            for key in keys:
                user_id = key.split(":")[-1]
                count = self._redis.llen(key)  #count the msg for every users
                if count > 0:                    #empty queue ignore
                    users.append({
                        "user_id": int(user_id),
                        "pending_count": count
                    })
            if cursor == 0:
                break

        return users

    def cleanup_old_pending_messages(self, max_age_days: int = 7) -> Dict[str, int]:
        """
        Remove pending messages older than max_age_days.

        Args:
            max_age_days: Maximum age in days

        Returns:
            Stats about cleanup
        """
        import json

        pattern = "chat:pending:*"
        cursor = 0
        total_removed = 0
        cutoff = datetime.now(timezone.utc) - timedelta(days=max_age_days)

        while True:
            cursor, keys = self._redis.scan(cursor, match=pattern, count=100)
            for key in keys:
                messages = self._redis.lrange(key, 0, -1)
                to_remove = []

                for msg in messages:
                    try:
                        data = json.loads(msg)
                        queued_at = datetime.fromisoformat(data.get("queued_at", ""))
                        if queued_at < cutoff:
                            to_remove.append(msg)
                    except (json.JSONDecodeError, ValueError):
                        to_remove.append(msg)  # Remove invalid entries

                for msg in to_remove:
                    self._redis.lrem(key, 1, msg)
                    total_removed += 1

            if cursor == 0:
                break

        return {"messages_removed": total_removed}

    def get_redis_stats(self) -> Dict[str, int]:
        """
        Get Redis usage statistics.

        Returns:
            Dict with various stats
        """
        info = self._redis.info()

        # Count keys by type
        session_count = len(list(self._redis.scan_iter(match="session:*", count=100)))
        user_session_count = len(list(self._redis.scan_iter(match="user:session:*", count=100)))
        pending_queues = len(list(self._redis.scan_iter(match="chat:pending:*", count=100)))
        online_users = len(list(self._redis.scan_iter(match="user:status:*", count=100)))

        return {
            "total_keys": info.get("db0", {}).get("keys", 0) if isinstance(info.get("db0"), dict) else 0,
            "memory_used_mb": round(info.get("used_memory", 0) / (1024 * 1024), 2),
            "connected_clients": info.get("connected_clients", 0),
            "session_keys": session_count,
            "user_session_keys": user_session_count,
            "pending_message_queues": pending_queues,
            "online_user_statuses": online_users
        }

    def run_all_cleanup_jobs(self) -> Dict[str, Dict]:
        """
        Run all cleanup jobs.

        Returns:
            Combined stats from all jobs
        """
        return {
            "expired_sessions": self.cleanup_expired_sessions(),
            "stale_statuses": self.cleanup_stale_user_statuses(),
            "old_messages": self.cleanup_old_pending_messages()
        }


# Singleton instance
redis_cron = RedisCronJobs()
