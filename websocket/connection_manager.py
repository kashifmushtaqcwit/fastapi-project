"""
WebSocket Connection Manager - Manages active WebSocket connections.

Responsibilities:
- Track active connections per user (multi-device support)
- Track which users are in which rooms
- Send messages to specific users or rooms
- Coordinate with Redis for multi-server support
"""

import asyncio
from typing import Dict, Set, Optional
from fastapi import WebSocket

from redis_manager import get_redis
from config.constants import RedisKey


class ConnectionManager:
    """
    Manages WebSocket connections for the chat application.

    Supports:
    - Multiple connections per user (multi-device)
    - Room-based message broadcasting
    - Redis sync for multi-server deployment
    """

    def __init__(self):
        # Local connection tracking: user_id -> set of WebSocket connections
        self._user_connections: Dict[int, Set[WebSocket]] = {}

        # Local room tracking: room_id -> set of user_ids
        self._room_users: Dict[int, Set[int]] = {}

        # Reverse mapping: websocket -> user_id (for cleanup)
        self._connection_user: Dict[WebSocket, int] = {}

        # Track which rooms each user has joined: user_id -> set of room_ids
        self._user_rooms: Dict[int, Set[int]] = {}

    async def connect(self, websocket: WebSocket, user_id: int) -> None:
        """
        Register a new WebSocket connection for a user.

        Note: websocket.accept() is called in auth.py before this.

        Args:
            websocket: The WebSocket connection
            user_id: The authenticated user's ID
        """

        # Add to user connections
        if user_id not in self._user_connections:
            self._user_connections[user_id] = set()
        self._user_connections[user_id].add(websocket)

        # Track reverse mapping
        self._connection_user[websocket] = user_id

        # Initialize user rooms tracking
        if user_id not in self._user_rooms:
            self._user_rooms[user_id] = set()

        # Update Redis for multi-server tracking
        self._sync_user_online(user_id)

    async def disconnect(self, websocket: WebSocket) -> Optional[int]:
        """
        Remove a WebSocket connection and cleanup.

        Args:
            websocket: The WebSocket connection to remove

        Returns:
            The user_id of the disconnected user, or None
        """
        user_id = self._connection_user.pop(websocket, None)

        if user_id is None:
            return None

        # Remove from user connections
        if user_id in self._user_connections:
            self._user_connections[user_id].discard(websocket)

            # If no more connections for this user
            if not self._user_connections[user_id]:
                del self._user_connections[user_id]

                # Remove user from all rooms
                await self._cleanup_user_rooms(user_id)

                # Update Redis - user offline
                self._sync_user_offline(user_id)

        return user_id

    async def join_room(self, user_id: int, room_id: int) -> None:
        """
        Add a user to a chat room.

        Args:
            user_id: User ID
            room_id: Room ID to join
        """
        # Add user to room
        if room_id not in self._room_users:
            self._room_users[room_id] = set()
        self._room_users[room_id].add(user_id)

        # Track which rooms user is in
        if user_id not in self._user_rooms:
            self._user_rooms[user_id] = set()
        self._user_rooms[user_id].add(room_id)

        # Update Redis
        self._sync_room_join(user_id, room_id)

    async def leave_room(self, user_id: int, room_id: int) -> None:
        """
        Remove a user from a chat room.

        Args:
            user_id: User ID
            room_id: Room ID to leave
        """
        # Remove user from room
        if room_id in self._room_users:
            self._room_users[room_id].discard(user_id)
            if not self._room_users[room_id]:
                del self._room_users[room_id]

        # Remove room from user's list
        if user_id in self._user_rooms:
            self._user_rooms[user_id].discard(room_id)

        # Update Redis
        self._sync_room_leave(user_id, room_id)

    async def _cleanup_user_rooms(self, user_id: int) -> None:
        """Remove user from all rooms on disconnect."""
        rooms = self._user_rooms.pop(user_id, set())
        for room_id in rooms:
            if room_id in self._room_users:
                self._room_users[room_id].discard(user_id)
                if not self._room_users[room_id]:
                    del self._room_users[room_id]
            self._sync_room_leave(user_id, room_id)

    # ============== MESSAGE SENDING ==============

    async def send_personal(self, user_id: int, message: dict) -> int:
        """
        Send a message to all connections of a specific user.

        Args:
            user_id: Target user ID
            message: Message dict to send

        Returns:
            Number of connections message was sent to
        """
        connections = self._user_connections.get(user_id, set())
        sent_count = 0

        for websocket in list(connections):
            try:
                await websocket.send_json(message)
                sent_count += 1
            except Exception:
                # Connection might be dead, will be cleaned up
                pass

        return sent_count

    async def broadcast_to_room(
        self,
        room_id: int,
        message: dict,
        exclude_user: Optional[int] = None
    ) -> int:
        """
        Broadcast a message to all users in a room.

        Args:
            room_id: Target room ID
            message: Message dict to send
            exclude_user: Optional user ID to exclude (sender)

        Returns:
            Number of users message was sent to
        """
        user_ids = self._room_users.get(room_id, set())
        sent_count = 0

        for user_id in user_ids:
            if exclude_user and user_id == exclude_user:
                continue

            count = await self.send_personal(user_id, message)
            if count > 0:
                sent_count += 1

        return sent_count

    async def broadcast_all(self, message: dict) -> int:
        """
        Broadcast a message to all connected users.

        Args:
            message: Message dict to send

        Returns:
            Number of users message was sent to
        """
        sent_count = 0

        for user_id in list(self._user_connections.keys()):
            count = await self.send_personal(user_id, message)
            if count > 0:
                sent_count += 1

        return sent_count

    # ============== STATUS QUERIES ==============

    def is_user_online(self, user_id: int) -> bool:
        """Check if user has any active connections."""
        return user_id in self._user_connections and len(self._user_connections[user_id]) > 0

    def get_user_connection_count(self, user_id: int) -> int:
        """Get number of active connections for a user."""
        return len(self._user_connections.get(user_id, set()))

    def get_room_online_users(self, room_id: int) -> Set[int]:
        """Get set of online user IDs in a room."""
        return self._room_users.get(room_id, set()).copy()

    def get_online_user_count(self) -> int:
        """Get total number of online users."""
        return len(self._user_connections)

    def get_total_connections(self) -> int:
        """Get total number of WebSocket connections."""
        return sum(len(conns) for conns in self._user_connections.values())

    # ============== REDIS SYNC ==============

    def _sync_user_online(self, user_id: int) -> None:
        """Sync user online status to Redis."""
        try:
            redis = get_redis()
            key = RedisKey.WS_USER.format(user_id=user_id)
            redis.sadd(key, "local")  # In multi-server, use server_id
        except Exception:
            pass  # Redis sync is non-blocking

    def _sync_user_offline(self, user_id: int) -> None:
        """Sync user offline status to Redis."""
        try:
            redis = get_redis()
            key = RedisKey.WS_USER.format(user_id=user_id)
            redis.delete(key)
        except Exception:
            pass

    def _sync_room_join(self, user_id: int, room_id: int) -> None:
        """Sync room join to Redis."""
        try:
            redis = get_redis()
            key = RedisKey.WS_ROOM.format(room_id=room_id)
            redis.sadd(key, str(user_id))
        except Exception:
            pass

    def _sync_room_leave(self, user_id: int, room_id: int) -> None:
        """Sync room leave to Redis."""
        try:
            redis = get_redis()
            key = RedisKey.WS_ROOM.format(room_id=room_id)
            redis.srem(key, str(user_id))
        except Exception:
            pass


# Singleton instance
connection_manager = ConnectionManager()
