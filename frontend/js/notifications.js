/**
 * Notifications Manager
 *
 * Handles:
 * - Loading notifications from API
 * - Displaying notifications in panel
 * - Marking as read
 * - Clearing notifications
 * - Browser notifications (optional)
 */

class NotificationsManager {
    constructor() {
        this.notifications = [];
        this.unreadCount = 0;
    }

    /**
     * Initialize notifications
     */
    async init() {
        await this.loadNotifications();
        await this.updateBadge();

        // Request browser notification permission
        this.requestNotificationPermission();
    }

    /**
     * Load notifications from API
     */
    async loadNotifications() {
        try {
            const response = await NotificationAPI.getNotifications(50);
            this.notifications = response.notifications || [];
            return this.notifications;
        } catch (error) {
            console.error('Failed to load notifications:', error);
            return [];
        }
    }

    /**
     * Get notification count
     */
    async updateBadge() {
        try {
            const response = await NotificationAPI.getCount();
            this.unreadCount = response.count || 0;
            this.updateBadgeUI();
        } catch (error) {
            console.error('Failed to get notification count:', error);
        }
    }

    /**
     * Update badge UI
     */
    updateBadgeUI() {
        const badge = document.getElementById('notificationBadge');
        if (badge) {
            if (this.unreadCount > 0) {
                badge.textContent = this.unreadCount > 99 ? '99+' : this.unreadCount;
                badge.style.display = 'inline';
            } else {
                badge.style.display = 'none';
            }
        }
    }

    /**
     * Render notifications in panel
     */
    renderNotifications(container) {
        if (!container) return;

        if (this.notifications.length === 0) {
            container.innerHTML = `
                <div class="empty-state" style="padding: 40px 20px; text-align: center;">
                    <div style="font-size: 48px; margin-bottom: 15px;">🔔</div>
                    <p style="color: var(--gray-500);">No notifications</p>
                </div>
            `;
            return;
        }

        container.innerHTML = this.notifications.map(notification => `
            <div class="notification-item ${notification.status === 'pending' ? 'unread' : ''}"
                 data-id="${notification.id}"
                 onclick="notificationsManager.handleNotificationClick(${notification.id})">
                <div class="notification-title">${this.getNotificationIcon(notification.type)} ${notification.title}</div>
                <div class="notification-body">${notification.body}</div>
                <div class="notification-time">${this.formatTime(notification.created_at)}</div>
            </div>
        `).join('');
    }

    /**
     * Get notification icon based on type
     */
    getNotificationIcon(type) {
        const icons = {
            'new_message': '💬',
            'mention': '@',
            'room_invite': '📩',
            'user_joined_room': '👋',
            'user_left_room': '👋',
            'unread_reminder': '🔔',
        };
        return icons[type] || '🔔';
    }

    /**
     * Format timestamp
     */
    formatTime(timestamp) {
        const date = new Date(timestamp);
        const now = new Date();
        const diff = now - date;

        // Less than 1 minute
        if (diff < 60000) {
            return 'Just now';
        }

        // Less than 1 hour
        if (diff < 3600000) {
            const mins = Math.floor(diff / 60000);
            return `${mins} min${mins > 1 ? 's' : ''} ago`;
        }

        // Less than 24 hours
        if (diff < 86400000) {
            const hours = Math.floor(diff / 3600000);
            return `${hours} hour${hours > 1 ? 's' : ''} ago`;
        }

        // More than 24 hours
        return date.toLocaleDateString();
    }

    /**
     * Handle notification click
     */
    async handleNotificationClick(notificationId) {
        try {
            await NotificationAPI.markAsRead(notificationId);

            // Update local state
            const notification = this.notifications.find(n => n.id === notificationId);
            if (notification) {
                notification.status = 'read';
            }

            // Update badge
            await this.updateBadge();

            // Re-render if panel is open
            const panelContent = document.getElementById('panelContent');
            if (panelContent && document.getElementById('rightPanel').classList.contains('show')) {
                this.renderNotifications(panelContent);
            }

            // Navigate to relevant room if notification has room data
            if (notification && notification.data && notification.data.room_id) {
                if (typeof selectRoom === 'function') {
                    selectRoom(notification.data.room_id);
                }
            }

        } catch (error) {
            console.error('Failed to mark notification as read:', error);
        }
    }

    /**
     * Mark all as read
     */
    async markAllAsRead() {
        try {
            await NotificationAPI.markAllAsRead();

            // Update local state
            this.notifications.forEach(n => n.status = 'read');
            this.unreadCount = 0;
            this.updateBadgeUI();

            // Re-render
            const panelContent = document.getElementById('panelContent');
            if (panelContent) {
                this.renderNotifications(panelContent);
            }

        } catch (error) {
            console.error('Failed to mark all as read:', error);
        }
    }

    /**
     * Clear all notifications
     */
    async clearAll() {
        try {
            await NotificationAPI.clearAll();

            // Update local state
            this.notifications = [];
            this.unreadCount = 0;
            this.updateBadgeUI();

            // Re-render
            const panelContent = document.getElementById('panelContent');
            if (panelContent) {
                this.renderNotifications(panelContent);
            }

        } catch (error) {
            console.error('Failed to clear notifications:', error);
        }
    }

    /**
     * Request browser notification permission
     */
    requestNotificationPermission() {
        if ('Notification' in window && Notification.permission === 'default') {
            Notification.requestPermission();
        }
    }

    /**
     * Show browser notification
     */
    showBrowserNotification(title, body, icon = '💬') {
        if ('Notification' in window && Notification.permission === 'granted') {
            new Notification(title, {
                body: body,
                icon: icon,
            });
        }
    }

    /**
     * Handle new notification (from WebSocket)
     */
    handleNewNotification(notification) {
        // Add to local list
        this.notifications.unshift(notification);
        this.unreadCount++;
        this.updateBadgeUI();

        // Show browser notification
        this.showBrowserNotification(notification.title, notification.body);

        // Re-render if panel is open
        const panelContent = document.getElementById('panelContent');
        const rightPanel = document.getElementById('rightPanel');
        if (panelContent && rightPanel && rightPanel.classList.contains('show')) {
            const panelTitle = document.getElementById('panelTitle');
            if (panelTitle && panelTitle.textContent === 'Notifications') {
                this.renderNotifications(panelContent);
            }
        }
    }
}

// Create global instance
window.notificationsManager = new NotificationsManager();
