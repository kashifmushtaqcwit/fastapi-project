"""
Session Manager - Handles user sessions in Redis.
Supports multi-device login and session tracking.
"""

import uuid
from datetime import datetime, timezone
from typing import Optional, List, Dict

from redis_manager.connection import get_redis
from config.constants import RedisKey, RedisExpiry, UserStatus


class SessionManager:
    """
    Manages user sessions in Redis.

    Features:
    - Multi-device support (multiple sessions per user)
    - Session metadata storage
    - Device tracking
    - Session cleanup
    """

    def __init__(self):
        self._redis = get_redis()

    def _get_session_key(self, user_id: int) -> str:
        """Get Redis key for user's session set."""
        return RedisKey.USER_SESSION.format(user_id=user_id)

    def _get_session_data_key(self, session_id: str) -> str:
        """Get Redis key for session data."""
        return RedisKey.SESSION_DATA.format(session_id=session_id)

    def create_session(
        self,
        user_id: int,
        device_info: Optional[str] = None,
        ip_address: Optional[str] = None
    ) -> str:
        """
        Create a new session for user.

        Args:
            user_id: User ID
            device_info: Device/browser info
            ip_address: Client IP address

        Returns:
            session_id: Unique session identifier
        """
        session_id = str(uuid.uuid4())
        session_key = self._get_session_key(user_id)
        session_data_key = self._get_session_data_key(session_id)

        # Session metadata
        session_data = {
            "user_id": str(user_id),
            "session_id": session_id,
            "device_info": device_info or "unknown",
            "ip_address": ip_address or "unknown",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "last_activity": datetime.now(timezone.utc).isoformat()
        }

        # Store session ID in user's session set
        self._redis.sadd(session_key, session_id)
        self._redis.expire(session_key, RedisExpiry.SESSION)

        # Store session metadata
        self._redis.hset(session_data_key, mapping=session_data)
        self._redis.expire(session_data_key, RedisExpiry.SESSION)

        # Update user status to online
        self._set_user_online(user_id)

        return session_id

    def validate_session(self, user_id: int, session_id: str) -> bool:
        """
        Validate if session exists and belongs to user.

        Args:
            user_id: User ID
            session_id: Session ID to validate

        Returns:
            True if valid, False otherwise
        """
        session_key = self._get_session_key(user_id)
        return self._redis.sismember(session_key, session_id)

    def get_session(self, session_id: str) -> Optional[Dict]:
        """
        Get session data by session ID.

        Args:
            session_id: Session ID

        Returns:
            Session data dict or None
        """
        session_data_key = self._get_session_data_key(session_id)
        data = self._redis.hgetall(session_data_key)
        return data if data else None

    def update_activity(self, session_id: str) -> None:
        """
        Update last activity timestamp for session.

        Args:
            session_id: Session ID
        """
        session_data_key = self._get_session_data_key(session_id)
        if self._redis.exists(session_data_key):
            self._redis.hset(
                session_data_key,
                "last_activity",
                datetime.now(timezone.utc).isoformat()
            )
            # Refresh expiry
            self._redis.expire(session_data_key, RedisExpiry.SESSION)

    def get_user_sessions(self, user_id: int) -> List[Dict]:
        """
        Get all active sessions for a user.

        Args:
            user_id: User ID

        Returns:
            List of session data dicts
        """
        session_key = self._get_session_key(user_id)
        session_ids = self._redis.smembers(session_key)

        sessions = []
        for sid in session_ids:
            session_data = self.get_session(sid)
            if session_data:
                sessions.append(session_data)

        return sessions

    def get_active_session_count(self, user_id: int) -> int:
        """
        Get count of active sessions for user.

        Args:
            user_id: User ID

        Returns:
            Number of active sessions
        """
        session_key = self._get_session_key(user_id)
        return self._redis.scard(session_key)

    def destroy_session(self, user_id: int, session_id: str) -> bool:
        """
        Destroy a specific session (logout from one device).

        Args:
            user_id: User ID
            session_id: Session ID to destroy

        Returns:
            True if destroyed, False if not found
        """
        session_key = self._get_session_key(user_id)
        session_data_key = self._get_session_data_key(session_id)

        # Remove from user's session set
        removed = self._redis.srem(session_key, session_id)

        # Delete session data
        self._redis.delete(session_data_key)

        # Check if user has any remaining sessions
        if self.get_active_session_count(user_id) == 0:
            self._set_user_offline(user_id)

        return removed > 0

    def destroy_all_sessions(self, user_id: int) -> int:
        """
        Destroy all sessions for a user (logout from all devices).

        Args:
            user_id: User ID

        Returns:
            Number of sessions destroyed
        """
        session_key = self._get_session_key(user_id)
        session_ids = self._redis.smembers(session_key)

        count = 0
        for sid in session_ids:
            session_data_key = self._get_session_data_key(sid)
            self._redis.delete(session_data_key)
            count += 1

        self._redis.delete(session_key)
        self._set_user_offline(user_id)

        return count

    def _set_user_online(self, user_id: int) -> None:
        """Set user status to online."""
        status_key = RedisKey.USER_STATUS.format(user_id=user_id)
        self._redis.set(status_key, UserStatus.ONLINE)
        self._redis.expire(status_key, RedisExpiry.USER_STATUS)

    def _set_user_offline(self, user_id: int) -> None:
        """Set user status to offline and record last seen."""
        status_key = RedisKey.USER_STATUS.format(user_id=user_id)
        last_seen_key = RedisKey.USER_LAST_SEEN.format(user_id=user_id)

        self._redis.set(status_key, UserStatus.OFFLINE)
        self._redis.set(
            last_seen_key,
            datetime.now(timezone.utc).isoformat()
        )
        self._redis.expire(last_seen_key, RedisExpiry.LAST_SEEN)

    def get_user_status(self, user_id: int) -> str:
        """
        Get user's online status.

        Args:
            user_id: User ID

        Returns:
            Status string (online/offline/away)
        """
        status_key = RedisKey.USER_STATUS.format(user_id=user_id)
        status = self._redis.get(status_key)
        return status or UserStatus.OFFLINE

    def get_last_seen(self, user_id: int) -> Optional[str]:
        """
        Get user's last seen timestamp.

        Args:
            user_id: User ID

        Returns:
            ISO timestamp or None
        """
        last_seen_key = RedisKey.USER_LAST_SEEN.format(user_id=user_id)
        return self._redis.get(last_seen_key)

    def refresh_user_status(self, user_id: int) -> None:
        """
        Refresh user's online status (heartbeat).
        Should be called periodically while user is active.

        Args:
            user_id: User ID
        """
        if self.get_active_session_count(user_id) > 0:
            self._set_user_online(user_id)


# Singleton instance
session_manager = SessionManager()
