const IS_LOCAL =
  window.location.hostname === '127.0.0.1' ||
  window.location.hostname === 'localhost' ||
  window.location.hostname === '::1';

const DEFAULT_PROD_API = 'https://secondhand-marketplace-api.onrender.com';

export const API_ORIGIN =
  window.__API_ORIGIN__ ||
  localStorage.getItem('API_ORIGIN_OVERRIDE') ||
  (IS_LOCAL ? 'http://127.0.0.1:5000' : DEFAULT_PROD_API);

export const API_BASE = `${API_ORIGIN}/api`;

export const FALLBACK_CATEGORIES = [
  { id: 1, slug: 'fashion', name: 'Thời trang' },
  { id: 2, slug: 'electronics', name: 'Đồ điện tử' },
  { id: 3, slug: 'home', name: 'Đồ gia dụng' },
  { id: 4, slug: 'books', name: 'Sách & Học tập' },
  { id: 5, slug: 'other', name: 'Khác' }
];

export const CONDITION_MAP = {
  like_new: { label: 'Như mới (99%)', badgeClass: 'bg-primary text-white' },
  good: { label: 'Đã qua sử dụng - Tốt', badgeClass: 'bg-info text-dark' },
  fair: { label: 'Đã qua sử dụng - Khá', badgeClass: 'bg-secondary text-white' },
  poor: { label: 'Cũ / Cần sửa nhẹ', badgeClass: 'bg-warning text-dark' }
};

export const VIETQR_CONFIG = {
  bankId: 'MB',
  bankName: 'MB Bank',
  accountNo: '0123456789',
  accountName: 'REMARKET VIETNAM'
};

export const PLACEHOLDER_IMG = 'https://placehold.co/600x450/e2e8f0/64748b?text=ReMarket';