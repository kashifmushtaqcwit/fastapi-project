/**
 * Chat Application Main Logic
 *
 * Handles:
 * - Room management (create, list, select)
 * - Messages (send, receive, display)
 * - User interactions
 * - WebSocket events
 * - UI updates
 */

// ============================================
// STATE
// ============================================

const AppState = {
    currentUser: null,
    currentRoom: null,
    rooms: [],
    messages: {},
    members: {},
    allUsers: [], // For user selection in modals
    selectedUsers: [], // For create room / add users
    typingUsers: {}, // Track who is typing in each room
};

// ============================================
// INITIALIZATION
// ============================================

document.addEventListener('DOMContentLoaded', async () => {
    try {
        // Check authentication
        await checkAuth();

        // Load initial data
        await loadRooms();

        // Initialize notifications
        await notificationsManager.init();

        // Connect WebSocket
        await wsManager.connect();

        // Setup WebSocket event handlers
        setupWebSocketHandlers();

        // Setup UI event handlers
        setupUIHandlers();

    } catch (error) {
        console.error('Initialization error:', error);
        // Redirect to login if auth fails
        window.location.href = 'index.html';
    }
});

/**
 * Check if user is authenticated
 */
async function checkAuth() {
    const response = await AuthAPI.getSessions();
    if (!response || response.count === 0) {
        throw new Error('Not authenticated');
    }

    // Store current user info from session
    if (response.sessions && response.sessions.length > 0) {
        // We need user info - let's get it from a different source
        // For now, store session info
        AppState.currentUser = {
            id: parseInt(response.sessions[0].user_id),
            // Username will be set when we get 'connected' event from WebSocket
        };
    }
}

// ============================================
// ROOM MANAGEMENT
// ============================================

/**
 * Load all rooms for current user
 */
async function loadRooms() {
    try {
        const response = await ChatAPI.getRooms();
        AppState.rooms = response.rooms || [];
        renderRooms();
    } catch (error) {
        console.error('Failed to load rooms:', error);
    }
}

/**
 * Render rooms list in sidebar
 */
function renderRooms() {
    const roomsList = document.getElementById('roomsList');

    if (AppState.rooms.length === 0) {
        roomsList.innerHTML = `
            <li style="padding: 20px; text-align: center; color: var(--gray-500);">
                No rooms yet. Create one!
            </li>
        `;
        return;
    }

    roomsList.innerHTML = AppState.rooms.map(room => `
        <li class="room-item ${AppState.currentRoom?.id === room.id ? 'active' : ''}"
            data-room-id="${room.id}"
            onclick="selectRoom(${room.id})">
            <div class="room-avatar ${room.type === 'group' ? 'group' : ''}">
                ${room.name ? room.name.charAt(0).toUpperCase() : (room.type === 'group' ? 'G' : 'P')}
            </div>
            <div class="room-details">
                <div class="room-name">${room.name || 'Private Chat'}</div>
                <div class="room-type">${room.type === 'group' ? 'Group' : 'Private'}</div>
            </div>
            <span class="unread-badge" id="unread-${room.id}" style="display: none;">0</span>
        </li>
    `).join('');
}

/**
 * Select a room
 */
async function selectRoom(roomId) {
    const room = AppState.rooms.find(r => r.id === roomId);
    if (!room) return;

    // Leave previous room if any
    if (AppState.currentRoom && AppState.currentRoom.id !== roomId) {
        wsManager.leaveRoom(AppState.currentRoom.id);
    }

    AppState.currentRoom = room;

    // Update UI
    document.getElementById('emptyState').style.display = 'none';
    document.getElementById('chatContent').style.display = 'flex';

    // Update room info in header
    document.getElementById('chatRoomName').textContent = room.name || 'Private Chat';
    document.getElementById('chatRoomAvatar').textContent = room.name ? room.name.charAt(0).toUpperCase() : 'P';
    document.getElementById('chatRoomAvatar').className = `room-avatar ${room.type === 'group' ? 'group' : ''}`;

    // Update active state in sidebar
    document.querySelectorAll('.room-item').forEach(item => {
        item.classList.remove('active');
        if (parseInt(item.dataset.roomId) === roomId) {
            item.classList.add('active');
        }
    });

    // Load messages
    await loadMessages(roomId);

    // Load members
    await loadRoomMembers(roomId);

    // Join room via WebSocket
    wsManager.joinRoom(roomId);

    // Mark messages as read
    wsManager.markRead(roomId);

    // Reset unread badge
    const unreadBadge = document.getElementById(`unread-${roomId}`);
    if (unreadBadge) {
        unreadBadge.style.display = 'none';
    }

    // Focus message input
    document.getElementById('messageInput').focus();
}

