/**
 * API Helper - All HTTP API calls for the Chat Application
 *
 * Same Origin: Frontend served from FastAPI (cookies work!)
 * Authentication: JWT tokens stored in HTTP-only cookies
 */

const API_BASE_URL = '';  // Same origin - use relative paths

/**
 * Check if currently on chat page (only redirect from chat page)
 */
function isOnChatPage() {
    const href = window.location.href.toLowerCase();
    return href.includes('chat.html');
}

/**
 * Generic fetch wrapper with error handling
 */
async function apiCall(endpoint, options = {}, skipAuthRedirect = false) {
    const url = `${API_BASE_URL}${endpoint}`;

    const defaultOptions = {
        credentials: 'include', // Important: Send cookies with requests
        headers: {
            'Content-Type': 'application/json',
        },
    };

    const finalOptions = {
        ...defaultOptions,
        ...options,
        headers: {
            ...defaultOptions.headers,
            ...options.headers,
        },
    };

    try {
        const response = await fetch(url, finalOptions);

        // Handle 401 Unauthorized
        if (response.status === 401) {
            // Only try refresh and redirect if on chat page
            if (isOnChatPage() && !skipAuthRedirect) {
                // Try to refresh token first
                const refreshed = await refreshToken();
                if (refreshed) {
                    // Retry the original request
                    return await fetch(url, finalOptions).then(r => handleResponse(r));
                }

                // Redirect to login if refresh failed
                window.location.href = 'index.html';
                return null;
            }

            // On login page - just throw error, don't redirect
            throw new Error('Not authenticated');
        }

        return await handleResponse(response);
    } catch (error) {
        console.error('API Error:', error);
        throw error;
    }
}

/**
 * Handle API response
 */
async function handleResponse(response) {
    const data = await response.json().catch(() => null);

    if (!response.ok) {
        const errorMessage = data?.detail || 'An error occurred';
        throw new Error(errorMessage);
    }

    return data;
}

/**
 * Refresh access token using refresh token
 */
async function refreshToken() {
    try {
        const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
            method: 'POST',
            credentials: 'include',
        });
        return response.ok;
    } catch {
        return false;
    }
}

// ============================================
// AUTH API
// ============================================

const AuthAPI = {
    /**
     * Register a new user
     */
    async register(username, email, password) {
        return apiCall('/auth/register', {
            method: 'POST',
            body: JSON.stringify({ username, email, password }),
        });
    },

    /**
     * Login user
     */
    async login(email, password) {
        return apiCall('/auth/login', {
            method: 'POST',
            body: JSON.stringify({ email, password }),
        });
    },

    /**
     * Logout user (current device or all)
     */
    async logout(logoutAll = false) {
        return apiCall(`/auth/logout?logout_all=${logoutAll}`, {
            method: 'POST',
        });
    },

    /**
     * Get active sessions
     */
    async getSessions() {
        return apiCall('/auth/sessions');
    },

    /**
     * Get user online status
     */
    async getUserStatus(userId) {
        return apiCall(`/auth/status/${userId}`);
    },
};

// ============================================
// CHAT API
// ============================================

const ChatAPI = {
    /**
     * Create a new room
     */
    async createRoom(type, name, userIds) {
        return apiCall('/chat/rooms', {
            method: 'POST',
            body: JSON.stringify({ type, name, user_ids: userIds }),
        });
    },

    /**
     * Get all rooms for current user
     */
    async getRooms() {
        return apiCall('/chat/rooms');
    },

    /**
     * Add users to a room
     */
    async addUsersToRoom(roomId, userIds) {
        return apiCall(`/chat/rooms/${roomId}/users`, {
            method: 'POST',
            body: JSON.stringify({ user_ids: userIds }),
        });
    },

    /**
     * Remove user from room
     */
    async removeUserFromRoom(roomId, userId) {
        return apiCall(`/chat/rooms/${roomId}/users/${userId}`, {
            method: 'DELETE',
        });
    },

    /**
     * Leave a room
     */
    async leaveRoom(roomId) {
        return apiCall(`/chat/rooms/${roomId}/leave`, {
            method: 'POST',
        });
    },

    /**
     * Get room members
     */
    async getRoomMembers(roomId) {
        return apiCall(`/chat/rooms/${roomId}/members`);
    },

    /**
     * Send a message via HTTP (alternative to WebSocket)
     */
    async sendMessage(roomId, message) {
        return apiCall('/chat/messages', {
            method: 'POST',
            body: JSON.stringify({ room_id: roomId, message }),
        });
    },

    /**
     * Get messages from a room
     */
    async getMessages(roomId, page = 1, limit = 50) {
        return apiCall(`/chat/rooms/${roomId}/messages?page=${page}&limit=${limit}`);
    },
};

// ============================================
// NOTIFICATION API
// ============================================

const NotificationAPI = {
    /**
     * Get notifications
     */
    async getNotifications(limit = 50) {
        return apiCall(`/notifications?limit=${limit}`);
    },

    /**
     * Get notification count
     */
    async getCount() {
        return apiCall('/notifications/count');
    },

    /**
     * Mark notification as read
     */
    async markAsRead(notificationId) {
        return apiCall(`/notifications/${notificationId}/read`, {
            method: 'POST',
        });
    },

    /**
     * Mark all notifications as read
     */
    async markAllAsRead() {
        return apiCall('/notifications/read-all', {
            method: 'POST',
        });
    },

    /**
     * Clear all notifications
     */
    async clearAll() {
        return apiCall('/notifications', {
            method: 'DELETE',
        });
    },
};

// ============================================
// USER API (for getting user list)
// ============================================

const UserAPI = {
    /**
     * Get all users (for room creation)
     */
    async getAllUsers() {
        return apiCall('/auth/users');
    },
};

// Export for use in other files
window.API_BASE_URL = API_BASE_URL;
window.AuthAPI = AuthAPI;
window.ChatAPI = ChatAPI;
window.NotificationAPI = NotificationAPI;
window.UserAPI = UserAPI;
