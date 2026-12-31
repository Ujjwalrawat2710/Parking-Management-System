// Auth form handlers
document.addEventListener('DOMContentLoaded', () => {
  // 1. User Login
  const userLoginForm = document.getElementById('user-login-form');
  if (userLoginForm) {
    userLoginForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const errBox = document.getElementById('auth-error');
      if (errBox) errBox.style.display = 'none';

      const username = document.getElementById('username').value.trim();
      const password = document.getElementById('password').value;

      try {
        const res = await API.post('/api/auth/login', { username, password });
        API.setAuth(res);
        showToast('Login successful! Redirecting...', 'success');
        if (res.role === 'ADMIN') {
          window.location.href = '/admin-dashboard';
        } else if (res.role === 'GUARD') {
          window.location.href = '/guard-dashboard';
        } else {
          window.location.href = '/user-dashboard';
        }
      } catch (err) {
        if (errBox) {
          errBox.innerText = err.message;
          errBox.style.display = 'block';
        } else {
          showToast(err.message, 'error');
        }
      }
    });
  }

  // 2. User Registration
  const userRegForm = document.getElementById('user-register-form');
  if (userRegForm) {
    userRegForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const errBox = document.getElementById('auth-error');
      if (errBox) errBox.style.display = 'none';

      const username = document.getElementById('username').value.trim();
      const full_name = document.getElementById('full_name').value.trim();
      const email = document.getElementById('email').value.trim();
      const phone = document.getElementById('phone').value.trim();
      const password = document.getElementById('password').value;
      const confirm_password = document.getElementById('confirm_password').value;

      if (password !== confirm_password) {
        if (errBox) {
          errBox.innerText = 'Passwords do not match.';
          errBox.style.display = 'block';
        }
        return;
      }

      try {
        const res = await API.post('/api/auth/register', {
          username, full_name, email, phone, password
        });
        API.setAuth(res);
        showToast('Registration successful! Redirecting to dashboard...', 'success');
        window.location.href = '/user-dashboard';
      } catch (err) {
        if (errBox) {
          errBox.innerText = err.message;
          errBox.style.display = 'block';
        } else {
          showToast(err.message, 'error');
        }
      }
    });
  }

  // 3. Admin Login
  const adminLoginForm = document.getElementById('admin-login-form');
  if (adminLoginForm) {
    adminLoginForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const errBox = document.getElementById('auth-error');
      if (errBox) errBox.style.display = 'none';

      const username = document.getElementById('username').value.trim();
      const password = document.getElementById('password').value;

      try {
        const res = await API.post('/api/auth/admin-login', { username, password });
        API.setAuth(res);
        showToast('Admin login verified! Welcome.', 'success');
        window.location.href = '/admin-dashboard';
      } catch (err) {
        if (errBox) {
          errBox.innerText = err.message;
          errBox.style.display = 'block';
        } else {
          showToast(err.message, 'error');
        }
      }
    });
  }

  // 3b. Security Guard / Attendant Login
  const guardLoginForm = document.getElementById('guard-login-form');
  if (guardLoginForm) {
    guardLoginForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const errBox = document.getElementById('auth-error');
      if (errBox) errBox.style.display = 'none';

      const username = document.getElementById('username').value.trim();
      const password = document.getElementById('password').value;

      try {
        const res = await API.post('/api/auth/guard-login', { username, password });
        API.setAuth(res);
        showToast('Guard login verified! Loading gate console...', 'success');
        window.location.href = '/guard-dashboard';
      } catch (err) {
        if (errBox) {
          errBox.innerText = err.message;
          errBox.style.display = 'block';
        } else {
          showToast(err.message, 'error');
        }
      }
    });
  }

  // 4. Admin Initial Setup
  const adminSetupForm = document.getElementById('admin-setup-form');
  if (adminSetupForm) {
    // Check if admin already exists
    API.get('/api/auth/has-admin').then(data => {
      if (data.has_admin) {
        const card = document.querySelector('.auth-card');
        if (card) {
          card.innerHTML = `
            <div class="auth-header">
              <h2>Setup Locked</h2>
              <p>An administrator account is already configured for this system.</p>
            </div>
            <div class="alert alert-info">
              Please proceed to the Admin Login page to sign in.
            </div>
            <a href="/admin-login" class="btn btn-admin btn-block">Go to Admin Login</a>
          `;
        }
      }
    }).catch(() => {});

    adminSetupForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const errBox = document.getElementById('auth-error');
      if (errBox) errBox.style.display = 'none';

      const username = document.getElementById('username').value.trim();
      const full_name = document.getElementById('full_name').value.trim();
      const email = document.getElementById('email').value.trim();
      const phone = document.getElementById('phone').value.trim();
      const password = document.getElementById('password').value;
      const confirm_password = document.getElementById('confirm_password').value;

      if (password !== confirm_password) {
        if (errBox) {
          errBox.innerText = 'Passwords do not match.';
          errBox.style.display = 'block';
        }
        return;
      }

      try {
        const res = await API.post('/api/auth/setup-admin', {
          username, full_name, email, phone, password
        });
        API.setAuth(res);
        showToast('Administrator initialized successfully! Loading console...', 'success');
        window.location.href = '/admin-dashboard';
      } catch (err) {
        if (errBox) {
          errBox.innerText = err.message;
          errBox.style.display = 'block';
        } else {
          showToast(err.message, 'error');
        }
      }
    });
  }
});

