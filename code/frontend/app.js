/* ==================== CONFIG & STATE ==================== */
// Nếu backend không dùng prefix /api (chỉ dùng /products, /categories...), đổi thành ''
const API_BASE = '/api';

const FALLBACK_CATEGORIES = [
  { id: 'fashion', slug: 'fashion', name: 'Thời trang' },
  { id: 'electronics', slug: 'electronics', name: 'Đồ điện tử' },
  { id: 'home', slug: 'home', name: 'Đồ gia dụng' },
  { id: 'books', slug: 'books', name: 'Sách & Học tập' },
  { id: 'other', slug: 'other', name: 'Khác' }
];

const CONDITION_MAP = {
  new: { label: 'Mới 100%', badgeClass: 'bg-success text-white' },
  like_new: { label: 'Như mới (99%)', badgeClass: 'bg-primary text-white' },
  good: { label: 'Đã qua sử dụng - Tốt', badgeClass: 'bg-info text-dark' },
  fair: { label: 'Đã qua sử dụng - Khá', badgeClass: 'bg-secondary text-white' }
};

const VIETQR_CONFIG = {
  bankId: 'MB',
  bankName: 'MB Bank',
  accountNo: '0123456789',
  accountName: 'REMARKET VIETNAM'
};

const PLACEHOLDER_IMG = 'https://placehold.co/600x450/e2e8f0/64748b?text=ReMarket';

