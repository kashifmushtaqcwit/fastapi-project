/**
 * Authentication Page Logic
 * Handles login and registration forms
 */

document.addEventListener('DOMContentLoaded', () => {
    // Check if already logged in
    checkAuthStatus();

    // Tab switching
    setupTabs();

    // Form submissions
    setupForms();
});

/**
 * Check if user is already logged in
 */
async function checkAuthStatus() {
    try {
        // Direct fetch without redirect logic
        const response = await fetch(`${API_BASE_URL}/auth/sessions`, {
            credentials: 'include',
            headers: { 'Content-Type': 'application/json' }
        });

        if (response.ok) {
            const data = await response.json();
            if (data && data.count > 0) {
                // User is logged in, redirect to chat
                window.location.href = 'chat.html';
            }
        }
        // If not ok (401), just stay on login page - no action needed
    } catch (error) {
        // Not logged in or network error, stay on login page
        console.log('Not authenticated or network error');
    }
}

/**
 * Setup tab switching between Login and Register
 */
function setupTabs() {
    const tabs = document.querySelectorAll('.auth-tab');
    const forms = document.querySelectorAll('.auth-form');

    tabs.forEach(tab => {
        tab.addEventListener('click', () => {
            const targetTab = tab.dataset.tab;

            // Update active tab
            tabs.forEach(t => t.classList.remove('active'));
            tab.classList.add('active');

            // Show corresponding form
            forms.forEach(form => {
                form.classList.remove('active');
                if (form.id === `${targetTab}Form`) {
                    form.classList.add('active');
                }
            });

            // Clear alert
            hideAlert();
        });
    });
}

/**
 * Setup form submissions
 */
function setupForms() {
    // Login form
    const loginForm = document.getElementById('loginForm');
    loginForm.addEventListener('submit', handleLogin);

    // Register form
    const registerForm = document.getElementById('registerForm');
    registerForm.addEventListener('submit', handleRegister);
}

/**
 * Handle login form submission
 */
async function handleLogin(e) {
    e.preventDefault();

    const email = document.getElementById('loginEmail').value.trim();
    const password = document.getElementById('loginPassword').value;

    if (!email || !password) {
        showAlert('Please fill in all fields', 'error');
        return;
    }

    try {
        showAlert('Logging in...', 'success');

        await AuthAPI.login(email, password);

        showAlert('Login successful! Redirecting...', 'success');

        // Redirect to chat after short delay
        setTimeout(() => {
            window.location.href = 'chat.html';
        }, 500);

    } catch (error) {
        showAlert(error.message || 'Login failed. Please try again.', 'error');
    }
}

/**
 * Handle registration form submission
 */
async function handleRegister(e) {
    e.preventDefault();

    const username = document.getElementById('registerUsername').value.trim();
    const email = document.getElementById('registerEmail').value.trim();
    const password = document.getElementById('registerPassword').value;
    const confirmPassword = document.getElementById('confirmPassword').value;

    // Validation
    if (!username || !email || !password || !confirmPassword) {
        showAlert('Please fill in all fields', 'error');
        return;
    }

    if (username.length < 3) {
        showAlert('Username must be at least 3 characters', 'error');
        return;
    }

    if (password.length < 6) {
        showAlert('Password must be at least 6 characters', 'error');
        return;
    }

    if (password !== confirmPassword) {
        showAlert('Passwords do not match', 'error');
        return;
    }

    try {
        showAlert('Creating account...', 'success');

        await AuthAPI.register(username, email, password);

        showAlert('Registration successful! Please login.', 'success');

        // Clear form
        document.getElementById('registerForm').reset();

        // Switch to login tab after delay
        setTimeout(() => {
            document.querySelector('[data-tab="login"]').click();
        }, 1500);

    } catch (error) {
        showAlert(error.message || 'Registration failed. Please try again.', 'error');
    }
}

/**
 * Show alert message
 */
function showAlert(message, type) {
    const alertBox = document.getElementById('alertBox');
    alertBox.textContent = message;
    alertBox.className = `alert alert-${type} show`;
}

/**
 * Hide alert message
 */
function hideAlert() {
    const alertBox = document.getElementById('alertBox');
    alertBox.classList.remove('show');
}
