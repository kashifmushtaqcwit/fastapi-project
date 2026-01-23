"""
WebSocket Authentication - JWT verification for WebSocket connections.

WebSocket cannot use standard HTTP headers easily, so we use query parameters.
Connection URL: ws://server/ws/chat?token=ACCESS_TOKEN
"""

from typing import Optional, Tuple
from fastapi import WebSocket, WebSocketException, status
from sqlalchemy.orm import Session

from database import SessionLocal
from models.user import User
from utils.jwt_utils import verify_access_token
from redis_manager import session_manager
from config.constants import ErrorMessage


class WebSocketAuthError(Exception):
    """Custom exception for WebSocket authentication errors."""

    def __init__(self, code: int, reason: str):
        self.code = code
        self.reason = reason
        super().__init__(reason)


async def authenticate_websocket(websocket: WebSocket) -> Tuple[User, Optional[str]]:
    """
    Authenticate WebSocket connection using JWT token.

    Token can be provided via:
    1. Query parameter: ws://server/ws/chat?token=ACCESS_TOKEN
    2. Cookie: access_token cookie (sent automatically by browser)

    Args:
        websocket: The WebSocket connection

    Returns:
        Tuple of (User object, session_id)

    Raises:
        WebSocketAuthError: If authentication fails
    """
    # Accept the connection first to be able to read cookies
    await websocket.accept()

    # Try to get token from query params first
    token = websocket.query_params.get("token")

    # If not in query params, try cookies
    if not token:
        token = websocket.cookies.get("access_token")

    if not token:
        raise WebSocketAuthError(
            code=status.WS_1008_POLICY_VIOLATION,
            reason=ErrorMessage.TOKEN_MISSING
        )

    # Verify JWT token
    payload = verify_access_token(token)
    if not payload:
        raise WebSocketAuthError(
            code=status.WS_1008_POLICY_VIOLATION,
            reason=ErrorMessage.TOKEN_INVALID
        )

    # Extract user identity
    user_id_str = payload.get("sub")
    session_id = payload.get("sid")

    if not user_id_str:
        raise WebSocketAuthError(
            code=status.WS_1008_POLICY_VIOLATION,
            reason=ErrorMessage.TOKEN_PAYLOAD_INVALID
        )

    try:
        user_id = int(user_id_str)
    except ValueError:
        raise WebSocketAuthError(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Invalid user ID in token"
        )

    # Validate session in Redis
    if session_id and not session_manager.validate_session(user_id, session_id):
        raise WebSocketAuthError(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Session expired. Please login again."
        )

    # Get database session
    db: Session = SessionLocal()

    try:
        # Fetch user from DB
        user = db.query(User).filter(User.id == user_id).first()

        if not user:
            raise WebSocketAuthError(
                code=status.WS_1008_POLICY_VIOLATION,
                reason=ErrorMessage.USER_NOT_FOUND
            )

        # Soft delete check
        if user.deleted_at is not None:
            raise WebSocketAuthError(
                code=status.WS_1008_POLICY_VIOLATION,
                reason=ErrorMessage.USER_DEACTIVATED
            )

        # Update session activity
        if session_id:
            session_manager.update_activity(session_id)
            session_manager.refresh_user_status(user_id)

        # Attach session_id to user
        user._session_id = session_id

        # Detach user from session to use outside context
        db.expunge(user)

        return user, session_id

    finally:
        db.close()


def get_user_id_from_token(token: str) -> Optional[int]:
    """
    Quick token validation - returns user_id without DB lookup.
    Used for lightweight token checks.

    Args:
        token: JWT access token

    Returns:
        User ID or None if invalid
    """
    if not token:
        return None

    payload = verify_access_token(token)
    if not payload:
        return None

    user_id_str = payload.get("sub")
    if not user_id_str:
        return None

    try:
        return int(user_id_str)
    except ValueError:
        return None