const state = {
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

/* ==================== HELPERS ==================== */
function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

function formatPrice(amount) {
  const num = Number(amount) || 0;
  return `${num.toLocaleString('vi-VN')}₫`;
}

function normalizeConditionKey(raw) {
  if (!raw) return 'good';
  const val = String(raw).trim().toLowerCase();
  if (CONDITION_MAP[val]) return val;
  if (val.includes('100') || val === 'mới') return 'new';
  if (val.includes('như mới') || val.includes('99')) return 'like_new';
  if (val.includes('khá')) return 'fair';
  return 'good';
}

function formatConditionBadge(rawCondition) {
  const key = normalizeConditionKey(rawCondition);
  const info = CONDITION_MAP[key] || CONDITION_MAP.good;
  return `<span class="badge ${info.badgeClass}">${escapeHtml(info.label)}</span>`;
}

function getCategoryByValue(val) {
  if (!val || val === 'all') return null;
  const target = String(val).toLowerCase();
  return (
    state.categories.find(
      (c) =>
        String(c.id).toLowerCase() === target ||
        String(c.slug || '').toLowerCase() === target ||
        String(c.name || '').toLowerCase() === target
    ) || null
  );
}

function getProductCategoryLabel(product) {
  if (product.category_name) return product.category_name;
  const cat = getCategoryByValue(product.category_id ?? product.category);
  return cat ? cat.name : product.category || 'Khác';
}

function productMatchesCategory(product, selectedCategory) {
  if (!selectedCategory || selectedCategory === 'all') return true;
  const selectedObj = getCategoryByValue(selectedCategory);
  const targetValues = new Set([String(selectedCategory).toLowerCase()]);
  if (selectedObj) {
    targetValues.add(String(selectedObj.id).toLowerCase());
    if (selectedObj.slug) targetValues.add(String(selectedObj.slug).toLowerCase());
    if (selectedObj.name) targetValues.add(String(selectedObj.name).toLowerCase());
  }

  const productValues = [product.category_id, product.category, product.category_slug, product.category_name]
    .filter((v) => v !== undefined && v !== null && v !== '')
    .map((v) => String(v).toLowerCase());

  return productValues.some((v) => targetValues.has(v));
}

function getModal(id) {
  const el = document.getElementById(id);
  if (!el || !window.bootstrap?.Modal) return null;
  return bootstrap.Modal.getOrCreateInstance(el);
}

function showModal(id) {
  getModal(id)?.show();
}

function hideModal(id) {
  getModal(id)?.hide();
}

function setSubmitButtonLoading(formOrBtn, isLoading, loadingText = 'Đang xử lý...') {
  const btn =
    formOrBtn?.tagName === 'BUTTON'
      ? formOrBtn
      : formOrBtn?.querySelector('button[type="submit"]');
  if (!btn) return;

  if (isLoading) {
    if (!btn.dataset.originalHtml) {
      btn.dataset.originalHtml = btn.innerHTML;
    }
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>${escapeHtml(loadingText)}`;
  } else {
    btn.disabled = false;
    if (btn.dataset.originalHtml) {
      btn.innerHTML = btn.dataset.originalHtml;
    }
  }
}

function showToast(message, type = 'primary') {
  const container = document.getElementById('toast-container');
  if (!container) return;

  const isLightBg = type === 'warning' || type === 'light' || type === 'info';
  const closeBtnClass = isLightBg ? 'btn-close' : 'btn-close btn-close-white';

  const toastEl = document.createElement('div');
  toastEl.className = `toast align-items-center text-bg-${type} border-0`;
  toastEl.setAttribute('role', 'alert');
  toastEl.innerHTML = `
    <div class="d-flex">
      <div class="toast-body">${escapeHtml(message)}</div>
      <button type="button" class="${closeBtnClass} me-2 m-auto" data-bs-dismiss="toast" aria-label="Đóng"></button>
    </div>
  `;
  container.appendChild(toastEl);

  const toast = new bootstrap.Toast(toastEl, { delay: 3200 });
  toastEl.addEventListener('hidden.bs.toast', () => toastEl.remove());
  toast.show();
}

async function apiRequest(path, options = {}) {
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
    const errMsg = data?.message || data?.error || `Lỗi máy chủ (${res.status})`;
    throw new Error(errMsg);
  }
  return data;
}

/* ==================== NAVIGATION & VIEWS ==================== */
function setActiveNav(navId) {
  ['nav-home', 'nav-all-products', 'nav-dashboard'].forEach((id) => {
    document.getElementById(id)?.classList.toggle('active', id === navId);
  });
}

async function showMarketplaceView({ navId = 'nav-all-products', reload = false } = {}) {
  state.currentView = 'marketplace';
  document.getElementById('marketplace-view')?.classList.remove('d-none');
  document.getElementById('dashboard-view')?.classList.add('d-none');
  setActiveNav(navId);

  if (reload || state.allProducts.length === 0) {
    await loadProducts();
  } else {
    applyFiltersAndRender();
  }
}

async function showDashboardView() {
  if (!state.user) {
    openAuthModal('login');
    return;
  }
  state.currentView = 'dashboard';
  document.getElementById('marketplace-view')?.classList.add('d-none');
  document.getElementById('dashboard-view')?.classList.remove('d-none');
  setActiveNav('nav-dashboard');

  const subtitle = document.getElementById('dashboard-user-subtitle');
  if (subtitle) {
    subtitle.textContent = `Xin chào, ${state.user.name || state.user.email}`;
  }

  await Promise.all([loadMyProducts(), loadBuyOrders(), loadSellOrders()]);
}

/* ==================== AUTHENTICATION ==================== */
function renderAuthNav() {
  const authArea = document.getElementById('nav-auth-area');
  const dashboardNavItem = document.getElementById('nav-dashboard-item');
  if (!authArea) return;

  if (state.user) {
    dashboardNavItem?.classList.remove('d-none');
    authArea.innerHTML = `
      <div class="dropdown">
        <button class="btn rm-btn-outline btn-sm dropdown-toggle d-flex align-items-center gap-1" type="button" data-bs-toggle="dropdown">
          <i class="bi bi-person-circle"></i>
          <span>${escapeHtml(state.user.name || state.user.email)}</span>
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

function showAuthAlert(message, type = 'error') {
  const el = document.getElementById('auth-alert');
  if (!el) return;
  el.textContent = message;
  el.className = `auth-alert alert-${type}`;
}

function clearAuthAlert() {
  const el = document.getElementById('auth-alert');
  if (!el) return;
  el.textContent = '';
  el.className = 'auth-alert d-none';
}

function openAuthModal(tab = 'login') {
  clearAuthAlert();
  const targetTabBtn = document.getElementById(tab === 'register' ? 'register-tab-btn' : 'login-tab-btn');
  if (targetTabBtn && window.bootstrap?.Tab) {
    bootstrap.Tab.getOrCreateInstance(targetTabBtn).show();
  }
  showModal('authModal');
}

async function handleLogin(e) {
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
    const data = await apiRequest('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password })
    });

    state.token = data.token;
    state.user = data.user;
    localStorage.setItem('rm_token', state.token);
    localStorage.setItem('rm_user', JSON.stringify(state.user));

    renderAuthNav();
    initSocket();
    hideModal('authModal');
    e.target.reset();
    showToast('Đăng nhập thành công!', 'success');
  } catch (err) {
    showAuthAlert(err.message);
  } finally {
    setSubmitButtonLoading(e.target, false);
  }
}

async function handleRegister(e) {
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
    await apiRequest('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ name, email, phone, password })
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

function logout() {
  state.token = null;
  state.user = null;
  state.cart = [];
  state.buyOrdersMap.clear();
  localStorage.removeItem('rm_token');
  localStorage.removeItem('rm_user');
  localStorage.removeItem('rm_cart');

  if (state.socket) {
    state.socket.disconnect();
    state.socket = null;
  }

  renderAuthNav();
  updateCartBadge();
  showMarketplaceView({ navId: 'nav-all-products' });
  showToast('Đã đăng xuất và làm trống giỏ hàng.', 'info');
}

/* ==================== CATEGORIES ==================== */
async function loadCategories() {
  try {
    const data = await apiRequest('/categories');
    const list = Array.isArray(data) ? data : data?.categories || [];
    state.categories = list.length ? list : FALLBACK_CATEGORIES;
  } catch {
    state.categories = FALLBACK_CATEGORIES;
  }

  renderCategorySidebar();
  populateCategorySelects();
}

function renderCategorySidebar() {
  const listEl = document.getElementById('filter-category-list');
  if (!listEl) return;

  const items = [
    { id: 'all', name: 'Tất cả sản phẩm' },
    ...state.categories
  ];

  listEl.innerHTML = items
    .map((cat) => {
      const value = cat.id === 'all' ? 'all' : String(cat.id);
      const isActive =
        String(state.filters.category).toLowerCase() === value.toLowerCase() ||
        (cat.slug && String(state.filters.category).toLowerCase() === String(cat.slug).toLowerCase());

      return `
        <li>
          <button type="button" class="rm-category-btn ${isActive ? 'active' : ''}" data-category-id="${escapeHtml(value)}">
            <span>${escapeHtml(cat.name)}</span>
          </button>
        </li>
      `;
    })
    .join('');

  listEl.querySelectorAll('.rm-category-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      setActiveCategory(btn.dataset.categoryId);
    });
  });
}

function populateCategorySelects() {
  const optionsHtml = state.categories
    .map((c) => `<option value="${escapeHtml(c.id)}">${escapeHtml(c.name)}</option>`)
    .join('');

  ['post-category', 'edit-category'].forEach((id) => {
    const select = document.getElementById(id);
    if (select) select.innerHTML = optionsHtml;
  });
}

