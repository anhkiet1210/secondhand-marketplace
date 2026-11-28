import { state } from '../state.js';
import { openAuthModal } from './auth.js';
import { loadProducts, applyFiltersAndRender } from './catalog.js';
import { loadMyProducts, loadBuyOrders, loadSellOrders } from './dashboard.js';

export function setActiveNav(navId) {
  ['nav-home', 'nav-all-products', 'nav-dashboard'].forEach((id) => {
    document.getElementById(id)?.classList.toggle('active', id === navId);
  });
}

export async function showMarketplaceView({ navId = 'nav-all-products', reload = false } = {}) {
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

export async function showDashboardView() {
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