import { API_BASE } from '../config.js';
import { state } from '../state.js';

const LOGIN_ENDPOINTS = ['/login', '/auth/login'];

function isLoginEndpoint(endpoint = '') {
  const cleanPath = String(endpoint).split('?')[0].replace(/\/+$/, '');
  return LOGIN_ENDPOINTS.includes(cleanPath);
}

function clearExpiredSession(message) {
  const hadSession = Boolean(
    state.token ||
      localStorage.getItem('rm_token') ||
      localStorage.getItem('token')
  );

  state.token = null;
  state.user = null;
  state.cart = [];

  localStorage.removeItem('rm_token');
  localStorage.removeItem('token');
  localStorage.removeItem('rm_user');
  localStorage.removeItem('user');

  if (hadSession) {
    window.dispatchEvent(
      new CustomEvent('auth:expired', {
        detail: {
          message: message || 'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.'
        }
      })
    );
  }
}

export async function apiRequest(endpoint, options = {}) {
  const token =
    state.token ||
    localStorage.getItem('rm_token') ||
    localStorage.getItem('token') ||
    '';

  const headers = {
    ...(options.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
    ...(options.headers || {})
  };

  if (token && !headers.Authorization) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(`${API_BASE}${endpoint}`, {
    ...options,
    headers
  });

  const data = await response.json().catch(() => ({}));

  if (response.status === 401 && !isLoginEndpoint(endpoint)) {
    const expiredMsg =
      data?.message || 'Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.';
    clearExpiredSession(expiredMsg);
    throw new Error(expiredMsg);
  }

  if (!response.ok) {
    throw new Error(data?.message || data?.error || `Lỗi máy chủ (${response.status})`);
  }

  return data;
}