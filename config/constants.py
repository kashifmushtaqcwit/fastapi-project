"""Application constants - No hardcoding in business logic."""


# ============== REDIS KEY PREFIXES ==============

class RedisKey:
    """Redis key prefixes for consistent naming."""
    # Session keys
    USER_SESSION = "user:session:{user_id}"  # Set of session_ids
    SESSION_DATA = "session:{session_id}"     # Hash with session details

    # WebSocket connection keys (for future)
    WS_USER = "ws:user:{user_id}"             # Set of connection_ids
    WS_ROOM = "ws:room:{room_id}"             # Set of user_ids in room

    # Message queue keys
    PENDING_MESSAGES = "chat:pending:{user_id}"  # List of pending messages

    # Pub/Sub channels
    ROOM_CHANNEL = "chat:room:{room_id}"      # Channel for room messages
    USER_CHANNEL = "chat:user:{user_id}"      # Channel for user notifications

    # User status
    USER_STATUS = "user:status:{user_id}"     # online/offline/away
    USER_LAST_SEEN = "user:lastseen:{user_id}"  # Timestamp

    # Counters
    UNREAD_COUNT = "unread:{user_id}:{room_id}"  # Unread message count

    # Notification keys
    NOTIFICATION_QUEUE = "notification:queue:{user_id}"  # Pending notifications
    NOTIFICATION_SENT = "notification:sent:{user_id}:{room_id}"  # Track sent notifications
    NOTIFICATION_SETTINGS = "notification:settings:{user_id}"  # User preferences


class UserStatus:
    """User online status values."""
    ONLINE = "online"
    OFFLINE = "offline"
    AWAY = "away"


class RedisExpiry:
    """Redis key expiry times in seconds."""
    SESSION = 7 * 24 * 60 * 60        # 7 days (matches refresh token)
    USER_STATUS = 5 * 60              # 5 minutes (heartbeat refresh)
    PENDING_MESSAGE = 7 * 24 * 60 * 60  # 7 days
    LAST_SEEN = 30 * 24 * 60 * 60     # 30 days
    NOTIFICATION_COOLDOWN = 30 * 60   # 30 minutes (prevent spam)
    NOTIFICATION_QUEUE = 24 * 60 * 60  # 24 hours


# ============== CHAT CONSTANTS ==============

class RoomType:
    """Chat room types."""
    PRIVATE = "private"
    GROUP = "group"

    @classmethod
    def all(cls) -> list:
        return [cls.PRIVATE, cls.GROUP]


class RoomRole:
    """Chat room member roles."""
    ADMIN = "admin"
    MEMBER = "member"

    @classmethod
    def all(cls) -> list:
        return [cls.ADMIN, cls.MEMBER]


class ErrorMessage:
    """Reusable error messages."""
    # Auth errors
    INVALID_CREDENTIALS = "Invalid credentials"
    TOKEN_MISSING = "Authentication token missing"
    TOKEN_INVALID = "Invalid or expired token"
    TOKEN_PAYLOAD_INVALID = "Invalid token payload"
    USER_NOT_FOUND = "User not found"
    USER_DEACTIVATED = "User account is deactivated"

    # Room errors
    ROOM_NOT_FOUND = "Chat room not found"
    NOT_ROOM_MEMBER = "You are not a member of this chat room"
    NOT_ROOM_ADMIN = "Only admins can perform this action"
    INVALID_ROOM_TYPE = f"Room type must be one of: {RoomType.all()}"
    PRIVATE_ROOM_USER_LIMIT = "Private rooms must have exactly 2 users"
    USER_ALREADY_IN_ROOM = "User is already a member of this room"
    CANNOT_REMOVE_SELF = "You cannot remove yourself. Use leave room instead"
    CANNOT_REMOVE_ADMIN = "Cannot remove an admin from the room"
    ADMIN_CANNOT_LEAVE = "Admin cannot leave the room. Transfer ownership first"

    # User errors
    EMAIL_ALREADY_EXISTS = "Email already registered"
    USERS_NOT_FOUND = "Users not found"

    # WebSocket errors
    WS_AUTH_FAILED = "WebSocket authentication failed"
    WS_INVALID_MESSAGE = "Invalid message format"
    WS_UNKNOWN_EVENT = "Unknown event type"


# ============== WEBSOCKET EVENTS ==============

class WSEvent:
    """WebSocket event types - client to server."""
    JOIN_ROOM = "join_room"
    LEAVE_ROOM = "leave_room"
    SEND_MESSAGE = "send_message"
    TYPING = "typing"
    MARK_READ = "mark_read"
    PING = "ping"


class WSResponse:
    """WebSocket response types - server to client."""
    CONNECTED = "connected"
    ROOM_JOINED = "room_joined"
    ROOM_LEFT = "room_left"
    NEW_MESSAGE = "new_message"
    MESSAGE_SENT = "message_sent"
    USER_TYPING = "user_typing"
    USER_JOINED = "user_joined"
    USER_LEFT = "user_left"
    USER_ONLINE = "user_online"
    USER_OFFLINE = "user_offline"
    MESSAGES_READ = "messages_read"
    UNREAD_COUNTS = "unread_counts"  # All room unread counts on connect
    ERROR = "error"
    PONG = "pong"


