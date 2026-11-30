import { PLACEHOLDER_IMG } from '../config.js';
import { state } from '../state.js';
import { escapeHtml, showToast } from '../utils/dom.js';
import { formatPrice, formatConditionBadge } from '../utils/format.js';
import { apiRequest } from '../services/api.js';
import { openEditProductModal, deleteProduct } from './productModal.js';
import { openVietQRModal } from './cart.js';

const ORDER_STATUS_LABELS = {
  pending: { text: 'Chờ xác nhận', cls: 'text-warning' },
  confirmed: { text: 'Đã xác nhận', cls: 'text-primary' },
  completed: { text: 'Hoàn thành', cls: 'text-success' },
  cancelled: { text: 'Đã hủy', cls: 'text-danger' }
};

const PRODUCT_STATUS_BADGES = {
  active: { text: 'Đang hiển thị', cls: 'text-bg-success' },
  pending: { text: 'Chờ duyệt', cls: 'text-bg-warning' },
  hidden: { text: 'Đang ẩn', cls: 'text-bg-secondary' },
  reserved: { text: 'Đang đặt mua', cls: 'text-bg-info' },
  sold: { text: 'Đã bán', cls: 'text-bg-dark' },
  rejected: { text: 'Bị từ chối', cls: 'text-bg-danger' }
};

function renderOrderStatusText(status) {
  const item = ORDER_STATUS_LABELS[status] || { text: status || 'pending', cls: 'text-muted' };
  return `<span class="fw-semibold ${item.cls}">${escapeHtml(item.text)}</span>`;
}

function isOrderPaid(order) {
  return order?.is_paid === true || order?.payment_status === 'completed';
}

function renderPaymentStatusBadge(order) {
  if (isOrderPaid(order)) {
    return `<span class="badge text-bg-success">Đã thanh toán</span>`;
  }
  if (order?.payment_status === 'refunded') {
    return `<span class="badge text-bg-secondary">Đã hoàn tiền</span>`;
  }
  if (order?.status === 'cancelled') {
    return `<span class="badge text-bg-light text-muted border">Chưa thanh toán</span>`;
  }
  return `<span class="badge text-bg-warning">Chưa thanh toán</span>`;
}

function renderProductStatusBadge(status) {
  const item = PRODUCT_STATUS_BADGES[status] || { text: status || 'active', cls: 'text-bg-secondary' };
  return `<span class="badge ${item.cls}">${escapeHtml(item.text)}</span>`;
}

// 1. Khai báo hàm hiển thị thông tin giao hàng
function renderShippingInfo(order) {
  if (!order?.shipping_name && !order?.shipping_phone && !order?.shipping_address) {
    return '';
  }
  return `
    <div class="small text-muted mt-1">
      <i class="bi bi-geo-alt-fill text-danger me-1"></i>
      <strong>Giao tới:</strong> ${escapeHtml(order.shipping_name || '')}
      ${order.shipping_phone ? `— ${escapeHtml(order.shipping_phone)}` : ''}
      ${order.shipping_address ? `(${escapeHtml(order.shipping_address)})` : ''}
    </div>
  `;
}

function renderOrderItems(order) {
  const items = Array.isArray(order?.items) ? order.items : [];
  if (items.length === 0) return '';

  const rowsHtml = items
    .map((item) => {
      const thumb = item.thumbnail || item.image_url || item.image || PLACEHOLDER_IMG;
      const title = item.title_snapshot || item.title || 'Sản phẩm';
      const qty = Number(item.quantity) > 0 ? Number(item.quantity) : 1;
      const unitPrice = item.price_snapshot ?? item.price ?? 0;

      return `
        <div class="d-flex align-items-center gap-2 py-1 border-top">
          <img src="${escapeHtml(thumb)}" alt="${escapeHtml(title)}"
            width="44" height="44" class="rounded border object-fit-cover flex-shrink-0"
            onerror="this.onerror=null;this.src='${PLACEHOLDER_IMG}'" />
          <div class="min-w-0 flex-grow-1">
            <div class="small fw-semibold text-truncate">${escapeHtml(title)}</div>
            <div class="small text-muted">Số lượng: x ${qty} · Đơn giá: ${formatPrice(unitPrice)}</div>
          </div>
        </div>
      `;
    })
    .join('');

  return `<div class="mt-2 pt-1">${rowsHtml}</div>`;
}