function setActiveCategory(categoryVal) {
  const matched = getCategoryByValue(categoryVal);
  state.filters.category = matched ? String(matched.id) : 'all';
  state.pagination.page = 1;

  renderCategorySidebar();

  const breadcrumbCurrent = document.getElementById('breadcrumb-current');
  if (breadcrumbCurrent) {
    breadcrumbCurrent.textContent = matched ? matched.name : 'Tất cả sản phẩm';
  }

  applyFiltersAndRender();
}

/* ==================== PRODUCTS, FILTER & PAGINATION ==================== */
async function loadProducts() {
  const grid = document.getElementById('product-grid');
  if (!grid) return;

  grid.innerHTML = `
    <div class="col-12">
      <div class="rm-empty-state">
        <div class="spinner-border text-primary mb-2" role="status"></div>
        <p class="mb-0">Đang tải danh sách sản phẩm...</p>
      </div>
    </div>
  `;

  try {
    const data = await apiRequest('/products');
    state.allProducts = Array.isArray(data) ? data : data?.products || [];
    applyFiltersAndRender();
  } catch (err) {
    grid.innerHTML = `
      <div class="col-12">
        <div class="rm-empty-state">
          <i class="bi bi-exclamation-circle fs-2 d-block mb-2 text-danger"></i>
          <p class="mb-2">Không thể tải sản phẩm: ${escapeHtml(err.message)}</p>
          <button type="button" class="btn rm-btn-outline btn-sm" id="btn-retry-products">Thử lại</button>
        </div>
      </div>
    `;
    document.getElementById('btn-retry-products')?.addEventListener('click', loadProducts);
  }
}

function applyFiltersAndRender() {
  const { category, search, minPrice, maxPrice, sort } = state.filters;
  const keyword = search.trim().toLowerCase();

  let results = state.allProducts.filter((p) => {
    if (!productMatchesCategory(p, category)) return false;

    if (keyword) {
      const haystack = `${p.title || ''} ${p.description || ''} ${getProductCategoryLabel(p)}`.toLowerCase();
      if (!haystack.includes(keyword)) return false;
    }

    const price = Number(p.price) || 0;
    if (minPrice !== null && price < minPrice) return false;
    if (maxPrice !== null && price > maxPrice) return false;

    return true;
  });

  if (sort === 'price_asc') {
    results.sort((a, b) => (Number(a.price) || 0) - (Number(b.price) || 0));
  } else if (sort === 'price_desc') {
    results.sort((a, b) => (Number(b.price) || 0) - (Number(a.price) || 0));
  } else {
    results.sort((a, b) => {
      const dateA = new Date(a.created_at || 0).getTime();
      const dateB = new Date(b.created_at || 0).getTime();
      return dateB - dateA || (Number(b.id) || 0) - (Number(a.id) || 0);
    });
  }

  state.filteredProducts = results;

  const totalPages = Math.max(1, Math.ceil(results.length / state.pagination.pageSize));
  if (state.pagination.page > totalPages) {
    state.pagination.page = totalPages;
  }

  renderProducts();
  renderPagination();
}

function renderProducts() {
  const grid = document.getElementById('product-grid');
  const countEl = document.getElementById('product-count-text');
  if (!grid) return;

  const total = state.filteredProducts.length;
  const { page, pageSize } = state.pagination;
  const startIdx = (page - 1) * pageSize;
  const pageItems = state.filteredProducts.slice(startIdx, startIdx + pageSize);

  if (countEl) {
    if (total === 0) {
      countEl.textContent = 'Không tìm thấy sản phẩm nào';
    } else {
      const from = startIdx + 1;
      const to = Math.min(startIdx + pageItems.length, total);
      countEl.textContent = `Hiển thị ${from}–${to} trên tổng ${total} sản phẩm`;
    }
  }

  if (total === 0) {
    grid.innerHTML = `
      <div class="col-12">
        <div class="rm-empty-state">
          <i class="bi bi-inbox fs-1 d-block mb-2"></i>
          <p class="fw-medium mb-1">Không có sản phẩm phù hợp với bộ lọc hiện tại</p>
          <p class="small mb-3">Thử thay đổi khoảng giá hoặc từ khóa tìm kiếm.</p>
          <button type="button" class="btn rm-btn-outline btn-sm" id="btn-empty-reset">Xóa bộ lọc</button>
        </div>
      </div>
    `;
    document.getElementById('btn-empty-reset')?.addEventListener('click', resetFilters);
    return;
  }

  grid.innerHTML = pageItems
    .map((p) => {
      const imgSrc = p.image_url || p.image || PLACEHOLDER_IMG;
      const catLabel = getProductCategoryLabel(p);
      const sellerName = p.seller_name || p.seller?.name || 'Người bán';
      return `
        <div class="col-sm-6 col-xl-4">
          <article class="rm-product-card" data-product-id="${escapeHtml(p.id)}">
            <div class="rm-product-img-wrap">
              <img src="${escapeHtml(imgSrc)}" alt="${escapeHtml(p.title)}" class="rm-product-img"
                onerror="this.src='${PLACEHOLDER_IMG}'" />
              <div class="rm-product-badge-wrap">
                ${formatConditionBadge(p.condition)}
              </div>
            </div>
            <div class="rm-product-body">
              <div class="rm-product-category">${escapeHtml(catLabel)}</div>
              <h3 class="rm-product-title">${escapeHtml(p.title)}</h3>
              <div class="rm-product-price">${formatPrice(p.price)}</div>
              <div class="rm-product-meta">
                <span><i class="bi bi-person me-1"></i>${escapeHtml(sellerName)}</span>
                <span class="text-primary fw-medium">Xem chi tiết</span>
              </div>
            </div>
          </article>
        </div>
      `;
    })
    .join('');

  grid.querySelectorAll('.rm-product-card').forEach((card) => {
    card.addEventListener('click', () => {
      const product = state.allProducts.find((item) => String(item.id) === String(card.dataset.productId));
      if (product) openProductDetail(product);
    });
  });
}

