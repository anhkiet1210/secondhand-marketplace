import { API_BASE } from '../config.js';
import { state } from '../state.js';

export async function apiRequest(path, options = {}) {
  const headers = {
    'Content-Type': 'application/json',
    ...(options.headers || {})
  };
  if (state.token) {
    headers.Authorization = `Bearer ${state.token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const contentType = res.headers.get('content-type') || '';
  const data = contentType.includes('application/json') ? await res.json() : null;

  if (!res.ok) {
    const errMsg =
      data?.message ||
      data?.error ||
      data?.msg ||
      data?.detail ||
      `Lỗi máy chủ (${res.status}) tại ${path}`;
    throw new Error(errMsg);
  }
  return data;
}