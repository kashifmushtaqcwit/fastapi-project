/**
 * WebSocket Manager - Real-time Communication
 *
 * Handles:
 * - WebSocket connection with auto-reconnect
 * - Sending and receiving messages
 * - Room join/leave
 * - Typing indicators
 * - Online/offline status
 */

class WebSocketManager {
    constructor() {
        this.ws = null;
        this.isConnected = false;
        this.reconnectAttempts = 0;
        this.maxReconnectAttempts = 5;
        this.reconnectDelay = 2000;
        this.pingInterval = null;
        this.eventHandlers = {};
        this.accessToken = null;

        // Event constants (matching backend)
        this.Events = {
            // Client to Server
            JOIN_ROOM: 'join_room',
            LEAVE_ROOM: 'leave_room',
            SEND_MESSAGE: 'send_message',
            TYPING: 'typing',
            MARK_READ: 'mark_read',
            PING: 'ping',

            // Server to Client
            CONNECTED: 'connected',
            ROOM_JOINED: 'room_joined',
            ROOM_LEFT: 'room_left',
            NEW_MESSAGE: 'new_message',
            MESSAGE_SENT: 'message_sent',
            USER_TYPING: 'user_typing',
            USER_ONLINE: 'user_online',
            USER_OFFLINE: 'user_offline',
            MESSAGES_READ: 'messages_read',
            UNREAD_COUNTS: 'unread_counts',  // All room unread counts
            NOTIFICATION: 'notification',    // New notification
            PONG: 'pong',
            ERROR: 'error',
        };
    }

    /**
     * Connect to WebSocket server
     */
    async connect() {
        if (this.isConnected) {
            console.log('WebSocket already connected');
            return;
        }

        // Get access token from cookie or try to get it
        // Since tokens are HTTP-only, we need to get token differently
        // The backend should accept cookie-based auth for WebSocket
        // But if it requires token in query param, we need another approach

        this.updateConnectionStatus('connecting');

        // Use current host for WebSocket (same origin)
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        const wsUrl = `${protocol}//${window.location.host}/ws/chat`;

        try {
            this.ws = new WebSocket(wsUrl);

            this.ws.onopen = () => this.handleOpen();
            this.ws.onmessage = (event) => this.handleMessage(event);
            this.ws.onclose = (event) => this.handleClose(event);
            this.ws.onerror = (error) => this.handleError(error);

        } catch (error) {
            console.error('WebSocket connection error:', error);
            this.updateConnectionStatus('disconnected');
        }
    }

    /**
     * Handle WebSocket open
     */
    handleOpen() {
        console.log('WebSocket connected');
        this.isConnected = true;
        this.reconnectAttempts = 0;
        this.updateConnectionStatus('connected');

        // Start ping interval to keep connection alive
        this.startPingInterval();

        // Trigger connected event
        this.emit('connection', { status: 'connected' });
    }

    /**
     * Handle incoming WebSocket message
     */
    handleMessage(event) {
        try {
            const data = JSON.parse(event.data);
            const eventType = data.event;
            const eventData = data.data;

            console.log('WS Received:', eventType, eventData);

            // Emit event to handlers
            this.emit(eventType, eventData);

        } catch (error) {
            console.error('Error parsing WebSocket message:', error);
        }
    }

    /**
     * Handle WebSocket close
     */
    handleClose(event) {
        console.log('WebSocket closed:', event.code, event.reason);
        this.isConnected = false;
        this.stopPingInterval();
        this.updateConnectionStatus('disconnected');

        // Attempt reconnect if not intentional close
        if (event.code !== 1000 && this.reconnectAttempts < this.maxReconnectAttempts) {
            this.reconnectAttempts++;
            console.log(`Reconnecting... Attempt ${this.reconnectAttempts}`);
            setTimeout(() => this.connect(), this.reconnectDelay);
        }

        this.emit('connection', { status: 'disconnected' });
    }

    /**
     * Handle WebSocket error
     */
    handleError(error) {
        console.error('WebSocket error:', error);
        this.updateConnectionStatus('disconnected');
    }

    /**
     * Send message through WebSocket
     */
    send(event, data = {}) {
        if (!this.isConnected || !this.ws) {
            console.error('WebSocket not connected');
            return false;
        }

        const message = JSON.stringify({ event, data });
        this.ws.send(message);
        console.log('WS Sent:', event, data);
        return true;
    }

    /**
     * Join a chat room
     */
    joinRoom(roomId) {
        return this.send(this.Events.JOIN_ROOM, { room_id: roomId });
    }

    /**
     * Leave a chat room
     */
    leaveRoom(roomId) {
        return this.send(this.Events.LEAVE_ROOM, { room_id: roomId });
    }

    /**
     * Send a chat message
     */
    sendMessage(roomId, message) {
        return this.send(this.Events.SEND_MESSAGE, {
            room_id: roomId,
            message: message,
        });
    }

    /**
     * Send typing indicator
     */
    sendTyping(roomId, isTyping) {
        return this.send(this.Events.TYPING, {
            room_id: roomId,
            is_typing: isTyping,
        });
    }

    /**
     * Mark messages as read
     */
    markRead(roomId) {
        return this.send(this.Events.MARK_READ, { room_id: roomId });
    }

    /**
     * Send ping (keepalive)
     */
    sendPing() {
        return this.send(this.Events.PING, {});
    }

    /**
     * Register event handler
     */
    on(event, handler) {
        if (!this.eventHandlers[event]) {
            this.eventHandlers[event] = [];
        }
        this.eventHandlers[event].push(handler);
    }

    /**
     * Remove event handler
     */
    off(event, handler) {
        if (this.eventHandlers[event]) {
            this.eventHandlers[event] = this.eventHandlers[event].filter(h => h !== handler);
        }
    }

    /**
     * Emit event to handlers
     */
    emit(event, data) {
        if (this.eventHandlers[event]) {
            this.eventHandlers[event].forEach(handler => {
                try {
                    handler(data);
                } catch (error) {
                    console.error(`Error in event handler for ${event}:`, error);
                }
            });
        }
    }

    /**
     * Start ping interval
     */
    startPingInterval() {
        this.pingInterval = setInterval(() => {
            if (this.isConnected) {
                this.sendPing();
            }
        }, 30000); // Ping every 30 seconds
    }

    /**
     * Stop ping interval
     */
    stopPingInterval() {
        if (this.pingInterval) {
            clearInterval(this.pingInterval);
            this.pingInterval = null;
        }
    }

    /**
     * Update connection status UI
     */
    updateConnectionStatus(status) {
        const statusEl = document.getElementById('connectionStatus');
        if (statusEl) {
            statusEl.className = 'connection-status';

            switch (status) {
                case 'connecting':
                    statusEl.classList.add('connecting');
                    statusEl.textContent = 'Connecting...';
                    break;
                case 'connected':
                    statusEl.style.display = 'none';
                    break;
                case 'disconnected':
                    statusEl.classList.add('disconnected');
                    statusEl.textContent = 'Disconnected. Reconnecting...';
                    break;
            }
        }
    }

    /**
     * Disconnect WebSocket
     */
    disconnect() {
        this.stopPingInterval();
        if (this.ws) {
            this.ws.close(1000, 'User disconnected');
            this.ws = null;
        }
        this.isConnected = false;
    }
}

// Create global instance
window.wsManager = new WebSocketManager();