function renderPagination() {
  const container = document.getElementById('product-pagination');
  if (!container) return;

  const totalPages = Math.ceil(state.filteredProducts.length / state.pagination.pageSize);
  if (totalPages <= 1) {
    container.innerHTML = '';
    return;
  }

  const current = state.pagination.page;
  let html = `
    <button type="button" class="rm-page-btn" data-page="${current - 1}" ${current === 1 ? 'disabled' : ''} aria-label="Trang trước">
      <i class="bi bi-chevron-left"></i>
    </button>
  `;

  for (let i = 1; i <= totalPages; i++) {
    html += `
      <button type="button" class="rm-page-btn ${i === current ? 'active' : ''}" data-page="${i}">
        ${i}
      </button>
    `;
  }

  html += `
    <button type="button" class="rm-page-btn" data-page="${current + 1}" ${current === totalPages ? 'disabled' : ''} aria-label="Trang sau">
      <i class="bi bi-chevron-right"></i>
    </button>
  `;

  container.innerHTML = html;
  container.querySelectorAll('.rm-page-btn[data-page]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const targetPage = Number(btn.dataset.page);
      if (targetPage >= 1 && targetPage <= totalPages && targetPage !== state.pagination.page) {
        state.pagination.page = targetPage;
        renderProducts();
        renderPagination();
        window.scrollTo({ top: 0, behavior: 'smooth' });
      }
    });
  });
}

function applyPriceFilterFromInputs() {
  const minRaw = document.getElementById('filter-min-price')?.value.trim();
  const maxRaw = document.getElementById('filter-max-price')?.value.trim();

  const minVal = minRaw !== '' && minRaw !== undefined ? Number(minRaw) : null;
  const maxVal = maxRaw !== '' && maxRaw !== undefined ? Number(maxRaw) : null;

  if (minVal !== null && maxVal !== null && minVal > maxVal) {
    showToast('Giá tối thiểu không được lớn hơn giá tối đa.', 'warning');
    return;
  }

  state.filters.minPrice = Number.isFinite(minVal) ? minVal : null;
  state.filters.maxPrice = Number.isFinite(maxVal) ? maxVal : null;
  state.pagination.page = 1;
  applyFiltersAndRender();
}

function resetFilters() {
  state.filters = {
    category: 'all',
    search: '',
    minPrice: null,
    maxPrice: null,
    sort: 'newest'
  };
  state.pagination.page = 1;

  const searchInput = document.getElementById('search-input');
  if (searchInput) searchInput.value = '';

  const minInput = document.getElementById('filter-min-price');
  const maxInput = document.getElementById('filter-max-price');
  if (minInput) minInput.value = '';
  if (maxInput) maxInput.value = '';

  const allRadio = document.querySelector('input[name="price-preset"][value="all"]');
  if (allRadio) allRadio.checked = true;

  updateSortDropdownUI('newest', 'Mới nhất');
  const breadcrumbCurrent = document.getElementById('breadcrumb-current');
  if (breadcrumbCurrent) breadcrumbCurrent.textContent = 'Tất cả sản phẩm';

  renderCategorySidebar();
  applyFiltersAndRender();
}

function updateSortDropdownUI(sortValue, labelText) {
  const label = document.getElementById('sort-dropdown-label');
  if (label && labelText) label.textContent = labelText;

  document.querySelectorAll('.rm-sort-option').forEach((opt) => {
    opt.classList.toggle('active', opt.dataset.sort === sortValue);
  });
}

/* ==================== PRODUCT DETAIL, POST & EDIT ==================== */
function openProductDetail(product) {
  const imgEl = document.getElementById('detail-image');
  if (imgEl) {
    imgEl.src = product.image_url || product.image || PLACEHOLDER_IMG;
    imgEl.onerror = () => { imgEl.src = PLACEHOLDER_IMG; };
  }

  document.getElementById('detail-title').textContent = product.title || '';
  document.getElementById('detail-price').textContent = formatPrice(product.price);
  document.getElementById('detail-category').textContent = getProductCategoryLabel(product);
  document.getElementById('detail-condition').innerHTML = formatConditionBadge(product.condition);
  document.getElementById('detail-seller').textContent = `Người bán: ${product.seller_name || product.seller?.name || 'Thành viên ReMarket'}`;
  document.getElementById('detail-description').textContent = product.description || 'Chưa có mô tả chi tiết.';

  const addBtn = document.getElementById('btn-detail-add-cart');
  const chatBtn = document.getElementById('btn-detail-chat');

  const isOwnProduct = state.user && String(product.seller_id) === String(state.user.id);
  if (addBtn) {
    addBtn.disabled = Boolean(isOwnProduct);
    addBtn.textContent = isOwnProduct ? 'Sản phẩm của bạn' : 'Thêm vào giỏ';
    addBtn.onclick = () => addToCart(product);
  }
  if (chatBtn) {
    chatBtn.disabled = Boolean(isOwnProduct);
    chatBtn.onclick = () => {
      hideModal('productDetailModal');
      openChatModal(product.seller_id, product.seller_name || 'Người bán', product.id, product.title);
    };
  }

  showModal('productDetailModal');
}

function openPostProductModal() {
  if (!state.user) {
    showToast('Vui lòng đăng nhập để đăng bán sản phẩm.', 'warning');
    openAuthModal('login');
    return;
  }
  showModal('postProductModal');
}