// ============================================
// MESSAGE MANAGEMENT
// ============================================

/**
 * Load messages for a room
 */
async function loadMessages(roomId, page = 1) {
    try {
        const response = await ChatAPI.getMessages(roomId, page, 50);
        AppState.messages[roomId] = response.messages || [];

        // Messages come in descending order (newest first), reverse for display
        renderMessages(AppState.messages[roomId].slice().reverse());

        // Scroll to bottom
        scrollToBottom();

    } catch (error) {
        console.error('Failed to load messages:', error);
    }
}

/**
 * Render messages in chat container
 */
function renderMessages(messages) {
    const container = document.getElementById('messagesContainer');

    if (messages.length === 0) {
        container.innerHTML = `
            <div style="text-align: center; color: var(--gray-500); padding: 40px;">
                No messages yet. Start the conversation!
            </div>
        `;
        return;
    }

    container.innerHTML = messages.map(msg => {
        const isOwn = msg.sender_id === AppState.currentUser?.id;
        const senderName = getSenderName(msg.sender_id);
        const initial = senderName.charAt(0).toUpperCase();

        return `
            <div class="message ${isOwn ? 'own' : ''}">
                <div class="message-avatar">${initial}</div>
                <div class="message-content">
                    <div class="message-sender">${isOwn ? 'You' : senderName}</div>
                    <div class="message-text">${escapeHtml(msg.message)}</div>
                    <div class="message-time">${formatMessageTime(msg.created_at)}</div>
                </div>
            </div>
        `;
    }).join('');
}

/**
 * Add a new message to the UI
 */
function addMessage(message) {
    const container = document.getElementById('messagesContainer');
    const isOwn = message.sender_id === AppState.currentUser?.id;
    const senderName = message.sender_name || getSenderName(message.sender_id);
    const initial = senderName.charAt(0).toUpperCase();

    // Remove "no messages" placeholder if exists
    if (container.querySelector('div[style*="text-align: center"]')) {
        container.innerHTML = '';
    }

    const messageHtml = `
        <div class="message ${isOwn ? 'own' : ''}">
            <div class="message-avatar">${initial}</div>
            <div class="message-content">
                <div class="message-sender">${isOwn ? 'You' : senderName}</div>
                <div class="message-text">${escapeHtml(message.message)}</div>
                <div class="message-time">${formatMessageTime(message.created_at || new Date().toISOString())}</div>
            </div>
        </div>
    `;

    container.insertAdjacentHTML('beforeend', messageHtml);
    scrollToBottom();
}

/**
 * Send a message
 */
function sendMessage() {
    const input = document.getElementById('messageInput');
    const message = input.value.trim();

    if (!message || !AppState.currentRoom) return;

    // Send via WebSocket
    wsManager.sendMessage(AppState.currentRoom.id, message);

    // Clear input
    input.value = '';

    // Stop typing indicator
    wsManager.sendTyping(AppState.currentRoom.id, false);
}

// ============================================
// ROOM MEMBERS
// ============================================

/**
 * Load room members
 */
async function loadRoomMembers(roomId) {
    try {
        const response = await ChatAPI.getRoomMembers(roomId);
        AppState.members[roomId] = response.members || [];

        // Update member count in header
        const memberCount = AppState.members[roomId].length;
        document.getElementById('chatRoomMeta').textContent =
            `${AppState.currentRoom?.type === 'group' ? 'Group' : 'Private'} - ${memberCount} member${memberCount !== 1 ? 's' : ''}`;

    } catch (error) {
        console.error('Failed to load members:', error);
    }
}

