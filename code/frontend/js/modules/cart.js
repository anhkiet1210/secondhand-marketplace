import { VIETQR_CONFIG, PLACEHOLDER_IMG } from '../config.js';
import { state } from '../state.js';
import {
  escapeHtml,
  showModal,
  hideModal,
  setSubmitButtonLoading,
  showToast
} from '../utils/dom.js';
import { formatPrice } from '../utils/format.js';
import { apiRequest } from '../services/api.js';
import { openAuthModal } from './auth.js';

function normalizeCartItem(raw = {}) {
  const product = raw.product || {};
  const images = Array.isArray(raw.images)
    ? raw.images
    : Array.isArray(product.images)
      ? product.images
      : [];
  const firstImage =
    images.length > 0
      ? typeof images[0] === 'string'
        ? images[0]
        : images[0]?.image_url || images[0]?.url
      : '';

  const productId = raw.product_id ?? product.id ?? raw.id;
  const cartItemId = raw.cart_item_id ?? raw.id ?? productId;

  return {
    id: cartItemId,
    cart_item_id: cartItemId,
    product_id: productId,
    title: raw.title || raw.product_title || product.title || 'Sản phẩm',
    price: Number(raw.price ?? product.price ?? 0) || 0,
    quantity: Number(raw.quantity ?? 1) || 1,
    image_url:
      raw.thumbnail ||
      raw.image_url ||
      raw.image ||
      product.thumbnail ||
      product.image_url ||
      firstImage ||
      PLACEHOLDER_IMG
  };
}

function getCartTotal() {
  return state.cart.reduce(
    (sum, item) => sum + (Number(item.price) || 0) * (Number(item.quantity) || 1),
    0
  );
}

export function updateCartBadge() {
  const badge = document.getElementById('cart-badge');
  if (!badge) return;
  const count = state.cart.reduce((sum, item) => sum + (Number(item.quantity) || 1), 0);
  badge.textContent = String(count);
  badge.classList.toggle('d-none', count === 0);
}

export function saveCart() {
  updateCartBadge();
}

export async function loadCart() {
  if (!state.token) {
    state.cart = [];
    updateCartBadge();
    renderCartModal();
    return;
  }

  try {
    const data = await apiRequest('/cart');
    const rawItems = Array.isArray(data)
      ? data
      : data?.items || data?.cart_items || data?.cart || data?.data || [];
    state.cart = rawItems.map(normalizeCartItem);
  } catch (err) {
    console.error('Không thể tải giỏ hàng:', err);
    state.cart = [];
  }

  updateCartBadge();
  renderCartModal();
}

export async function addToCart(productOrId, quantity = 1) {
  if (!state.token) {
    hideModal('productDetailModal');
    showToast('Vui lòng đăng nhập để thêm sản phẩm vào giỏ hàng.', 'warning');
    openAuthModal('login');
    return;
  }

  const productId =
    typeof productOrId === 'object' && productOrId !== null
      ? productOrId.id ?? productOrId.product_id
      : productOrId;

  if (!productId) {
    showToast('Không xác định được sản phẩm cần thêm.', 'danger');
    return;
  }

  try {
    await apiRequest('/cart', {
      method: 'POST',
      body: JSON.stringify({ product_id: productId, quantity })
    });
    await loadCart();
    hideModal('productDetailModal');
    showToast('Đã thêm sản phẩm vào giỏ hàng!', 'success');
  } catch (err) {
    showToast(err.message, 'danger');
  }
}

// Backend xóa theo product_id (DELETE /api/cart/<product_id>), không phải cart_item_id.
export async function removeFromCart(productId) {
  if (!state.token || !productId) return;

  try {
    await apiRequest(`/cart/${productId}`, { method: 'DELETE' });
    await loadCart();
    showToast('Đã xóa sản phẩm khỏi giỏ hàng.', 'info');
  } catch (err) {
    showToast(err.message, 'danger');
  }
}