async function handlePostProduct(e) {
  e.preventDefault();
  if (!state.user) {
    openAuthModal('login');
    return;
  }

  const categoryVal = document.getElementById('post-category')?.value;
  const catObj = getCategoryByValue(categoryVal);

  const payload = {
    title: document.getElementById('post-title')?.value.trim(),
    category_id: Number.isNaN(Number(categoryVal)) ? categoryVal : Number(categoryVal),
    category: catObj?.slug || categoryVal,
    condition: document.getElementById('post-condition')?.value || 'like_new',
    price: Number(document.getElementById('post-price')?.value),
    image_url: document.getElementById('post-image')?.value.trim() || PLACEHOLDER_IMG,
    description: document.getElementById('post-description')?.value.trim()
  };

  if (!payload.title || !payload.price || payload.price <= 0) {
    showToast('Vui lòng nhập tên sản phẩm và giá hợp lệ.', 'warning');
    return;
  }

  setSubmitButtonLoading(e.target, true, 'Đang đăng bán...');
  try {
    await apiRequest('/products', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
    e.target.reset();
    hideModal('postProductModal');
    showToast('Đăng bán sản phẩm thành công!', 'success');
    await loadProducts();
    if (state.currentView === 'dashboard') {
      await loadMyProducts();
    }
  } catch (err) {
    showToast(err.message, 'danger');
  } finally {
    setSubmitButtonLoading(e.target, false);
  }
}

function openEditProductModal(product) {
  document.getElementById('edit-id').value = product.id;
  document.getElementById('edit-title').value = product.title || '';
  document.getElementById('edit-price').value = product.price || '';
  document.getElementById('edit-image').value = product.image_url || product.image || '';
  document.getElementById('edit-description').value = product.description || '';
  document.getElementById('edit-condition').value = normalizeConditionKey(product.condition);

  const catObj = getCategoryByValue(product.category_id ?? product.category);
  const editCatSelect = document.getElementById('edit-category');
  if (editCatSelect && catObj) {
    editCatSelect.value = String(catObj.id);
  }

  showModal('editProductModal');
}

async function handleEditProduct(e) {
  e.preventDefault();
  const id = document.getElementById('edit-id')?.value;
  const categoryVal = document.getElementById('edit-category')?.value;
  const catObj = getCategoryByValue(categoryVal);

  const payload = {
    title: document.getElementById('edit-title')?.value.trim(),
    category_id: Number.isNaN(Number(categoryVal)) ? categoryVal : Number(categoryVal),
    category: catObj?.slug || categoryVal,
    condition: document.getElementById('edit-condition')?.value || 'good',
    price: Number(document.getElementById('edit-price')?.value),
    image_url: document.getElementById('edit-image')?.value.trim() || PLACEHOLDER_IMG,
    description: document.getElementById('edit-description')?.value.trim()
  };

  setSubmitButtonLoading(e.target, true, 'Đang lưu...');
  try {
    await apiRequest(`/products/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload)
    });
    hideModal('editProductModal');
    showToast('Cập nhật sản phẩm thành công!', 'success');
    await Promise.all([loadProducts(), loadMyProducts()]);
  } catch (err) {
    showToast(err.message, 'danger');
  } finally {
    setSubmitButtonLoading(e.target, false);
  }
}

async function deleteProduct(productId) {
  if (!confirm('Bạn có chắc muốn xóa sản phẩm này không?')) return;
  try {
    await apiRequest(`/products/${productId}`, { method: 'DELETE' });
    showToast('Đã xóa sản phẩm.', 'success');
    await Promise.all([loadProducts(), loadMyProducts()]);
  } catch (err) {
    showToast(err.message, 'danger');
  }
}

/* ==================== CART & CHECKOUT ==================== */
function saveCart() {
  localStorage.setItem('rm_cart', JSON.stringify(state.cart));
  updateCartBadge();
}

function updateCartBadge() {
  const badge = document.getElementById('cart-badge');
  if (!badge) return;
  const count = state.cart.length;
  badge.textContent = String(count);
  badge.classList.toggle('d-none', count === 0);
}

function addToCart(product) {
  if (state.cart.some((item) => String(item.id) === String(product.id))) {
    showToast('Sản phẩm đã có trong giỏ hàng.', 'warning');
    return;
  }
  state.cart.push({
    id: product.id,
    title: product.title,
    price: Number(product.price) || 0,
    image_url: product.image_url || product.image || PLACEHOLDER_IMG
  });
  saveCart();
  hideModal('productDetailModal');
  showToast('Đã thêm sản phẩm vào giỏ hàng!', 'success');
}

function removeFromCart(productId) {
  state.cart = state.cart.filter((item) => String(item.id) !== String(productId));
  saveCart();
  renderCartModal();
}

function renderCartModal() {
  const listEl = document.getElementById('cart-items-list');
  const totalEl = document.getElementById('cart-total');
  const checkoutBtn = document.getElementById('btn-checkout-submit');
  if (!listEl || !totalEl) return;

  if (state.cart.length === 0) {
    listEl.innerHTML = `<p class="text-muted text-center py-3 mb-0">Giỏ hàng của bạn đang trống.</p>`;
    totalEl.textContent = '0₫';
    if (checkoutBtn) checkoutBtn.disabled = true;
    return;
  }

  if (checkoutBtn) checkoutBtn.disabled = false;
  const total = state.cart.reduce((sum, item) => sum + (Number(item.price) || 0), 0);
  totalEl.textContent = formatPrice(total);

  listEl.innerHTML = state.cart
    .map(
      (item) => `
      <div class="d-flex align-items-center gap-3 border rounded p-2">
        <img src="${escapeHtml(item.image_url)}" alt="${escapeHtml(item.title)}" width="56" height="56"
          class="rounded object-fit-cover" onerror="this.src='${PLACEHOLDER_IMG}'" />
        <div class="flex-grow-1 min-w-0">
          <div class="fw-medium text-truncate">${escapeHtml(item.title)}</div>
          <div class="small fw-bold text-primary">${formatPrice(item.price)}</div>
        </div>
        <button type="button" class="btn btn-sm btn-outline-danger" data-remove-cart="${escapeHtml(item.id)}" aria-label="Xóa">
          <i class="bi bi-trash"></i>
        </button>
      </div>
    `
    )
    .join('');

  listEl.querySelectorAll('[data-remove-cart]').forEach((btn) => {
    btn.addEventListener('click', () => removeFromCart(btn.dataset.removeCart));
  });
}

async function handleCheckout(e) {
  e.preventDefault();
  if (!state.user) {
    hideModal('cartModal');
    openAuthModal('login');
    return;
  }
  if (state.cart.length === 0) return;

  const shippingAddress = document.getElementById('checkout-address')?.value.trim();
  const note = document.getElementById('checkout-note')?.value.trim();

  if (!shippingAddress) {
    showToast('Vui lòng nhập địa chỉ nhận hàng.', 'warning');
    return;
  }

  const totalAmount = state.cart.reduce((sum, item) => sum + (Number(item.price) || 0), 0);

  setSubmitButtonLoading(e.target, true, 'Đang tạo đơn hàng...');
  try {
    const order = await apiRequest('/orders', {
      method: 'POST',
      body: JSON.stringify({
        items: state.cart.map((item) => ({ product_id: item.id, price: item.price })),
        shipping_address: shippingAddress,
        note,
        total_amount: totalAmount
      })
    });

    state.cart = [];
    saveCart();
    e.target.reset();
    hideModal('cartModal');
    showToast('Đặt hàng thành công!', 'success');

    const createdOrder = order?.order || order || { id: Date.now(), total_amount: totalAmount };
    openVietQRModal(createdOrder);
  } catch (err) {
    showToast(err.message, 'danger');
  } finally {
    setSubmitButtonLoading(e.target, false);
  }
}

function openVietQRModal(order) {
  const orderCode = `RM${order.id}`;
  const amount = Number(order.total_amount ?? order.total ?? 0);
  const content = `THANHTOAN ${orderCode}`;

  const qrUrl = `https://img.vietqr.io/image/${VIETQR_CONFIG.bankId}-${VIETQR_CONFIG.accountNo}-compact2.png?amount=${amount}&addInfo=${encodeURIComponent(content)}&accountName=${encodeURIComponent(VIETQR_CONFIG.accountName)}`;

  document.getElementById('vietqr-order-code').textContent = `#${orderCode}`;
  document.getElementById('vietqr-img').src = qrUrl;
  document.getElementById('vietqr-bank').textContent = VIETQR_CONFIG.bankName;
  document.getElementById('vietqr-account').textContent = VIETQR_CONFIG.accountNo;
  document.getElementById('vietqr-amount').textContent = formatPrice(amount);
  document.getElementById('vietqr-content').textContent = content;

  showModal('vietqrModal');
}

/* ==================== DASHBOARD DATA ==================== */
async function loadMyProducts() {
  const container = document.getElementById('dashboard-products-list');
  if (!container || !state.user) return;

  try {
    const data = await apiRequest('/products/my');
    const products = Array.isArray(data) ? data : data?.products || [];

    if (products.length === 0) {
      container.innerHTML = `<div class="col-12"><div class="rm-empty-state">Bạn chưa đăng bán sản phẩm nào.</div></div>`;
      return;
    }

    container.innerHTML = products
      .map(
        (p) => `
        <div class="col-md-6 col-lg-4">
          <div class="rm-order-card h-100 d-flex flex-column">
            <div class="d-flex gap-3 mb-3">
              <img src="${escapeHtml(p.image_url || p.image || PLACEHOLDER_IMG)}" alt="${escapeHtml(p.title)}"
                width="72" height="72" class="rounded object-fit-cover" onerror="this.src='${PLACEHOLDER_IMG}'" />
              <div class="min-w-0">
                <h6 class="fw-semibold text-truncate mb-1">${escapeHtml(p.title)}</h6>
                <div class="fw-bold text-primary mb-1">${formatPrice(p.price)}</div>
                ${formatConditionBadge(p.condition)}
              </div>
            </div>
            <div class="mt-auto d-flex gap-2">
              <button type="button" class="btn btn-sm rm-btn-outline flex-grow-1" data-edit-product="${escapeHtml(p.id)}">
                <i class="bi bi-pencil me-1"></i>Sửa
              </button>
              <button type="button" class="btn btn-sm btn-outline-danger" data-delete-product="${escapeHtml(p.id)}">
                <i class="bi bi-trash"></i>
              </button>
            </div>
          </div>
        </div>
      `
      )
      .join('');

    container.querySelectorAll('[data-edit-product]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const product = products.find((item) => String(item.id) === String(btn.dataset.editProduct));
        if (product) openEditProductModal(product);
      });
    });

    container.querySelectorAll('[data-delete-product]').forEach((btn) => {
      btn.addEventListener('click', () => deleteProduct(btn.dataset.deleteProduct));
    });
  } catch (err) {
    container.innerHTML = `<div class="col-12"><div class="rm-empty-state text-danger">${escapeHtml(err.message)}</div></div>`;
  }
}