# ============== NOTIFICATION CONSTANTS ==============

class NotificationType:
    """Types of notifications."""
    NEW_MESSAGE = "new_message"
    UNREAD_REMINDER = "unread_reminder"
    MENTION = "mention"
    ROOM_INVITE = "room_invite"
    USER_JOINED_ROOM = "user_joined_room"
    USER_LEFT_ROOM = "user_left_room"

    @classmethod
    def all(cls) -> list:
        return [
            cls.NEW_MESSAGE,
            cls.UNREAD_REMINDER,
            cls.MENTION,
            cls.ROOM_INVITE,
            cls.USER_JOINED_ROOM,
            cls.USER_LEFT_ROOM
        ]


class NotificationPriority:
    """Notification priority levels."""
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    URGENT = "urgent"

    @classmethod
    def all(cls) -> list:
        return [cls.LOW, cls.NORMAL, cls.HIGH, cls.URGENT]


class NotificationStatus:
    """Notification delivery status."""
    PENDING = "pending"
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"


class NotificationChannel:
    """Notification delivery channels."""
    IN_APP = "in_app"           # WebSocket/Real-time
    PUSH = "push"               # Mobile push notification
    EMAIL = "email"             # Email notification

    @classmethod
    def all(cls) -> list:
        return [cls.IN_APP, cls.PUSH, cls.EMAIL]


class NotificationConfig:
    """Notification configuration constants."""
    # Reminder intervals (in minutes)
    FIRST_REMINDER_MINUTES = 15
    SECOND_REMINDER_MINUTES = 60
    MAX_REMINDERS_PER_ROOM = 3

    # Batch settings
    BATCH_SIZE = 100

    # Rate limiting
    MIN_INTERVAL_BETWEEN_NOTIFICATIONS = 5  # minutes


# ============== LOGGING CONSTANTS ==============

class LogConfig:
    """Logging configuration constants."""
    # Log directory
    LOG_DIR = "logs"

    # Log file names
    APP_LOG = "app"
    ERROR_LOG = "error"
    ACCESS_LOG = "access"
    SECURITY_LOG = "security"

    # Retention
    RETENTION_DAYS = 30

    # Format
    DATE_FORMAT = "%Y-%m-%d"
    TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
    LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    DETAILED_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(funcName)s:%(lineno)d | %(message)s"

    # Log levels
    LEVEL_DEBUG = "DEBUG"
    LEVEL_INFO = "INFO"
    LEVEL_WARNING = "WARNING"
    LEVEL_ERROR = "ERROR"
    LEVEL_CRITICAL = "CRITICAL"


# ============== RATE LIMITING CONSTANTS ==============

class RateLimitAction:
    """Rate limit action types."""
    # Authentication
    LOGIN_IP = "login_ip"
    LOGIN_EMAIL = "login_email"
    REGISTER_IP = "register_ip"

    # Chat
    MESSAGE_USER = "message_user"
    MESSAGE_ROOM = "message_room"
    TYPING = "typing"

    # WebSocket
    WS_CONNECT = "ws_connect"


class RateLimitConfig:
    """
    Rate limit configurations.

    Format: ACTION = (max_requests, window_seconds)

    Easy to adjust:
    - Increase max_requests for higher limits
    - Increase window_seconds for longer time windows
    """

    # Authentication limits
    LOGIN_IP = (10, 900)           # 10 attempts per 15 minutes
    LOGIN_EMAIL = (5, 900)         # 5 failed attempts per 15 minutes
    REGISTER_IP = (10, 3600)       # 10 signups per 1 hour

    # Chat limits
    MESSAGE_USER = (60, 60)        # 60 messages per 1 minute (global)
    MESSAGE_ROOM = (20, 10)        # 20 messages per 10 seconds (per room)
    TYPING = (1, 2)                # 1 update per 2 seconds (throttle)

    # WebSocket limits
    WS_CONNECT = (20, 60)          # 20 connections per 1 minute

    @classmethod
    def get(cls, action: str) -> tuple:
        """Get rate limit config for action."""
        config_map = {
            RateLimitAction.LOGIN_IP: cls.LOGIN_IP,
            RateLimitAction.LOGIN_EMAIL: cls.LOGIN_EMAIL,
            RateLimitAction.REGISTER_IP: cls.REGISTER_IP,
            RateLimitAction.MESSAGE_USER: cls.MESSAGE_USER,
            RateLimitAction.MESSAGE_ROOM: cls.MESSAGE_ROOM,
            RateLimitAction.TYPING: cls.TYPING,
            RateLimitAction.WS_CONNECT: cls.WS_CONNECT,
        }
        return config_map.get(action, (100, 60))  # Default: 100 per minute