async function toggleProductVisibility(productId, btn) {
  if (btn) btn.disabled = true;
  try {
    const res = await apiRequest(`/seller/products/${productId}/visibility`, {
      method: 'PATCH'
    });
    showToast(res?.message || 'Đã cập nhật hiển thị tin đăng!', 'success');
    await loadMyProducts();
  } catch (err) {
    showToast(err.message, 'danger');
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function handleOrderStatusAction(orderId, newStatus, btn, reloadFn) {
  const confirmMap = {
    confirmed: `Xác nhận đơn hàng #RM${orderId}?`,
    completed: `Đánh dấu hoàn thành đơn hàng #RM${orderId}?`,
    cancelled: `Bạn có chắc muốn hủy đơn hàng #RM${orderId}? Sản phẩm sẽ được mở bán lại.`
  };

  if (confirmMap[newStatus] && !window.confirm(confirmMap[newStatus])) {
    return;
  }

  if (btn) btn.disabled = true;
  try {
    const res = await apiRequest(`/orders/${orderId}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status: newStatus })
    });
    showToast(res?.message || 'Cập nhật trạng thái đơn hàng thành công!', 'success');
    await reloadFn();
  } catch (err) {
    showToast(err.message, 'danger');
  } finally {
    if (btn) btn.disabled = false;
  }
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
      .map((p) => {
        const status = p.status || 'active';
        const isLocked = status === 'sold' || status === 'reserved';
        const canToggleVisibility = status === 'active' || status === 'hidden';
        const visibilityLabel = status === 'active' ? 'Ẩn tin' : 'Hiện tin';
        const visibilityIcon = status === 'active' ? 'bi-eye-slash' : 'bi-eye';

        return `
          <div class="col-md-6 col-lg-4">
            <div class="rm-order-card h-100 d-flex flex-column">
              <div class="d-flex gap-3 mb-3">
                <img src="${escapeHtml(p.image_url || p.image || p.thumbnail || PLACEHOLDER_IMG)}" alt="${escapeHtml(p.title)}"
                  width="72" height="72" class="rounded object-fit-cover" onerror="this.src='${PLACEHOLDER_IMG}'" />
                <div class="min-w-0 flex-grow-1">
                  <div class="d-flex align-items-start justify-content-between gap-2 mb-1">
                    <h6 class="fw-semibold text-truncate mb-0">${escapeHtml(p.title)}</h6>
                  </div>
                  <div class="fw-bold text-primary mb-1">${formatPrice(p.price)}</div>
                  <div class="d-flex flex-wrap gap-1">
                    ${renderProductStatusBadge(status)}
                    ${formatConditionBadge(p.condition_status || p.condition)}
                  </div>
                </div>
              </div>
              <div class="mt-auto d-flex flex-wrap gap-2">
                <button type="button" class="btn btn-sm rm-btn-outline flex-grow-1"
                  data-edit-product="${escapeHtml(p.id)}" ${isLocked ? 'disabled title="Không thể sửa sản phẩm đã bán hoặc đang đặt"' : ''}>
                  <i class="bi bi-pencil me-1"></i>Sửa
                </button>
                ${
                  canToggleVisibility
                    ? `<button type="button" class="btn btn-sm btn-outline-secondary" data-toggle-visibility="${escapeHtml(p.id)}">
                        <i class="bi ${visibilityIcon} me-1"></i>${visibilityLabel}
                       </button>`
                    : ''
                }
                <button type="button" class="btn btn-sm btn-outline-danger"
                  data-delete-product="${escapeHtml(p.id)}" ${isLocked ? 'disabled title="Không thể xóa sản phẩm đã bán hoặc đang đặt"' : ''}>
                  <i class="bi bi-trash"></i>
                </button>
              </div>
            </div>
          </div>
        `;
      })
      .join('');

    container.querySelectorAll('[data-edit-product]').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (btn.disabled) return;
        const product = products.find((item) => String(item.id) === String(btn.dataset.editProduct));
        if (product) openEditProductModal(product);
      });
    });

    container.querySelectorAll('[data-toggle-visibility]').forEach((btn) => {
      btn.addEventListener('click', () => toggleProductVisibility(btn.dataset.toggleVisibility, btn));
    });

    container.querySelectorAll('[data-delete-product]').forEach((btn) => {
      btn.addEventListener('click', () => {
        if (btn.disabled) return;
        deleteProduct(btn.dataset.deleteProduct);
      });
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
        const status = o.status || 'pending';
        const paid = isOrderPaid(o);
        const canPay = !paid && status !== 'cancelled' && status !== 'completed';
        const canCancel = status === 'pending' && !paid;

        return `
          <div class="rm-order-card d-flex flex-wrap justify-content-between align-items-start gap-3">
            <div class="flex-grow-1 min-w-0">
              <div class="d-flex align-items-center gap-2 flex-wrap">
                <span class="fw-bold">Đơn hàng #RM${escapeHtml(o.id)}</span>
                ${renderPaymentStatusBadge(o)}
              </div>
              <div class="small text-muted mt-1">Trạng thái đơn: ${renderOrderStatusText(status)}</div>
              ${renderShippingInfo(o)}
              ${o.note ? `<div class="small text-muted">Ghi chú: ${escapeHtml(o.note)}</div>` : ''}
              ${renderOrderItems(o)}
              <div class="fw-bold text-primary mt-2">Tổng cộng: ${formatPrice(o.total_amount ?? o.total)}</div>
            </div>
            <div class="d-flex flex-wrap gap-2">
              ${
                canPay
                  ? `<button type="button" class="btn rm-btn-primary btn-sm" data-pay-order-id="${escapeHtml(o.id)}">
                      <i class="bi bi-qr-code me-1"></i>Thanh toán VietQR
                     </button>`
                  : ''
              }
              ${
                canCancel
                  ? `<button type="button" class="btn btn-outline-danger btn-sm" data-buyer-cancel-id="${escapeHtml(o.id)}">
                      <i class="bi bi-x-circle me-1"></i>Hủy đơn
                     </button>`
                  : ''
              }
            </div>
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

    container.querySelectorAll('[data-buyer-cancel-id]').forEach((btn) => {
      btn.addEventListener('click', () =>
        handleOrderStatusAction(btn.dataset.buyerCancelId, 'cancelled', btn, loadBuyOrders)
      );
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
      .map((o) => {
        const status = o.status || 'pending';
        const paid = isOrderPaid(o);
        const canConfirm = status === 'pending';
        const showComplete = status === 'pending' || status === 'confirmed';
        const canCancel = (status === 'pending' || status === 'confirmed') && !paid;

        return `
          <div class="rm-order-card d-flex flex-wrap justify-content-between align-items-start gap-3">
            <div class="flex-grow-1 min-w-0">
              <div class="d-flex align-items-center gap-2 flex-wrap">
                <span class="fw-bold">Đơn bán #RM${escapeHtml(o.id)}</span>
                ${renderPaymentStatusBadge(o)}
              </div>
              <div class="small text-muted mt-1">Người mua: ${escapeHtml(o.buyer_name || 'Khách hàng')}</div>
              <div class="small text-muted">Trạng thái đơn: ${renderOrderStatusText(status)}</div>
              ${renderShippingInfo(o)}
              ${o.note ? `<div class="small text-muted">Ghi chú: ${escapeHtml(o.note)}</div>` : ''}
              ${renderOrderItems(o)}
              <div class="fw-bold text-primary mt-2">Tổng cộng: ${formatPrice(o.total_amount ?? o.total)}</div>
            </div>
            <div class="d-flex flex-wrap gap-2">
              ${
                canConfirm
                  ? `<button type="button" class="btn btn-outline-primary btn-sm"
                      data-seller-order-id="${escapeHtml(o.id)}" data-order-action="confirmed">
                      <i class="bi bi-check2 me-1"></i>Xác nhận
                     </button>`
                  : ''
              }
              ${
                showComplete
                  ? `<button type="button" class="btn btn-success btn-sm"
                      data-seller-order-id="${escapeHtml(o.id)}" data-order-action="completed"
                      ${!paid ? 'disabled title="Chỉ có thể hoàn thành sau khi đơn đã được thanh toán VietQR"' : ''}>
                      <i class="bi bi-check-circle me-1"></i>Hoàn thành
                     </button>`
                  : ''
              }
              ${
                canCancel
                  ? `<button type="button" class="btn btn-outline-danger btn-sm"
                      data-seller-order-id="${escapeHtml(o.id)}" data-order-action="cancelled">
                      <i class="bi bi-x-circle me-1"></i>Hủy đơn
                     </button>`
                  : ''
              }
            </div>
          </div>
        `;
      })
      .join('');

    container.querySelectorAll('[data-seller-order-id]').forEach((btn) => {
      btn.addEventListener('click', () =>
        handleOrderStatusAction(
          btn.dataset.sellerOrderId,
          btn.dataset.orderAction,
          btn,
          loadSellOrders
        )
      );
    });
  } catch (err) {
    container.innerHTML = `<div class="rm-empty-state text-danger">${escapeHtml(err.message)}</div>`;
  }
}