async function loadBuyOrders() {
  const container = document.getElementById('dashboard-buy-orders');
  if (!container || !state.user) return;

  try {
    const data = await apiRequest('/orders/buy');
    const orders = Array.isArray(data) ? data : data?.orders || [];
    state.buyOrdersMap.clear();
    orders.forEach((o) => state.buyOrdersMap.set(String(o.id), o));

    if (orders.length === 0) {
      container.innerHTML = `<div class="rm-empty-state">Bạn chưa có đơn mua nào.</div>`;
      return;
    }

    container.innerHTML = orders
      .map((o) => {
        const isPending = (o.status || 'pending') === 'pending';
        return `
          <div class="rm-order-card d-flex flex-wrap justify-content-between align-items-center gap-3">
            <div>
              <div class="fw-bold">Đơn hàng #RM${escapeHtml(o.id)}</div>
              <div class="small text-muted">Trạng thái: <span class="fw-semibold">${escapeHtml(o.status || 'pending')}</span></div>
              <div class="fw-bold text-primary mt-1">${formatPrice(o.total_amount ?? o.total)}</div>
            </div>
            ${
              isPending
                ? `<button type="button" class="btn rm-btn-primary btn-sm" data-pay-order-id="${escapeHtml(o.id)}">
                    <i class="bi bi-qr-code me-1"></i>Thanh toán VietQR
                   </button>`
                : ''
            }
          </div>
        `;
      })
      .join('');

    container.querySelectorAll('[data-pay-order-id]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const order = state.buyOrdersMap.get(String(btn.dataset.payOrderId));
        if (order) openVietQRModal(order);
      });
    });
  } catch (err) {
    container.innerHTML = `<div class="rm-empty-state text-danger">${escapeHtml(err.message)}</div>`;
  }
}

