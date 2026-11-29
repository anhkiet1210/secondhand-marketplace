import { state } from './state.js';
import { showModal } from './utils/dom.js';
import { initSocket } from './services/socket.js';
import { showMarketplaceView, showDashboardView } from './modules/navigation.js';
import { renderAuthNav, handleLogin, handleRegister } from './modules/auth.js';
import {
  loadCategories,
  setActiveCategory,
  loadProducts,
  applyFiltersAndRender,
  applyPriceFilterFromInputs,
  resetFilters,
  updateSortDropdownUI
} from './modules/catalog.js';
import { openPostProductModal, handlePostProduct, handleEditProduct } from './modules/productModal.js';
import { updateCartBadge, loadCart, renderCartModal, handleCheckout } from './modules/cart.js';
import { handleSendMessage, refreshInboxBadge } from './modules/chat.js';
import { loadAllPartials } from './utils/includeHtml.js';

document.addEventListener('DOMContentLoaded', async () => {
  await loadAllPartials();
  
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

  // Footer category links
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
  await Promise.all([
    loadProducts(),
    state.token ? loadCart() : Promise.resolve(),
    state.token ? refreshInboxBadge() : Promise.resolve()
  ]);
});