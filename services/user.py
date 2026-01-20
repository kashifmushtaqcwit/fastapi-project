from sqlalchemy.orm import Session
from fastapi import HTTPException, status
from typing import Dict, Optional, List

from models.user import User
from utils.password_utils import hash_password, verify_password
from utils.jwt_utils import create_access_token, create_refresh_token, verify_refresh_token
from redis_manager import session_manager


def get_user_by_email(db: Session, email: str) -> User | None:
    """Get user by email address."""
    return db.query(User).filter(User.email == email).first()


def get_user_by_id(db: Session, user_id: int) -> User | None:
    """Get user by ID."""
    return db.query(User).filter(User.id == user_id).first()


def check_user_active(user: User) -> None:
    """Check if user account is active (not soft deleted)."""
    if user.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is deactivated",
            headers={"WWW-Authenticate": "Bearer"},
        )


def generate_tokens(user_id: int, session_id: str) -> Dict[str, str]:
    """Generate access and refresh tokens for a user with session binding."""
    return {
        "access_token": create_access_token(data={"sub": user_id, "sid": session_id}),
        "refresh_token": create_refresh_token(data={"sub": user_id, "sid": session_id})
    }


def create_user(db: Session, username: str, email: str, password: str) -> User:
    """Register a new user."""
    existing_user = get_user_by_email(db, email)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )

    db_user = User(
        username=username,
        email=email,
        hashed_password=hash_password(password)
    )

    db.add(db_user)
    db.commit()
    db.refresh(db_user)

    return db_user


def authenticate_user(
    db: Session,
    email: str,
    password: str,
    device_info: Optional[str] = None,
    ip_address: Optional[str] = None
) -> Dict[str, str]:
    """Authenticate user, create session in Redis, and return tokens."""
    db_user = get_user_by_email(db, email)

    if not db_user or not verify_password(password, db_user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    check_user_active(db_user)

    # Create Redis session
    session_id = session_manager.create_session(
        user_id=db_user.id,
        device_info=device_info,
        ip_address=ip_address
    )

    return generate_tokens(db_user.id, session_id)


def refresh_access_token(db: Session, refresh_token: str) -> Dict[str, str]:
    """Refresh access token using refresh token."""
    payload = verify_refresh_token(refresh_token)

    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("sub")
    session_id = payload.get("sid")

    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token payload",
            headers={"WWW-Authenticate": "Bearer"},
        )

    db_user = get_user_by_id(db, user_id)
    if not db_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
            headers={"WWW-Authenticate": "Bearer"},
        )

    check_user_active(db_user)

    # Validate session still exists in Redis
    if session_id and not session_manager.validate_session(db_user.id, session_id):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired or invalid",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Update session activity
    if session_id:
        session_manager.update_activity(session_id)

    return generate_tokens(db_user.id, session_id or "")


def logout_user(user_id: int, session_id: Optional[str] = None) -> Dict[str, str]:
    """Logout user - destroy specific session or all sessions."""
    if session_id:
        session_manager.destroy_session(user_id, session_id)
        return {"message": "Logged out from this device"}
    else:
        count = session_manager.destroy_all_sessions(user_id)
        return {"message": f"Logged out from {count} device(s)"}


def get_user_sessions(user_id: int) -> List[Dict]:
    """Get all active sessions for a user."""
    return session_manager.get_user_sessions(user_id)


def get_user_status(user_id: int) -> Dict[str, str]:
    """Get user's online status and last seen."""
    status = session_manager.get_user_status(user_id)
    last_seen = session_manager.get_last_seen(user_id)

    return {
        "status": status,
        "last_seen": last_seen
    }
