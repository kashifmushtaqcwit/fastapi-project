"""Redis connection manager - Singleton pattern for connection pooling."""

import redis as redis_lib
from typing import Optional
from config.settings import settings


class RedisConnection:
    """
    Redis connection manager using singleton pattern.
    Provides connection pooling for efficient Redis operations.
    """
    _instance: Optional["RedisConnection"] = None
    _client: Optional[redis_lib.Redis] = None

    def __new__(cls) -> "RedisConnection":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._client is None:
            self._client = self._create_client()

    def _create_client(self) -> redis_lib.Redis:
        """Create Redis client with connection pool."""
        pool_config = {
            "host": settings.REDIS_HOST,
            "port": settings.REDIS_PORT,
            "db": settings.REDIS_DB,
            "decode_responses": True,
            "max_connections": 10,
            "socket_timeout": 5,
            "socket_connect_timeout": 5,
            "retry_on_timeout": True
        }

        if settings.REDIS_PASSWORD:
            pool_config["password"] = settings.REDIS_PASSWORD

        pool = redis_lib.ConnectionPool(**pool_config)
        return redis_lib.Redis(connection_pool=pool)

    @property
    def client(self) -> redis_lib.Redis:
        """Get Redis client instance."""
        return self._client

    def ping(self) -> bool:
        """Check if Redis connection is alive."""
        try:
            return self._client.ping()
        except redis_lib.ConnectionError:
            return False

    def close(self) -> None:
        """Close Redis connection."""
        if self._client:
            self._client.close()
            self._client = None
            RedisConnection._instance = None


# Global Redis instance
redis_connection = RedisConnection()


def get_redis() -> redis_lib.Redis:
    """Dependency function to get Redis client."""
    return redis_connection.client
