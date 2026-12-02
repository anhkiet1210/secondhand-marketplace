const IS_LOCAL =
  window.location.hostname === '127.0.0.1' ||
  window.location.hostname === 'localhost' ||
  window.location.hostname === '::1';

const DEFAULT_PROD_API = 'https://secondhand-marketplace-moz6.onrender.com';

export const API_ORIGIN =
  window.__API_ORIGIN__ ||
  localStorage.getItem('API_ORIGIN_OVERRIDE') ||
  (IS_LOCAL ? 'http://127.0.0.1:5000' : DEFAULT_PROD_API);

export const API_BASE = `${API_ORIGIN}/api`;

export const FALLBACK_CATEGORIES = [
  { id: 1, slug: 'giao-trinh-sach', name: 'Giáo trình & Sách' },
  { id: 2, slug: 'do-dien-tu', name: 'Đồ điện tử' },
  { id: 3, slug: 'do-dung-phong-tro', name: 'Đồ dùng phòng trọ' },
  { id: 4, slug: 'thoi-trang-phu-kien', name: 'Thời trang & Phụ kiện' },
  { id: 5, slug: 'xe-co-di-chuyen', name: 'Xe cộ & Di chuyển' },
  { id: 6, slug: 'the-thao-giai-tri', name: 'Thể thao & Giải trí' },
  { id: 7, slug: 'khac', name: 'Khác' }
];

export const CONDITION_MAP = {
  like_new: { label: 'Như mới (99%)', badgeClass: 'bg-primary text-white' },
  good: { label: 'Đã qua sử dụng - Tốt', badgeClass: 'bg-info text-dark' },
  fair: { label: 'Đã qua sử dụng - Khá', badgeClass: 'bg-secondary text-white' },
  poor: { label: 'Cũ / Cần sửa nhẹ', badgeClass: 'bg-warning text-dark' }
};

export const PLACEHOLDER_IMG = 'https://placehold.co/600x450/e2e8f0/64748b?text=ReMarket';