/**
 * Render members in right panel
 */
function renderMembers() {
    const container = document.getElementById('panelContent');
    const members = AppState.members[AppState.currentRoom?.id] || [];

    if (members.length === 0) {
        container.innerHTML = '<p style="text-align: center; color: var(--gray-500);">No members</p>';
        return;
    }

    container.innerHTML = members.map(member => `
        <div class="member-item">
            <div class="user-avatar">${member.username.charAt(0).toUpperCase()}</div>
            <div class="member-info">
                <div class="member-name">${member.username}</div>
                <div class="member-role ${member.role === 'admin' ? 'admin' : ''}">${member.role}</div>
            </div>
            <div class="member-status" id="status-${member.user_id}"></div>
        </div>
    `).join('');
}

/**
 * Get sender name by ID
 */
function getSenderName(senderId) {
    if (AppState.currentRoom) {
        const members = AppState.members[AppState.currentRoom.id] || [];
        const member = members.find(m => m.user_id === senderId);
        if (member) return member.username;
    }
    return `User ${senderId}`;
}

// ============================================
// WEBSOCKET EVENT HANDLERS
// ============================================

function setupWebSocketHandlers() {
    const ws = wsManager;

    // Connected
    ws.on(ws.Events.CONNECTED, (data) => {
        console.log('Connected:', data);
        if (data.user_id) {
            AppState.currentUser = {
                id: data.user_id,
                username: data.username,
            };
            // Update UI with username
            document.getElementById('userName').textContent = data.username;
            document.getElementById('userAvatar').textContent = data.username.charAt(0).toUpperCase();
        }
    });

    // Unread counts for all rooms (received on connect)
    ws.on(ws.Events.UNREAD_COUNTS, (data) => {
        console.log('Unread counts:', data);
        if (data.counts) {
            // Update all room badges
            for (const [roomId, count] of Object.entries(data.counts)) {
                updateUnreadBadge(parseInt(roomId), count);
            }
        }
    });

    // Room joined
    ws.on(ws.Events.ROOM_JOINED, (data) => {
        console.log('Room joined:', data);
        // Update unread count
        if (data.unread_count > 0) {
            const badge = document.getElementById(`unread-${data.room_id}`);
            if (badge && data.room_id !== AppState.currentRoom?.id) {
                badge.textContent = data.unread_count;
                badge.style.display = 'inline';
            }
        }
    });

    // New message
    ws.on(ws.Events.NEW_MESSAGE, (data) => {
        console.log('New message:', data);

        // Add to UI if in the same room
        if (data.room_id === AppState.currentRoom?.id) {
            addMessage(data);
            // Mark as read
            wsManager.markRead(data.room_id);
        } else {
            // Update unread badge for other rooms
            const badge = document.getElementById(`unread-${data.room_id}`);
            if (badge) {
                const current = parseInt(badge.textContent) || 0;
                badge.textContent = current + 1;
                badge.style.display = 'inline';
            }

            // Show browser notification
            notificationsManager.showBrowserNotification(
                `New message from ${data.sender_name}`,
                data.message.substring(0, 50)
            );
        }
    });

    // Message sent confirmation
    ws.on(ws.Events.MESSAGE_SENT, (data) => {
        console.log('Message sent:', data);
        addMessage(data);
    });

    // Typing indicator
    ws.on(ws.Events.USER_TYPING, (data) => {
        if (data.room_id === AppState.currentRoom?.id) {
            updateTypingIndicator(data);
        }
    });

    // User online
    ws.on(ws.Events.USER_ONLINE, (data) => {
        console.log('User online:', data);
        const statusEl = document.getElementById(`status-${data.user_id}`);
        if (statusEl) {
            statusEl.classList.add('online');
        }
    });

    // User offline
    ws.on(ws.Events.USER_OFFLINE, (data) => {
        console.log('User offline:', data);
        const statusEl = document.getElementById(`status-${data.user_id}`);
        if (statusEl) {
            statusEl.classList.remove('online');
        }
    });

    // Notification (real-time)
    ws.on(ws.Events.NOTIFICATION, (data) => {
        console.log('Notification received:', data);
        // Handle via notifications manager
        notificationsManager.handleNewNotification(data);
    });

    // Error
    ws.on(ws.Events.ERROR, (data) => {
        console.error('WebSocket error:', data);
        alert(data.message || 'An error occurred');
    });
}

