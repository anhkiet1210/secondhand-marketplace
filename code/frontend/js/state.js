export const state = {
  token: localStorage.getItem('rm_token') || null,
  user: JSON.parse(localStorage.getItem('rm_user') || 'null'),
  categories: [],
  allProducts: [],
  filteredProducts: [],
  cart: JSON.parse(localStorage.getItem('rm_cart') || '[]'),
  buyOrdersMap: new Map(),
  currentView: 'marketplace',
  filters: {
    category: 'all',
    search: '',
    minPrice: null,
    maxPrice: null,
    sort: 'newest'
  },
  pagination: {
    page: 1,
    pageSize: 9
  },
  activeChat: {
    partnerId: null,
    partnerName: '',
    productId: null,
    productTitle: '',
    renderedIds: new Set()
  },
  socket: null
};