async function loadSellOrders() {
  const container = document.getElementById('dashboard-sell-orders');
  if (!container || !state.user) return;

  try {
    const data = await apiRequest('/orders/sell');
    const orders = Array.isArray(data) ? data : data?.orders || [];

    if (orders.length === 0) {
      container.innerHTML = `<div class="rm-empty-state">Chưa có đơn bán nào.</div>`;
      return;
    }

    container.innerHTML = orders
      .map(
        (o) => `
        <div class="rm-order-card d-flex flex-wrap justify-content-between align-items-center gap-3">
          <div>
            <div class="fw-bold">Đơn bán #RM${escapeHtml(o.id)}</div>
            <div class="small text-muted">Người mua: ${escapeHtml(o.buyer_name || 'Khách hàng')}</div>
            <div class="small text-muted">Trạng thái: <span class="fw-semibold">${escapeHtml(o.status || 'pending')}</span></div>
          </div>
          <div class="fw-bold text-primary">${formatPrice(o.total_amount ?? o.total)}</div>
        </div>
      `
      )
      .join('');
  } catch (err) {
    container.innerHTML = `<div class="rm-empty-state text-danger">${escapeHtml(err.message)}</div>`;
  }
}

/* ==================== CHAT & SOCKET.IO ==================== */
function initSocket() {
  if (!state.token || typeof window.io !== 'function') return;
  if (state.socket?.connected) return;

  state.socket = window.io({ auth: { token: state.token } });
  state.socket.on('new_message', (msg) => {
    const isCurrentChat =
      state.activeChat.partnerId &&
      (String(msg.sender_id) === String(state.activeChat.partnerId) ||
        String(msg.receiver_id) === String(state.activeChat.partnerId));

    if (isCurrentChat) {
      appendChatMessage(msg);
    }
  });
}

async function openChatModal(partnerId, partnerName, productId = null, productTitle = '') {
  if (!state.user) {
    showToast('Vui lòng đăng nhập để nhắn tin.', 'warning');
    openAuthModal('login');
    return;
  }

  state.activeChat = {
    partnerId,
    partnerName,
    productId,
    productTitle,
    renderedIds: new Set()
  };

  document.getElementById('chat-partner-name').textContent = partnerName || 'Người bán';
  document.getElementById('chat-product-context').textContent = productTitle ? `Về: ${productTitle}` : '';

  const messagesEl = document.getElementById('chat-messages');
  messagesEl.innerHTML = `<p class="small text-muted text-center my-auto">Đang tải hội thoại...</p>`;
  showModal('chatModal');

  try {
    const data = await apiRequest(`/messages/${partnerId}`);
    const messages = Array.isArray(data) ? data : data?.messages || [];
    messagesEl.innerHTML = '';

    if (messages.length === 0) {
      messagesEl.innerHTML = `<p class="small text-muted text-center my-auto">Hãy gửi lời chào đến ${escapeHtml(partnerName)}!</p>`;
    } else {
      messages.forEach((m) => appendChatMessage(m));
    }
  } catch {
    messagesEl.innerHTML = `<p class="small text-muted text-center my-auto">Bắt đầu cuộc trò chuyện mới.</p>`;
  }
}

