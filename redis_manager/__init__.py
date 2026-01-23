"""
Redis Module - Session management, message queues, Pub/Sub, and rate limiting.

Components:
- connection: Redis connection manager (singleton)
- session_manager: User session handling (multi-device support)
- message_queue: Pending message delivery queue
- pubsub: Real-time message broadcasting
- cron_jobs: Scheduled cleanup tasks
- rate_limiter: API and WebSocket rate limiting
"""

from .connection import get_redis, redis_connection
from .session_manager import session_manager, SessionManager
from .message_queue import message_queue, MessageQueue
from .pubsub import pubsub_manager, PubSubManager
from .cron_jobs import redis_cron, RedisCronJobs
from .rate_limiter import rate_limiter, RateLimiter, RateLimitResult

__all__ = [
    # Connection
    "get_redis",
    "redis_connection",

    # Session Manager
    "session_manager",
    "SessionManager",

    # Message Queue
    "message_queue",
    "MessageQueue",

    # Pub/Sub
    "pubsub_manager",
    "PubSubManager",

    # Cron Jobs
    "redis_cron",
    "RedisCronJobs",

    # Rate Limiter
    "rate_limiter",
    "RateLimiter",
    "RateLimitResult",
    # Note: RateLimitAction and RateLimitConfig are in config/constants.py
]