export function renderCartModal() {
  const listEl = document.getElementById('cart-items-list');
  const totalEl = document.getElementById('cart-total');
  const checkoutBtn = document.getElementById('btn-checkout-submit');
  if (!listEl || !totalEl) return;

  // Điền sẵn tên người nhận nếu ô đang trống
  const nameInput = document.getElementById('checkout-shipping-name');
  if (nameInput && !nameInput.value && state.user) {
    nameInput.value = state.user.full_name || state.user.name || '';
  }

  if (state.cart.length === 0) {
    listEl.innerHTML = `<p class="text-muted text-center py-3 mb-0">Giỏ hàng của bạn đang trống.</p>`;
    totalEl.textContent = '0₫';
    if (checkoutBtn) checkoutBtn.disabled = true;
    return;
  }

  if (checkoutBtn) checkoutBtn.disabled = false;
  totalEl.textContent = formatPrice(getCartTotal());

  listEl.innerHTML = state.cart
    .map(
      (item) => `
      <div class="d-flex align-items-center gap-3 border rounded p-2">
        <img src="${escapeHtml(item.image_url)}" alt="${escapeHtml(item.title)}" width="56" height="56"
          class="rounded object-fit-cover" onerror="this.src='${PLACEHOLDER_IMG}'" />
        <div class="flex-grow-1 min-w-0">
          <div class="fw-medium text-truncate">${escapeHtml(item.title)}</div>
          <div class="small fw-bold text-primary">
            ${formatPrice(item.price)}${item.quantity > 1 ? ` × ${item.quantity}` : ''}
          </div>
        </div>
        <button type="button" class="btn btn-sm btn-outline-danger" data-remove-cart="${escapeHtml(item.product_id)}" aria-label="Xóa">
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

let paymentPollTimer = null;
let activePaymentOrderId = null;

function stopPaymentPolling() {
  if (paymentPollTimer) {
    clearInterval(paymentPollTimer);
    paymentPollTimer = null;
  }
}

function setVietQRStatusUI(stateType, text) {
  const box = document.getElementById('vietqr-status-box');
  if (!box) return;

  if (stateType === 'paid') {
    box.className =
      'alert alert-success py-2 px-3 small d-flex align-items-center justify-content-center gap-2 mb-3';
    box.innerHTML = `<i class="bi bi-check-circle-fill"></i><span id="vietqr-status-text">${escapeHtml(text)}</span>`;
  } else {
    box.className =
      'alert alert-warning py-2 px-3 small d-flex align-items-center justify-content-center gap-2 mb-3';
    box.innerHTML = `<div class="spinner-border spinner-border-sm" role="status"></div><span id="vietqr-status-text">${escapeHtml(text)}</span>`;
  }
}

async function onPaymentConfirmed(orderId) {
  stopPaymentPolling();
  setVietQRStatusUI('paid', 'Thanh toán thành công! Đơn hàng đã được xác nhận.');
  showToast(`Đơn hàng #RM${orderId} đã thanh toán thành công!`, 'success');

  if (state.currentView === 'dashboard') {
    const { loadBuyOrders } = await import('./dashboard.js');
    await loadBuyOrders();
  }

  setTimeout(() => hideModal('vietqrModal'), 1400);
}

async function checkPaymentStatusOnce(orderId, silent = true) {
  if (!orderId || !state.token) return false;
  try {
    const res = await apiRequest(`/payment/status/${orderId}`);
    const info = res?.data || res;
    if (info?.status === 'completed' || info?.order_status === 'confirmed') {
      await onPaymentConfirmed(orderId);
      return true;
    }
    if (!silent) {
      showToast('Chưa ghi nhận chuyển khoản. Vui lòng thử lại sau vài giây.', 'info');
    }
  } catch (err) {
    if (!silent) showToast(err.message, 'danger');
  }
  return false;
}

export async function handleCheckout(e) {
  e.preventDefault();
  if (!state.token || !state.user) {
    hideModal('cartModal');
    openAuthModal('login');
    return;
  }
  if (state.cart.length === 0) return;

  const shippingName = document.getElementById('checkout-shipping-name')?.value.trim();
  const shippingPhone = document.getElementById('checkout-shipping-phone')?.value.trim();
  const shippingAddress = document.getElementById('checkout-address')?.value.trim();
  const note = document.getElementById('checkout-note')?.value.trim() || '';

  if (!shippingName || !shippingPhone || !shippingAddress) {
    showToast('Vui lòng nhập đầy đủ tên người nhận, số điện thoại và địa chỉ giao hàng.', 'warning');
    return;
  }

  setSubmitButtonLoading(e.target, true, 'Đang tạo đơn hàng...');
  try {
    const res = await apiRequest('/orders', {
      method: 'POST',
      body: JSON.stringify({
        shipping_name: shippingName,
        shipping_phone: shippingPhone,
        shipping_address: shippingAddress,
        note
      })
    });

    const createdOrders = Array.isArray(res?.orders)
      ? res.orders
      : res?.order
        ? [res.order]
        : res?.order_id || res?.id
          ? [res]
          : [];

    e.target.reset();
    hideModal('cartModal');
    await loadCart();
    showToast(res?.message || 'Đặt hàng thành công!', 'success');

    if (createdOrders.length > 0) {
      await openVietQRModal(createdOrders[0], createdOrders.length);
    }
  } catch (err) {
    showToast(err.message, 'danger');
  } finally {
    setSubmitButtonLoading(e.target, false);
  }
}

export async function openVietQRModal(order = {}, totalSplitOrders = 1) {
  stopPaymentPolling();

  const orderId = order.order_id ?? order.id;
  activePaymentOrderId = orderId;

  let orderLabel = orderId ? `RM${orderId}` : `RM${Date.now()}`;
  let amount = Number(order.total_amount ?? order.total ?? 0);
  let content = `THANHTOAN ${orderLabel}`;
  let bankName = VIETQR_CONFIG.bankName;
  let accountNo = VIETQR_CONFIG.accountNo;
  let qrUrl = `https://img.vietqr.io/image/${VIETQR_CONFIG.bankId}-${accountNo}-compact2.png?amount=${amount}&addInfo=${encodeURIComponent(content)}&accountName=${encodeURIComponent(VIETQR_CONFIG.accountName)}`;
  let showSimulateBtn = false;

  if (orderId && state.token) {
    try {
      const res = await apiRequest('/payment/create-qr', {
        method: 'POST',
        body: JSON.stringify({ order_id: orderId })
      });

      if (res?.already_paid) {
        showToast('Đơn hàng này đã được thanh toán!', 'info');
        return;
      }

      const qrData = res?.data;
      if (qrData) {
        amount = Number(qrData.amount ?? amount);
        content = qrData.payment_content || content;
        bankName = qrData.bank_id || bankName;
        accountNo = qrData.account_no || accountNo;
        qrUrl = qrData.qr_url || qrUrl;
      }
      showSimulateBtn = Boolean(res?.simulation_enabled);
    } catch (err) {
      showToast(err.message, 'warning');
    }
  }

  document.getElementById('vietqr-order-code').textContent = `#${orderLabel}`;
  document.getElementById('vietqr-img').src = qrUrl;
  document.getElementById('vietqr-bank').textContent = bankName;
  document.getElementById('vietqr-account').textContent = accountNo;
  document.getElementById('vietqr-amount').textContent = formatPrice(amount);
  document.getElementById('vietqr-content').textContent = content;

  const simBtn = document.getElementById('btn-simulate-payment');
  if (simBtn) {
    simBtn.classList.toggle('d-none', !showSimulateBtn || !orderId);
  }

  const splitNoteEl = document.getElementById('vietqr-split-note');
  if (splitNoteEl) {
    if (totalSplitOrders > 1) {
      splitNoteEl.textContent = `Giỏ hàng được tách thành ${totalSplitOrders} đơn theo từng người bán. Các đơn còn lại có thể thanh toán tiếp trong Quản lý tài khoản → Đơn mua.`;
      splitNoteEl.classList.remove('d-none');
    } else {
      splitNoteEl.classList.add('d-none');
    }
  }

  setVietQRStatusUI('pending', 'Đang chờ xác nhận chuyển khoản...');
  showModal('vietqrModal');

  if (orderId) {
    paymentPollTimer = setInterval(() => {
      const isOpen = document.getElementById('vietqrModal')?.classList.contains('show');
      if (!isOpen) {
        stopPaymentPolling();
        return;
      }
      checkPaymentStatusOnce(orderId, true);
    }, 3500);
  }
}

document.addEventListener('click', async (e) => {
  if (e.target.closest('#btn-check-payment-now') && activePaymentOrderId) {
    await checkPaymentStatusOnce(activePaymentOrderId, false);
    return;
  }

  if (e.target.closest('#btn-copy-vietqr-content')) {
    const text = document.getElementById('vietqr-content')?.textContent || '';
    if (text && navigator.clipboard) {
      navigator.clipboard.writeText(text);
      showToast('Đã sao chép nội dung chuyển khoản.', 'success');
    }
    return;
  }

  const simBtn = e.target.closest('#btn-simulate-payment');
  if (simBtn && activePaymentOrderId) {
    simBtn.disabled = true;
    try {
      await apiRequest('/payment/simulate-success', {
        method: 'POST',
        body: JSON.stringify({ order_id: activePaymentOrderId })
      });
      await onPaymentConfirmed(activePaymentOrderId);
    } catch (err) {
      showToast(err.message, 'danger');
    } finally {
      simBtn.disabled = false;
    }
  }
});

document.addEventListener('hidden.bs.modal', (e) => {
  if (e.target.id === 'vietqrModal') {
    stopPaymentPolling();
    activePaymentOrderId = null;
  }
});