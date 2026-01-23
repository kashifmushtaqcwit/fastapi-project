"""
WebSocket Routes - FastAPI WebSocket endpoints.

Connection URL:
    - ws://server/ws/chat?token=ACCESS_TOKEN
    - ws://server/ws/chat (uses access_token cookie)
"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from config.constants import WSResponse
from config.logging_config import get_logger
from database import SessionLocal
from services.chat import get_user_rooms
from redis_manager import message_queue, rate_limiter
from .auth import authenticate_websocket, WebSocketAuthError
from .connection_manager import connection_manager
from .handlers import WebSocketHandler

logger = get_logger(__name__)

router = APIRouter(prefix="/ws", tags=["WebSocket"])


@router.websocket("/chat")
async def websocket_chat_endpoint(websocket: WebSocket):
    """
    Main WebSocket endpoint for chat.

    Connection:
        ws://server/ws/chat?token=ACCESS_TOKEN

    Events (Client → Server):
        - join_room: {"event": "join_room", "data": {"room_id": 1}}
        - leave_room: {"event": "leave_room", "data": {"room_id": 1}}
        - send_message: {"event": "send_message", "data": {"room_id": 1, "message": "Hello"}}
        - typing: {"event": "typing", "data": {"room_id": 1, "is_typing": true}}
        - mark_read: {"event": "mark_read", "data": {"room_id": 1}}
        - ping: {"event": "ping", "data": {}}

    Events (Server → Client):
        - connected: Connection established
        - room_joined: Successfully joined room
        - room_left: Successfully left room
        - new_message: New message in room
        - message_sent: Message sent confirmation
        - user_typing: User typing indicator
        - user_online: User came online in room
        - user_offline: User went offline in room
        - error: Error occurred
        - pong: Response to ping
    """
    user = None
    handler = None

    try:
        # Get client IP for rate limiting
        client_ip = websocket.client.host if websocket.client else "unknown"

        # Rate limit WebSocket connections
        ws_limit = rate_limiter.check_ws_connect(client_ip)
        if not ws_limit.allowed:
            logger.warning(f"WebSocket rate limit exceeded for IP {client_ip}")
            await websocket.close(code=1008, reason="Too many connection attempts")
            return

        # Authenticate and accept WebSocket connection
        user, session_id = await authenticate_websocket(websocket)

        # Register connection
        await connection_manager.connect(websocket, user.id)

        # Create handler for this connection
        handler = WebSocketHandler(websocket, user, session_id)

        # Send connected confirmation
        await websocket.send_json({
            "event": WSResponse.CONNECTED,
            "data": {
                "user_id": user.id,
                "username": user.username,
                "message": "WebSocket connection established"
            }
        })

        # Send unread counts for all user's rooms
        db = SessionLocal()
        try:
            rooms = get_user_rooms(db, user.id)
            room_ids = [room.id for room in rooms]
            unread_counts = message_queue.get_all_unread_counts(user.id, room_ids)

            # Send unread counts to client
            await websocket.send_json({
                "event": WSResponse.UNREAD_COUNTS,
                "data": {
                    "counts": unread_counts  # {room_id: count, room_id: count, ...}
                }
            })
        finally:
            db.close()

        # Main message loop
        while True:
            data = await websocket.receive_text()
            await handler.handle_message(data)

    except WebSocketAuthError as e:
        # Authentication failed - close with error
        await websocket.close(code=e.code, reason=e.reason)

    except WebSocketDisconnect:
        # Client disconnected normally
        pass

    except Exception as e:
        # Unexpected error - LOG IT!
        logger.error(f"WebSocket error for user {user.id if user else 'unknown'}: {type(e).__name__}: {e}")
        import traceback
        logger.error(traceback.format_exc())
        try:
            await websocket.close(code=1011, reason="Internal server error")
        except Exception:
            pass

    finally:
        # Cleanup
        if handler:
            await handler.on_disconnect()

        if user:
            await connection_manager.disconnect(websocket)


@router.websocket("/status")
async def websocket_status_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for user status updates only.
    Lightweight connection for tracking online/offline status.

    Connection:
        ws://server/ws/status?token=ACCESS_TOKEN
    """
    user = None

    try:
        # Authenticate
        user, session_id = await authenticate_websocket(websocket)

        # Register connection
        await connection_manager.connect(websocket, user.id)

        # Send connected confirmation
        await websocket.send_json({
            "event": WSResponse.CONNECTED,
            "data": {
                "user_id": user.id,
                "status": "online"
            }
        })

        # Keep connection alive, only handle ping
        while True:
            data = await websocket.receive_text()
            # Only respond to ping for keepalive
            if "ping" in data.lower():
                await websocket.send_json({
                    "event": WSResponse.PONG,
                    "data": {"status": "alive"}
                })

    except WebSocketAuthError as e:
        await websocket.close(code=e.code, reason=e.reason)

    except WebSocketDisconnect:
        pass

    except Exception:
        try:
            await websocket.close(code=1011, reason="Internal server error")
        except Exception:
            pass

    finally:
        if user:
            await connection_manager.disconnect(websocket)
