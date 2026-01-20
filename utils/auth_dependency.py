from fastapi import Depends, HTTPException, status, Cookie
from fastapi.security import APIKeyHeader
from sqlalchemy.orm import Session
from typing import Optional

from database import get_db
from models.user import User
from utils.jwt_utils import verify_access_token
from redis_manager import session_manager
from config.constants import ErrorMessage

api_key_header = APIKeyHeader(name="Authorization", auto_error=False)


def _extract_token(authorization: Optional[str], cookie_token: Optional[str]) -> Optional[str]:
    """Extract JWT token from header or cookie."""
    if authorization:
        auth_stripped = authorization.strip()
        if auth_stripped.lower().startswith("bearer "):
            return auth_stripped[7:].strip()
        return auth_stripped
    elif cookie_token:
        return cookie_token.strip()
    return None


def get_current_user(
    authorization: Optional[str] = Depends(api_key_header),
    access_token: Optional[str] = Cookie(default=None),
    db: Session = Depends(get_db)
) -> User:
    """
    Get current authenticated user from JWT.
    Also validates Redis session and attaches session_id to user object.

    Priority:
    1) Authorization header (with or without Bearer prefix)
    2) Cookie (access_token)
    """
    token = _extract_token(authorization, access_token)

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=ErrorMessage.TOKEN_MISSING,
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Verify token
    payload = verify_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=ErrorMessage.TOKEN_INVALID,
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Extract user identity
    user_id_str = payload.get("sub")
    session_id = payload.get("sid")

    if not user_id_str:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=ErrorMessage.TOKEN_PAYLOAD_INVALID,
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = int(user_id_str)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid user ID in token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Validate session in Redis (if session_id exists)
    if session_id and not session_manager.validate_session(user_id, session_id):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please login again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Update session activity
    if session_id:
        session_manager.update_activity(session_id)
        session_manager.refresh_user_status(user_id)

    # Fetch user from DB
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=ErrorMessage.USER_NOT_FOUND,
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Soft delete check
    if user.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=ErrorMessage.USER_DEACTIVATED,
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Attach session_id to user object for logout
    user._session_id = session_id

    return user
