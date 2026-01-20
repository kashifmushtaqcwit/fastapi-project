"""
Redis Module - Session management, message queues, and Pub/Sub.

Components:
- connection: Redis connection manager (singleton)
- session_manager: User session handling (multi-device support)
- message_queue: Pending message delivery queue
- pubsub: Real-time message broadcasting
- cron_jobs: Scheduled cleanup tasks
"""

from .connection import get_redis, redis_connection
from .session_manager import session_manager, SessionManager
from .message_queue import message_queue, MessageQueue
from .pubsub import pubsub_manager, PubSubManager
from .cron_jobs import redis_cron, RedisCronJobs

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
    "RedisCronJobs"
]
