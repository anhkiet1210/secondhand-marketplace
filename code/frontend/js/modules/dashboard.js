import { PLACEHOLDER_IMG } from '../config.js';
import { state } from '../state.js';
import { escapeHtml } from '../utils/dom.js';
import { formatPrice, formatConditionBadge } from '../utils/format.js';
import { apiRequest } from '../services/api.js';
import { openEditProductModal, deleteProduct } from './productModal.js';
import { openVietQRModal } from './cart.js';

const ORDER_STATUS_LABELS = {
  pending: { text: 'Chờ thanh toán / xác nhận', cls: 'text-warning' },
  confirmed: { text: 'Đã xác nhận (Đã thanh toán)', cls: 'text-primary' },
  completed: { text: 'Hoàn thành', cls: 'text-success' },
  cancelled: { text: 'Đã hủy', cls: 'text-danger' }
};

function renderOrderStatusText(status) {
  const item = ORDER_STATUS_LABELS[status] || { text: status || 'pending', cls: 'text-muted' };
  return `<span class="fw-semibold ${item.cls}">${escapeHtml(item.text)}</span>`;
}

export async function loadMyProducts() {
  const container = document.getElementById('dashboard-products-list');
  if (!container || !state.user) return;

  try {
    const data = await apiRequest('/seller/products');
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
              <img src="${escapeHtml(p.image_url || p.image || p.thumbnail || PLACEHOLDER_IMG)}" alt="${escapeHtml(p.title)}"
                width="72" height="72" class="rounded object-fit-cover" onerror="this.src='${PLACEHOLDER_IMG}'" />
              <div class="min-w-0">
                <h6 class="fw-semibold text-truncate mb-1">${escapeHtml(p.title)}</h6>
                <div class="fw-bold text-primary mb-1">${formatPrice(p.price)}</div>
                ${formatConditionBadge(p.condition_status || p.condition)}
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

export async function loadBuyOrders() {
  const container = document.getElementById('dashboard-buy-orders');
  if (!container || !state.user) return;

  try {
    const data = await apiRequest('/orders');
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

export async function loadSellOrders() {
  const container = document.getElementById('dashboard-sell-orders');
  if (!container || !state.user) return;

  try {
    const data = await apiRequest('/seller/orders');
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