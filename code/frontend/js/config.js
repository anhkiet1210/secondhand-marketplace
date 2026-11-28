// Nếu backend không dùng prefix /api (chỉ dùng /products, /categories...), đổi thành ''
export const API_BASE = '/api';

export const FALLBACK_CATEGORIES = [
  { id: 'fashion', slug: 'fashion', name: 'Thời trang' },
  { id: 'electronics', slug: 'electronics', name: 'Đồ điện tử' },
  { id: 'home', slug: 'home', name: 'Đồ gia dụng' },
  { id: 'books', slug: 'books', name: 'Sách & Học tập' },
  { id: 'other', slug: 'other', name: 'Khác' }
];

export const CONDITION_MAP = {
  new: { label: 'Mới 100%', badgeClass: 'bg-success text-white' },
  like_new: { label: 'Như mới (99%)', badgeClass: 'bg-primary text-white' },
  good: { label: 'Đã qua sử dụng - Tốt', badgeClass: 'bg-info text-dark' },
  fair: { label: 'Đã qua sử dụng - Khá', badgeClass: 'bg-secondary text-white' }
};

export const VIETQR_CONFIG = {
  bankId: 'MB',
  bankName: 'MB Bank',
  accountNo: '0123456789',
  accountName: 'REMARKET VIETNAM'
};

export const PLACEHOLDER_IMG = 'https://placehold.co/600x450/e2e8f0/64748b?text=ReMarket';