// ============================================
// UI EVENT HANDLERS
// ============================================

function setupUIHandlers() {
    // Send message button
    document.getElementById('btnSend').addEventListener('click', sendMessage);

    // Send message on Enter
    document.getElementById('messageInput').addEventListener('keypress', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    });

    // Typing indicator
    let typingTimeout;
    document.getElementById('messageInput').addEventListener('input', () => {
        if (AppState.currentRoom) {
            wsManager.sendTyping(AppState.currentRoom.id, true);

            clearTimeout(typingTimeout);
            typingTimeout = setTimeout(() => {
                wsManager.sendTyping(AppState.currentRoom.id, false);
            }, 2000);
        }
    });

    // Create room button
    document.getElementById('btnCreateRoom').addEventListener('click', () => {
        openCreateRoomModal();
    });

    // Confirm create room
    document.getElementById('btnConfirmCreateRoom').addEventListener('click', createRoom);

    // Add users button
    document.getElementById('btnAddUsers').addEventListener('click', () => {
        if (AppState.currentRoom?.type === 'group') {
            openAddUsersModal();
        } else {
            alert('Cannot add users to a private chat');
        }
    });

    // Confirm add users
    document.getElementById('btnConfirmAddUsers').addEventListener('click', addUsersToRoom);

    // View members button
    document.getElementById('btnViewMembers').addEventListener('click', () => {
        showMembersPanel();
    });

    // Leave room button
    document.getElementById('btnLeaveRoom').addEventListener('click', leaveRoom);

    // Notifications button
    document.getElementById('btnNotifications').addEventListener('click', () => {
        showNotificationsPanel();
    });

    // Close panel button
    document.getElementById('btnClosePanel').addEventListener('click', () => {
        document.getElementById('rightPanel').classList.remove('show');
    });

    // Mark all read
    document.getElementById('btnMarkAllRead').addEventListener('click', () => {
        notificationsManager.markAllAsRead();
    });

    // Clear notifications
    document.getElementById('btnClearNotifications').addEventListener('click', () => {
        notificationsManager.clearAll();
    });

    // Logout button
    document.getElementById('btnLogout').addEventListener('click', logout);

    // Room type change (show/hide room name)
    document.querySelectorAll('input[name="roomType"]').forEach(radio => {
        radio.addEventListener('change', (e) => {
            document.getElementById('roomNameGroup').style.display =
                e.target.value === 'group' ? 'block' : 'none';
        });
    });
}

// ============================================
// MODALS
// ============================================

/**
 * Open create room modal
 */
async function openCreateRoomModal() {
    AppState.selectedUsers = [];
    document.getElementById('roomName').value = '';
    document.getElementById('selectedUsersCount').textContent = 'Selected: 0 users';

    // Load users (you may need to add this endpoint)
    await loadAllUsers();
    renderUserSelectList('userSelectList', 'userSearch');

    document.getElementById('createRoomModal').classList.add('show');
}

/**
 * Open add users modal
 */
async function openAddUsersModal() {
    AppState.selectedUsers = [];
    document.getElementById('addSelectedUsersCount').textContent = 'Selected: 0 users';

    await loadAllUsers();

    // Filter out existing members
    const currentMembers = AppState.members[AppState.currentRoom?.id] || [];
    const memberIds = currentMembers.map(m => m.user_id);
    AppState.allUsers = AppState.allUsers.filter(u => !memberIds.includes(u.id));

    renderUserSelectList('addUserSelectList', 'addUserSearch');

    document.getElementById('addUsersModal').classList.add('show');
}

