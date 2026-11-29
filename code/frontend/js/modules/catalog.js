import { FALLBACK_CATEGORIES, PLACEHOLDER_IMG } from '../config.js';
import { state } from '../state.js';
import { escapeHtml, showToast } from '../utils/dom.js';
import {
  formatPrice,
  formatConditionBadge,
  getCategoryByValue,
  getProductCategoryLabel,
  productMatchesCategory
} from '../utils/format.js';
import { apiRequest } from '../services/api.js';
import { openProductDetail } from './productModal.js';

export async function loadCategories() {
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

export function renderCategorySidebar() {
  const listEl = document.getElementById('filter-category-list');
  if (!listEl) return;

  const items = [{ id: 'all', name: 'Tất cả sản phẩm' }, ...state.categories];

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

export function populateCategorySelects() {
  const optionsHtml = state.categories
    .map((c) => `<option value="${escapeHtml(c.id)}">${escapeHtml(c.name)}</option>`)
    .join('');

  ['post-category', 'edit-category'].forEach((id) => {
    const select = document.getElementById(id);
    if (select) select.innerHTML = optionsHtml;
  });
}

export function setActiveCategory(categoryVal) {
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

// Backend phân trang (mặc định 12, tối đa 50 sản phẩm/trang), trong khi giao diện lọc và
// phân trang phía client. Vì vậy cần gom đủ mọi trang để không làm mất sản phẩm.
const PRODUCTS_PAGE_LIMIT = 50;
const PRODUCTS_MAX_PAGES = 20; // chặn tối đa 1000 sản phẩm để tránh vòng lặp bất thường

async function fetchAllProducts() {
  const first = await apiRequest(`/products?page=1&limit=${PRODUCTS_PAGE_LIMIT}`);
  if (Array.isArray(first)) return first;

  const products = [...(first?.products || [])];
  const totalPages = Math.min(Number(first?.pagination?.total_pages) || 1, PRODUCTS_MAX_PAGES);

  if (totalPages > 1) {
    const rest = await Promise.all(
      Array.from({ length: totalPages - 1 }, (_, i) =>
        apiRequest(`/products?page=${i + 2}&limit=${PRODUCTS_PAGE_LIMIT}`)
      )
    );
    rest.forEach((data) => products.push(...(data?.products || [])));
  }

  // Loại trùng theo id phòng khi dữ liệu thay đổi giữa các lần gọi
  return [...new Map(products.map((p) => [p.id, p])).values()];
}

export async function loadProducts() {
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
    state.allProducts = await fetchAllProducts();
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

export function applyFiltersAndRender() {
  const { category, search, minPrice, maxPrice, sort } = state.filters;
  const keyword = search.trim().toLowerCase();

  const results = state.allProducts.filter((p) => {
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

export function renderProducts() {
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
      const imgSrc = p.image_url || p.image || p.thumbnail || PLACEHOLDER_IMG;
      const catLabel = getProductCategoryLabel(p);
      const sellerName = p.seller_name || p.seller?.name || 'Người bán';
      return `
        <div class="col-sm-6 col-xl-4">
          <article class="rm-product-card" data-product-id="${escapeHtml(p.id)}">
            <div class="rm-product-img-wrap">
              <img src="${escapeHtml(imgSrc)}" alt="${escapeHtml(p.title)}" class="rm-product-img"
                onerror="this.src='${PLACEHOLDER_IMG}'" />
              <div class="rm-product-badge-wrap">
                ${formatConditionBadge(p.condition_status || p.condition)}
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

export function renderPagination() {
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

export function applyPriceFilterFromInputs() {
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

export function resetFilters() {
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

export function updateSortDropdownUI(sortValue, labelText) {
  const label = document.getElementById('sort-dropdown-label');
  if (label && labelText) label.textContent = labelText;

  document.querySelectorAll('.rm-sort-option').forEach((opt) => {
    opt.classList.toggle('active', opt.dataset.sort === sortValue);
  });
}