import { state } from '../state.js';
import { escapeHtml, showModal, hideModal, setSubmitButtonLoading, showToast } from '../utils/dom.js';
import { apiRequest } from '../services/api.js';
import { initSocket, disconnectSocket } from '../services/socket.js';
import { updateCartBadge, loadCart, renderCartModal } from './cart.js';
import { showMarketplaceView, showDashboardView } from './navigation.js';
import { refreshInboxBadge, setInboxBadgeCount } from './chat.js';

export function renderAuthNav() {
  const authArea = document.getElementById('nav-auth-area');
  const dashboardNavItem = document.getElementById('nav-dashboard-item');
  if (!authArea) return;

  if (state.user) {
    dashboardNavItem?.classList.remove('d-none');
    authArea.innerHTML = `
      <div class="dropdown">
        <button class="btn rm-btn-outline btn-sm dropdown-toggle d-flex align-items-center gap-1" type="button" data-bs-toggle="dropdown">
          <i class="bi bi-person-circle"></i>
          <span>${escapeHtml(state.user.name || state.user.full_name || state.user.email)}</span>
        </button>
        <ul class="dropdown-menu dropdown-menu-end">
          <li><button class="dropdown-item" type="button" id="btn-menu-dashboard"><i class="bi bi-speedometer2 me-2"></i>Quản lý tài khoản</button></li>
          <li><hr class="dropdown-divider"></li>
          <li><button class="dropdown-item text-danger" type="button" id="btn-logout"><i class="bi bi-box-arrow-right me-2"></i>Đăng xuất</button></li>
        </ul>
      </div>
    `;
    document.getElementById('btn-menu-dashboard')?.addEventListener('click', showDashboardView);
    document.getElementById('btn-logout')?.addEventListener('click', logout);
  } else {
    dashboardNavItem?.classList.add('d-none');
    authArea.innerHTML = `
      <button type="button" class="btn rm-btn-outline btn-sm" id="btn-open-login">Đăng nhập</button>
      <button type="button" class="btn rm-btn-dark btn-sm" id="btn-open-register">Đăng ký</button>
    `;
    document.getElementById('btn-open-login')?.addEventListener('click', () => openAuthModal('login'));
    document.getElementById('btn-open-register')?.addEventListener('click', () => openAuthModal('register'));
  }
}

export function showAuthAlert(message, type = 'error') {
  const el = document.getElementById('auth-alert');
  if (!el) return;
  el.textContent = message;
  el.className = `auth-alert alert-${type}`;
}

export function clearAuthAlert() {
  const el = document.getElementById('auth-alert');
  if (!el) return;
  el.textContent = '';
  el.className = 'auth-alert d-none';
}

export function openAuthModal(tab = 'login') {
  clearAuthAlert();
  const targetTabBtn = document.getElementById(tab === 'register' ? 'register-tab-btn' : 'login-tab-btn');
  if (targetTabBtn && window.bootstrap?.Tab) {
    bootstrap.Tab.getOrCreateInstance(targetTabBtn).show();
  }
  showModal('authModal');
}

export async function handleLogin(e) {
  e.preventDefault();
  clearAuthAlert();

  const email = document.getElementById('login-email')?.value.trim();
  const password = document.getElementById('login-password')?.value;

  if (!email || !password) {
    showAuthAlert('Vui lòng nhập đầy đủ email và mật khẩu.');
    return;
  }

  setSubmitButtonLoading(e.target, true, 'Đang đăng nhập...');
  try {
    const data = await apiRequest('/login', {
      method: 'POST',
      body: JSON.stringify({ email, password })
    });

    state.token = data.token;
    state.user = {
      ...data.user,
      name: data.user.full_name || data.user.name || data.user.email
    };
    localStorage.setItem('rm_token', state.token);
    localStorage.setItem('rm_user', JSON.stringify(state.user));

    renderAuthNav();
    initSocket();
    await Promise.all([loadCart(), refreshInboxBadge()]);
    hideModal('authModal');
    e.target.reset();
    showToast('Đăng nhập thành công!', 'success');
  } catch (err) {
    showAuthAlert(err.message);
  } finally {
    setSubmitButtonLoading(e.target, false);
  }
}

export async function handleRegister(e) {
  e.preventDefault();
  clearAuthAlert();

  const name = document.getElementById('reg-name')?.value.trim();
  const email = document.getElementById('reg-email')?.value.trim();
  const phone = document.getElementById('reg-phone')?.value.trim();
  const password = document.getElementById('reg-password')?.value;

  const vnPhoneRegex = /^(0|\+84)(3|5|7|8|9)\d{8}$/;

  if (!name || !email || !phone || !password) {
    showAuthAlert('Vui lòng điền đầy đủ thông tin.');
    return;
  }
  if (!vnPhoneRegex.test(phone)) {
    showAuthAlert('Số điện thoại Việt Nam không hợp lệ (gồm 10 số, bắt đầu bằng 03/05/07/08/09 hoặc +84).');
    return;
  }
  if (password.length < 6) {
    showAuthAlert('Mật khẩu cần tối thiểu 6 ký tự.');
    return;
  }

  setSubmitButtonLoading(e.target, true, 'Đang tạo tài khoản...');
  try {
    await apiRequest('/register', {
      method: 'POST',
      body: JSON.stringify({ full_name: name, email, phone, password })
    });

    e.target.reset();
    showAuthAlert('Đăng ký thành công! Vui lòng đăng nhập.', 'success');
    const loginTab = document.getElementById('login-tab-btn');
    if (loginTab && window.bootstrap?.Tab) {
      bootstrap.Tab.getOrCreateInstance(loginTab).show();
    }
  } catch (err) {
    showAuthAlert(err.message);
  } finally {
    setSubmitButtonLoading(e.target, false);
  }
}

export function logout() {
  state.token = null;
  state.user = null;
  state.cart = [];
  state.buyOrdersMap.clear();
  localStorage.removeItem('rm_token');
  localStorage.removeItem('rm_user');
  localStorage.removeItem('rm_cart');

  disconnectSocket();
  renderAuthNav();
  updateCartBadge();
  renderCartModal();
  showMarketplaceView({ navId: 'nav-all-products' });
  showToast('Đã đăng xuất và làm trống giỏ hàng.', 'info');
}

window.addEventListener('auth:expired', (event) => {
  state.buyOrdersMap.clear();
  localStorage.removeItem('rm_cart');

  disconnectSocket();
  renderAuthNav();
  updateCartBadge();
  renderCartModal();
  setInboxBadgeCount(0);
  showMarketplaceView({ navId: 'nav-all-products' });

  const msg =
    event?.detail?.message || 'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.';
  showToast(msg, 'warning');
});