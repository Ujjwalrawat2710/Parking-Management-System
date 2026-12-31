// API Client and Utility Helper
const API = {
  getToken() {
    return localStorage.getItem('parking_token');
  },

  getUser() {
    const raw = localStorage.getItem('parking_user');
    return raw ? JSON.parse(raw) : null;
  },

  setAuth(data) {
    if (data.token) {
      localStorage.setItem('parking_token', data.token);
    }
    localStorage.setItem('parking_user', JSON.stringify({
      id: data.user_id,
      username: data.username,
      full_name: data.full_name,
      role: data.role
    }));
  },

  clearAuth() {
    localStorage.removeItem('parking_token');
    localStorage.removeItem('parking_user');
  },

  async request(endpoint, options = {}) {
    const headers = options.headers || {};
    const token = this.getToken();

    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }

    if (options.body && !(options.body instanceof FormData)) {
      headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(options.body);
    }

    options.headers = headers;

    try {
      const response = await fetch(endpoint, options);
      const data = await response.json().catch(() => null);

      if (!response.ok) {
        let msg = 'An unexpected error occurred.';
        if (data && data.detail) {
          if (typeof data.detail === 'string') {
            msg = data.detail;
          } else if (Array.isArray(data.detail)) {
            msg = data.detail.map(d => {
              const field = d.loc && d.loc.length > 1 ? d.loc[d.loc.length - 1] + ': ' : '';
              return field + (d.msg || JSON.stringify(d));
            }).join(', ');
          } else {
            msg = JSON.stringify(data.detail);
          }
        } else if (data && data.message) {
          msg = data.message;
        } else if (response.statusText) {
          msg = `${response.status}: ${response.statusText}`;
        }
        if (response.status === 401 && !endpoint.includes('/api/auth/login')) {
          this.clearAuth();
          // Redirect to appropriate login
          if (window.location.pathname.includes('admin')) {
            window.location.href = '/admin-login';
          } else if (window.location.pathname.includes('guard')) {
            window.location.href = '/guard-login';
          } else {
            window.location.href = '/login';
          }
        }
        throw new Error(msg);
      }

      return data;
    } catch (err) {
      throw err;
    }
  },

  get(endpoint) {
    return this.request(endpoint, { method: 'GET' });
  },

  post(endpoint, body) {
    return this.request(endpoint, { method: 'POST', body });
  },

  put(endpoint, body) {
    return this.request(endpoint, { method: 'PUT', body });
  },

  delete(endpoint) {
    return this.request(endpoint, { method: 'DELETE' });
  },

  async logout() {
    try {
      await this.post('/api/auth/logout', {});
    } catch (e) {
      // Ignore network errors on logout
    }
    this.clearAuth();
    window.location.href = '/';
  }
};

// Toast notification helper
function showToast(message, type = 'info') {
  let container = document.getElementById('toast-container');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toast-container';
    document.body.appendChild(container);
  }

  const toast = document.createElement('div');
  toast.className = `toast toast-${type}`;
  toast.innerText = message;
  container.appendChild(toast);

  setTimeout(() => {
    toast.remove();
  }, 4000);
}

// Indian Standard Date & Time Formatting Helpers
function formatDateTime(dt) {
  if (!dt) return '-';
  const d = new Date(dt);
  if (isNaN(d.getTime())) return '-';
  return d.toLocaleString('en-IN', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: true
  });
}

function formatDate(dt) {
  if (!dt) return '-';
  const d = new Date(dt);
  if (isNaN(d.getTime())) return '-';
  return d.toLocaleDateString('en-IN', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric'
  });
}

