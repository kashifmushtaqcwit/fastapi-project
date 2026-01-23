"""
Rate Limiter - Redis-based rate limiting for API and WebSocket.

Industry Standard Implementation:
- Sliding window algorithm (more accurate than fixed window)
- Configurable limits in config/constants.py
- Returns retry_after for client feedback
- Supports multiple identifiers (IP, user_id, email)

Usage:
    # Check if action is allowed
    result = rate_limiter.check(RateLimitAction.LOGIN_IP, identifier="192.168.1.1")
    if not result.allowed:
        return 429, f"Try again after {result.retry_after} seconds"
"""

import time
from typing import NamedTuple

from redis_manager.connection import get_redis
from config.constants import RateLimitAction, RateLimitConfig
from config.logging_config import get_logger

logger = get_logger(__name__)


class RateLimitResult(NamedTuple):
    """Result of a rate limit check."""
    allowed: bool           # True if request is allowed
    current_count: int      # Current request count in window
    max_requests: int       # Maximum allowed requests
    retry_after: int        # Seconds until rate limit resets (0 if allowed)
    remaining: int          # Remaining requests in window


class RateLimiter:
    """
    Redis-based rate limiter using sliding window algorithm.

    Key format: rl:{action}:{identifier}

    Example keys:
        rl:login_ip:192.168.1.1
        rl:login_email:user@example.com
        rl:message_user:123
        rl:message_room:456:user:123
    """

    def __init__(self):
        self._redis = get_redis()
        self._key_prefix = "rl"

    def _build_key(self, action: str, identifier: str) -> str:
        """Build Redis key for rate limit."""
        return f"{self._key_prefix}:{action}:{identifier}"

    def _get_config(self, action: str) -> tuple:
        """Get rate limit config (max_requests, window_seconds)."""
        return RateLimitConfig.get(action)

    def check(
        self,
        action: str,
        identifier: str,
        increment: bool = True
    ) -> RateLimitResult:
        """
        Check if an action is allowed under rate limit.

        Args:
            action: Type of action being rate limited (from RateLimitAction)
            identifier: Unique identifier (IP, user_id, email, etc.)
            increment: Whether to increment the counter (False for dry-run check)

        Returns:
            RateLimitResult with allowed status and metadata
        """
        max_requests, window_seconds = self._get_config(action)

        key = self._build_key(action, identifier)
        current_time = int(time.time())
        window_start = current_time - window_seconds

        try:
            # Use Redis pipeline for atomic operations
            pipe = self._redis.pipeline()

            # Remove old entries outside the window
            pipe.zremrangebyscore(key, 0, window_start)

            # Count current entries in window
            pipe.zcard(key)

            # Get TTL of key
            pipe.ttl(key)

            results = pipe.execute()
            current_count = results[1]
            ttl = results[2]

            # Check if limit exceeded
            if current_count >= max_requests:
                # Calculate retry_after from TTL or window
                retry_after = ttl if ttl > 0 else window_seconds

                return RateLimitResult(
                    allowed=False,
                    current_count=current_count,
                    max_requests=max_requests,
                    retry_after=retry_after,
                    remaining=0
                )

            # Action allowed - increment counter if requested
            if increment:
                pipe = self._redis.pipeline()
                # Add current timestamp as score and value
                pipe.zadd(key, {str(current_time): current_time})
                # Set expiry on the key
                pipe.expire(key, window_seconds)
                pipe.execute()
                current_count += 1

            return RateLimitResult(
                allowed=True,
                current_count=current_count,
                max_requests=max_requests,
                retry_after=0,
                remaining=max_requests - current_count
            )

        except Exception as e:
            logger.error(f"Rate limiter error: {e}")
            # On error, allow the request (fail-open)
            return RateLimitResult(
                allowed=True,
                current_count=0,
                max_requests=max_requests,
                retry_after=0,
                remaining=max_requests
            )

    def reset(self, action: str, identifier: str) -> bool:
        """
        Reset rate limit counter for an identifier.

        Useful for:
        - Successful login (reset failed attempts)
        - Admin override

        Args:
            action: Type of action
            identifier: Unique identifier

        Returns:
            True if reset successful
        """
        try:
            key = self._build_key(action, identifier)
            self._redis.delete(key)
            return True
        except Exception as e:
            logger.error(f"Rate limiter reset error: {e}")
            return False

    def get_status(self, action: str, identifier: str) -> RateLimitResult:
        """
        Get current rate limit status without incrementing.

        Args:
            action: Type of action
            identifier: Unique identifier

        Returns:
            Current rate limit status
        """
        return self.check(action, identifier, increment=False)

    # ============== CONVENIENCE METHODS ==============

    def check_login_ip(self, ip: str) -> RateLimitResult:
        """Check login rate limit by IP."""
        return self.check(RateLimitAction.LOGIN_IP, ip)

    def check_login_email(self, email: str) -> RateLimitResult:
        """Check login rate limit by email."""
        return self.check(RateLimitAction.LOGIN_EMAIL, email.lower())

    def check_register_ip(self, ip: str) -> RateLimitResult:
        """Check register rate limit by IP."""
        return self.check(RateLimitAction.REGISTER_IP, ip)

    def check_message_user(self, user_id: int) -> RateLimitResult:
        """Check global message rate limit for user."""
        return self.check(RateLimitAction.MESSAGE_USER, str(user_id))

    def check_message_room(self, user_id: int, room_id: int) -> RateLimitResult:
        """Check message rate limit for user in specific room."""
        identifier = f"{room_id}:user:{user_id}"
        return self.check(RateLimitAction.MESSAGE_ROOM, identifier)

    def check_typing(self, user_id: int, room_id: int) -> RateLimitResult:
        """Check typing indicator rate limit."""
        identifier = f"{room_id}:user:{user_id}"
        return self.check(RateLimitAction.TYPING, identifier)

    def check_ws_connect(self, ip: str) -> RateLimitResult:
        """Check WebSocket connection rate limit."""
        return self.check(RateLimitAction.WS_CONNECT, ip)

    def reset_login(self, ip: str, email: str) -> None:
        """Reset login rate limits after successful login."""
        self.reset(RateLimitAction.LOGIN_IP, ip)
        self.reset(RateLimitAction.LOGIN_EMAIL, email.lower())


# Singleton instance
rate_limiter = RateLimiter()