function appendChatMessage(msg) {
  const messagesEl = document.getElementById('chat-messages');
  if (!messagesEl) return;

  const msgId = msg.id ? String(msg.id) : null;
  if (msgId && state.activeChat.renderedIds.has(msgId)) return;
  if (msgId) state.activeChat.renderedIds.add(msgId);

  // Xóa dòng trạng thái trống nếu có
  if (messagesEl.querySelector('p.text-center')) {
    messagesEl.innerHTML = '';
  }

  const isMine = state.user && String(msg.sender_id) === String(state.user.id);
  const timeStr = msg.created_at
    ? new Date(msg.created_at).toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' })
    : '';

  const bubble = document.createElement('div');
  bubble.className = `chat-bubble ${isMine ? 'mine' : 'theirs'}`;
  bubble.innerHTML = `
    <div>${escapeHtml(msg.content || msg.message || '')}</div>
    ${timeStr ? `<span class="chat-bubble-time">${escapeHtml(timeStr)}</span>` : ''}
  `;
  messagesEl.appendChild(bubble);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

async function handleSendMessage(e) {
  e.preventDefault();
  const input = document.getElementById('chat-input');
  const sendBtn = document.getElementById('btn-chat-send');
  const content = input?.value.trim();

  if (!content || !state.activeChat.partnerId) return;

  setSubmitButtonLoading(sendBtn, true, '');
  try {
    const res = await apiRequest('/messages', {
      method: 'POST',
      body: JSON.stringify({
        receiver_id: state.activeChat.partnerId,
        product_id: state.activeChat.productId,
        content
      })
    });

    const savedMsg = res?.message || res || {
      id: `local-${Date.now()}`,
      sender_id: state.user?.id,
      receiver_id: state.activeChat.partnerId,
      content,
      created_at: new Date().toISOString()
    };

    appendChatMessage(savedMsg);
    input.value = '';
    input.focus();
  } catch (err) {
    showToast(err.message, 'danger');
  } finally {
    setSubmitButtonLoading(sendBtn, false);
  }
}

/* ==================== BOOTSTRAP APP ==================== */
document.addEventListener('DOMContentLoaded', async () => {
  renderAuthNav();
  updateCartBadge();
  initSocket();

  // Navbar & View navigation
  document.getElementById('nav-brand')?.addEventListener('click', (e) => {
    e.preventDefault();
    resetFilters();
    showMarketplaceView({ navId: 'nav-all-products' });
  });

  document.getElementById('nav-home')?.addEventListener('click', (e) => {
    e.preventDefault();
    resetFilters();
    showMarketplaceView({ navId: 'nav-home' });
  });

  document.getElementById('nav-all-products')?.addEventListener('click', (e) => {
    e.preventDefault();
    setActiveCategory('all');
    showMarketplaceView({ navId: 'nav-all-products' });
  });

  document.getElementById('breadcrumb-home')?.addEventListener('click', (e) => {
    e.preventDefault();
    resetFilters();
    showMarketplaceView({ navId: 'nav-all-products' });
  });

  document.getElementById('nav-dashboard')?.addEventListener('click', (e) => {
    e.preventDefault();
    showDashboardView();
  });

  document.getElementById('btn-back-marketplace')?.addEventListener('click', () => {
    showMarketplaceView({ navId: 'nav-all-products' });
  });

  document.getElementById('btn-nav-sell')?.addEventListener('click', openPostProductModal);
  document.getElementById('btn-dashboard-sell')?.addEventListener('click', openPostProductModal);

  document.getElementById('nav-cart-btn')?.addEventListener('click', () => {
    renderCartModal();
    showModal('cartModal');
  });

  // Search form & live debounce
  let searchTimer = null;
  const searchInput = document.getElementById('search-input');
  document.getElementById('product-search-form')?.addEventListener('submit', (e) => {
    e.preventDefault();
    state.filters.search = searchInput?.value || '';
    state.pagination.page = 1;
    applyFiltersAndRender();
  });
  searchInput?.addEventListener('input', () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.filters.search = searchInput.value;
      state.pagination.page = 1;
      applyFiltersAndRender();
    }, 250);
  });

  // Sort dropdown
  document.querySelectorAll('.rm-sort-option').forEach((opt) => {
    opt.addEventListener('click', () => {
      const sortVal = opt.dataset.sort;
      const label = opt.querySelector('span')?.textContent || 'Mới nhất';
      state.filters.sort = sortVal;
      state.pagination.page = 1;
      updateSortDropdownUI(sortVal, label);
      applyFiltersAndRender();
    });
  });

  // Price presets
  document.querySelectorAll('input[name="price-preset"]').forEach((radio) => {
    radio.addEventListener('change', () => {
      const val = radio.value;
      const minInput = document.getElementById('filter-min-price');
      const maxInput = document.getElementById('filter-max-price');

      if (val === 'all') {
        if (minInput) minInput.value = '';
        if (maxInput) maxInput.value = '';
        state.filters.minPrice = null;
        state.filters.maxPrice = null;
      } else {
        const [minStr, maxStr] = val.split('-');
        if (minInput) minInput.value = minStr || '';
        if (maxInput) maxInput.value = maxStr || '';
        state.filters.minPrice = minStr ? Number(minStr) : null;
        state.filters.maxPrice = maxStr ? Number(maxStr) : null;
      }
      state.pagination.page = 1;
      applyFiltersAndRender();
    });
  });

  document.getElementById('btn-apply-filter')?.addEventListener('click', applyPriceFilterFromInputs);
  document.getElementById('btn-reset-filter')?.addEventListener('click', resetFilters);

  // Footer category links (await view & data first to prevent race condition)
  document.querySelectorAll('[data-nav-category]').forEach((link) => {
    link.addEventListener('click', async (e) => {
      e.preventDefault();
      const targetCategory = link.dataset.navCategory;
      await showMarketplaceView({ navId: 'nav-all-products' });
      setActiveCategory(targetCategory);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    });
  });

  // Password visibility toggle
  document.querySelectorAll('[data-toggle-password]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const input = document.getElementById(btn.dataset.togglePassword);
      if (!input) return;
      const isPassword = input.type === 'password';
      input.type = isPassword ? 'text' : 'password';
      btn.innerHTML = `<i class="bi bi-eye${isPassword ? '-slash' : ''}"></i>`;
    });
  });

  // Forms
  document.getElementById('login-form')?.addEventListener('submit', handleLogin);
  document.getElementById('register-form')?.addEventListener('submit', handleRegister);
  document.getElementById('post-product-form')?.addEventListener('submit', handlePostProduct);
  document.getElementById('edit-product-form')?.addEventListener('submit', handleEditProduct);
  document.getElementById('checkout-form')?.addEventListener('submit', handleCheckout);
  document.getElementById('chat-form')?.addEventListener('submit', handleSendMessage);

  // Initial load: categories first, then products
  await loadCategories();
  await loadProducts();
});