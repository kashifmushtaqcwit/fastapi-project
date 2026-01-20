"""
WebSocket Routes - FastAPI WebSocket endpoints.

Connection URL: ws://server/ws/chat?token=ACCESS_TOKEN
"""

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from config.constants import WSResponse
from .auth import authenticate_websocket, WebSocketAuthError
from .connection_manager import connection_manager
from .handlers import WebSocketHandler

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
        # Authenticate before accepting connection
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
        # Unexpected error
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
