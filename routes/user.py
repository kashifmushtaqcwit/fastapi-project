"""User Authentication Routes."""

from fastapi import APIRouter, Depends, HTTPException, status, Response, Cookie, Request
from sqlalchemy.orm import Session
from typing import Optional

from database import get_db
from schemas.user import UserCreate, UserLogin, UserResponse
from schemas.chat import MessageResponse
from services.user import (
    create_user,
    authenticate_user,
    refresh_access_token,
    logout_user,
    get_user_sessions,
    get_user_status
)
from utils.auth_dependency import get_current_user
from models.user import User
from config.settings import settings
from config.logging_config import get_logger
from redis_manager import rate_limiter

logger = get_logger(__name__)
router = APIRouter(prefix="/auth", tags=["User Authentication"])


def set_auth_tokens(response: Response, access_token: str, refresh_token: str) -> None:
    """Set JWT tokens in HTTP-only cookies and response headers."""
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=not settings.DEBUG,
        samesite="lax",
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=not settings.DEBUG,
        samesite="lax",
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60
    )
    response.headers["X-Access-Token"] = access_token
    response.headers["X-Refresh-Token"] = refresh_token


def get_client_info(request: Request) -> tuple:
    """Extract device info and IP from request."""
    user_agent = request.headers.get("User-Agent", "unknown")
    client_ip = request.client.host if request.client else "unknown"
    return user_agent, client_ip


@router.post("/register", response_model=UserResponse)
def register_user(user: UserCreate, request: Request, db: Session = Depends(get_db)):
    """Register a new user."""
    _, ip_address = get_client_info(request)

    # Rate limit check
    limit_result = rate_limiter.check_register_ip(ip_address)
    if not limit_result.allowed:
        logger.warning(f"Rate limit exceeded for registration from {ip_address}")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many registration attempts. Try again after {limit_result.retry_after} seconds."
        )

    logger.info(f"New user registration: {user.email} from {ip_address}")

    result = create_user(db=db, username=user.username, email=user.email, password=user.password)
    logger.info(f"User registered successfully: {user.email}")
    return result


@router.post("/login", response_model=MessageResponse)
def login_user(
    user: UserLogin,
    request: Request,
    response: Response,
    db: Session = Depends(get_db)
):
    """Login user and create Redis session."""
    device_info, ip_address = get_client_info(request)

    # Rate limit check (IP)
    ip_limit = rate_limiter.check_login_ip(ip_address)
    if not ip_limit.allowed:
        logger.warning(f"Rate limit exceeded for login from IP {ip_address}")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many login attempts from this IP. Try again after {ip_limit.retry_after} seconds."
        )

    # Rate limit check (Email)
    email_limit = rate_limiter.check_login_email(user.email)
    if not email_limit.allowed:
        logger.warning(f"Rate limit exceeded for login email {user.email}")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many login attempts for this account. Try again after {email_limit.retry_after} seconds."
        )

    try:
        tokens = authenticate_user(
            db=db,
            email=user.email,
            password=user.password,
            device_info=device_info,
            ip_address=ip_address
        )

        # Reset rate limits on successful login
        rate_limiter.reset_login(ip_address, user.email)

        set_auth_tokens(response, tokens["access_token"], tokens["refresh_token"])
        logger.info(f"User logged in: {user.email} from {ip_address}")
        return {"message": "Login successful"}

    except HTTPException as e:
        logger.warning(f"Failed login: {user.email} from {ip_address} - {e.detail}")
        raise


@router.post("/refresh", response_model=MessageResponse)
def refresh_token(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    refresh_token: Optional[str] = Cookie(default=None)
):
    """Refresh access token."""
    _, ip_address = get_client_info(request)

    if not refresh_token:
        logger.warning(f"Token refresh failed: no token from {ip_address}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token not found in cookies"
        )

    try:
        tokens = refresh_access_token(db=db, refresh_token=refresh_token)
        set_auth_tokens(response, tokens["access_token"], tokens["refresh_token"])
        logger.info(f"Token refreshed for user_id={tokens.get('user_id', 0)}")
        return {"message": "Token refreshed successfully"}

    except HTTPException:
        logger.warning(f"Token refresh failed from {ip_address}")
        raise


@router.post("/logout", response_model=MessageResponse)
def logout(
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    logout_all: bool = False
):
    """
    Logout user.

    - logout_all=False: Logout from current device only
    - logout_all=True: Logout from all devices
    """
    _, ip_address = get_client_info(request)
    session_id = getattr(current_user, '_session_id', None)

    if logout_all:
        result = logout_user(current_user.id, session_id=None)
        logger.info(f"User logged out from all devices: user_id={current_user.id} from {ip_address}")
    else:
        result = logout_user(current_user.id, session_id=session_id)
        logger.info(f"User logged out: user_id={current_user.id} from {ip_address}")

    response.delete_cookie(key="access_token")
    response.delete_cookie(key="refresh_token")

    return result


@router.get("/sessions")
def get_active_sessions(current_user: User = Depends(get_current_user)):
    """Get all active sessions for current user."""
    sessions = get_user_sessions(current_user.id)
    return {"sessions": sessions, "count": len(sessions)}


@router.get("/status/{user_id}")
def get_status(
    user_id: int,
    _: User = Depends(get_current_user)
):
    """Get user's online status."""
    return get_user_status(user_id)


@router.get("/users")
def get_all_users(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Get all users (for room creation)."""
    users = db.query(User).filter(
        User.deleted_at.is_(None),
        User.id != current_user.id  # Exclude current user
    ).all()

    return {
        "users": [
            {"id": u.id, "username": u.username, "email": u.email}
            for u in users
        ]
    }
