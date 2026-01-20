"""WebSocket module for real-time chat functionality."""

from .connection_manager import connection_manager
from .handlers import WebSocketHandler
from .routes import router as websocket_router

__all__ = [
    "connection_manager",
    "WebSocketHandler",
    "websocket_router",
]