/**
 * Close modal
 */
function closeModal(modalId) {
    document.getElementById(modalId).classList.remove('show');
}

/**
 * Load all users for selection
 */
async function loadAllUsers() {
    try {
        // Try to get users from sessions or a dedicated endpoint
        // This is a simplified version - you may need to add a /users endpoint
        const response = await UserAPI.getAllUsers();
        AppState.allUsers = response.users || [];
    } catch (error) {
        console.error('Failed to load users:', error);
        AppState.allUsers = [];
    }
}

/**
 * Render user select list
 */
function renderUserSelectList(listId, searchId) {
    const list = document.getElementById(listId);
    const search = document.getElementById(searchId);

    const renderUsers = (filter = '') => {
        const filtered = AppState.allUsers.filter(u =>
            u.username.toLowerCase().includes(filter.toLowerCase()) ||
            u.email.toLowerCase().includes(filter.toLowerCase())
        );

        if (filtered.length === 0) {
            list.innerHTML = '<p style="padding: 15px; text-align: center; color: var(--gray-500);">No users found</p>';
            return;
        }

        list.innerHTML = filtered.map(user => `
            <div class="user-select-item ${AppState.selectedUsers.includes(user.id) ? 'selected' : ''}"
                 data-user-id="${user.id}"
                 onclick="toggleUserSelect(${user.id})">
                <input type="checkbox" ${AppState.selectedUsers.includes(user.id) ? 'checked' : ''}>
                <div class="user-avatar">${user.username.charAt(0).toUpperCase()}</div>
                <div>
                    <div style="font-weight: 500;">${user.username}</div>
                    <div style="font-size: 12px; color: var(--gray-500);">${user.email}</div>
                </div>
            </div>
        `).join('');
    };

    renderUsers();

    search.addEventListener('input', (e) => {
        renderUsers(e.target.value);
    });
}

/**
 * Toggle user selection
 */
function toggleUserSelect(userId) {
    const index = AppState.selectedUsers.indexOf(userId);
    if (index === -1) {
        AppState.selectedUsers.push(userId);
    } else {
        AppState.selectedUsers.splice(index, 1);
    }

    // Update UI
    document.querySelectorAll(`.user-select-item[data-user-id="${userId}"]`).forEach(item => {
        item.classList.toggle('selected');
        item.querySelector('input[type="checkbox"]').checked = AppState.selectedUsers.includes(userId);
    });

    // Update count
    document.getElementById('selectedUsersCount').textContent = `Selected: ${AppState.selectedUsers.length} users`;
    document.getElementById('addSelectedUsersCount').textContent = `Selected: ${AppState.selectedUsers.length} users`;
}

// ============================================
// ROOM ACTIONS
// ============================================

/**
 * Create a new room
 */
async function createRoom() {
    const roomType = document.querySelector('input[name="roomType"]:checked').value;
    const roomName = document.getElementById('roomName').value.trim();

    if (AppState.selectedUsers.length === 0) {
        alert('Please select at least one user');
        return;
    }

    if (roomType === 'private' && AppState.selectedUsers.length !== 1) {
        alert('Private room requires exactly 1 other user');
        return;
    }

    if (roomType === 'group' && !roomName) {
        alert('Please enter a room name for group chat');
        return;
    }

    try {
        const response = await ChatAPI.createRoom(
            roomType,
            roomType === 'group' ? roomName : null,
            AppState.selectedUsers
        );

        // Close modal
        closeModal('createRoomModal');

        // Reload rooms
        await loadRooms();

        // Select the new room
        selectRoom(response.id);

    } catch (error) {
        alert(error.message || 'Failed to create room');
    }
}

/**
 * Add users to room
 */
async function addUsersToRoom() {
    if (!AppState.currentRoom || AppState.selectedUsers.length === 0) {
        alert('Please select users to add');
        return;
    }

    try {
        await ChatAPI.addUsersToRoom(AppState.currentRoom.id, AppState.selectedUsers);

        // Close modal
        closeModal('addUsersModal');

        // Reload members
        await loadRoomMembers(AppState.currentRoom.id);

        alert('Users added successfully');

    } catch (error) {
        alert(error.message || 'Failed to add users');
    }
}

/**
 * Leave current room
 */
async function leaveRoom() {
    if (!AppState.currentRoom) return;

    if (!confirm('Are you sure you want to leave this room?')) return;

    try {
        await ChatAPI.leaveRoom(AppState.currentRoom.id);

        // Leave via WebSocket
        wsManager.leaveRoom(AppState.currentRoom.id);

        // Reset state
        AppState.currentRoom = null;

        // Update UI
        document.getElementById('emptyState').style.display = 'flex';
        document.getElementById('chatContent').style.display = 'none';

        // Reload rooms
        await loadRooms();

    } catch (error) {
        alert(error.message || 'Failed to leave room');
    }
}

// ============================================
// PANELS
// ============================================

/**
 * Show members panel
 */
function showMembersPanel() {
    const panel = document.getElementById('rightPanel');
    const title = document.getElementById('panelTitle');
    const footer = document.getElementById('panelFooter');

    title.textContent = 'Members';
    footer.style.display = 'none';

    renderMembers();

    panel.classList.add('show');
}

/**
 * Show notifications panel
 */
async function showNotificationsPanel() {
    const panel = document.getElementById('rightPanel');
    const title = document.getElementById('panelTitle');
    const content = document.getElementById('panelContent');
    const footer = document.getElementById('panelFooter');

    title.textContent = 'Notifications';
    footer.style.display = 'flex';

    // Load and render notifications
    await notificationsManager.loadNotifications();
    notificationsManager.renderNotifications(content);

    panel.classList.add('show');
}

// ============================================
// HELPER FUNCTIONS
// ============================================

/**
 * Update typing indicator
 */
function updateTypingIndicator(data) {
    const indicator = document.getElementById('typingIndicator');
    const roomTyping = AppState.typingUsers[data.room_id] || {};

    if (data.is_typing) {
        roomTyping[data.user_id] = data.username;
    } else {
        delete roomTyping[data.user_id];
    }

    AppState.typingUsers[data.room_id] = roomTyping;

    const typingNames = Object.values(roomTyping);
    if (typingNames.length > 0) {
        indicator.textContent = typingNames.length === 1
            ? `${typingNames[0]} is typing...`
            : `${typingNames.length} people are typing...`;
        indicator.classList.add('show');
    } else {
        indicator.classList.remove('show');
    }
}

/**
 * Update unread badge for a room
 */
function updateUnreadBadge(roomId, count) {
    const badge = document.getElementById(`unread-${roomId}`);
    if (badge) {
        if (count > 0) {
            badge.textContent = count > 99 ? '99+' : count;
            badge.style.display = 'inline';
        } else {
            badge.textContent = '0';
            badge.style.display = 'none';
        }
    }
}

/**
 * Scroll messages container to bottom
 */
function scrollToBottom() {
    const container = document.getElementById('messagesContainer');
    container.scrollTop = container.scrollHeight;
}

/**
 * Format message time
 */
function formatMessageTime(timestamp) {
    const date = new Date(timestamp);
    const now = new Date();

    // Same day - show time only
    if (date.toDateString() === now.toDateString()) {
        return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    }

    // Different day - show date and time
    return date.toLocaleDateString([], { month: 'short', day: 'numeric' }) +
        ' ' + date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

/**
 * Escape HTML to prevent XSS
 */
function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

/**
 * Logout
 */
async function logout() {
    try {
        // Disconnect WebSocket
        wsManager.disconnect();

        // Logout via API
        await AuthAPI.logout(false);

        // Redirect to login
        window.location.href = 'index.html';

    } catch (error) {
        console.error('Logout error:', error);
        // Redirect anyway
        window.location.href = 'index.html';
    }
}

// Make functions globally available for inline onclick handlers
window.selectRoom = selectRoom;
window.toggleUserSelect = toggleUserSelect;
window.closeModal = closeModal;
