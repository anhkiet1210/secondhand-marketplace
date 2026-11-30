import { PLACEHOLDER_IMG } from '../config.js';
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

const UNAVAILABLE_STATUS_LABELS = {
  sold: 'Đã bán',
  reserved: 'Đang có người đặt',
  hidden: 'Người bán đã ẩn',
  pending: 'Chờ duyệt',
  rejected: 'Không khả dụng'
};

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
    quantity: 1,
    product_status: raw.product_status || product.status || 'active',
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

function isCartItemActive(item) {
  return (item?.product_status || 'active') === 'active';
}

function getCartTotal() {
  return state.cart.reduce(
    (sum, item) => (isCartItemActive(item) ? sum + (Number(item.price) || 0) : sum),
    0
  );
}

export function updateCartBadge() {
  const badge = document.getElementById('cart-badge');
  if (!badge) return;
  const count = state.cart.length;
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

export async function addToCart(productOrId) {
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
      body: JSON.stringify({ product_id: productId })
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

  const unavailableItems = state.cart.filter((item) => !isCartItemActive(item));
  const hasUnavailable = unavailableItems.length > 0;
  const hasActive = state.cart.some(isCartItemActive);

  if (checkoutBtn) {
    checkoutBtn.disabled = !hasActive || hasUnavailable;
  }
  totalEl.textContent = formatPrice(getCartTotal());

  const warningBanner = hasUnavailable
    ? `<div class="alert alert-warning py-2 px-3 small mb-2">
         <i class="bi bi-exclamation-triangle-fill me-1"></i>
         Có ${unavailableItems.length} sản phẩm không còn khả dụng. Vui lòng xóa khỏi giỏ trước khi đặt hàng.
       </div>`
    : '';

  listEl.innerHTML =
    warningBanner +
    state.cart
      .map((item) => {
        const active = isCartItemActive(item);
        const statusLabel = UNAVAILABLE_STATUS_LABELS[item.product_status] || 'Không khả dụng';

        return `
          <div class="d-flex align-items-center gap-3 border rounded p-2 ${active ? '' : 'bg-light opacity-75 border-danger-subtle'}">
            <img src="${escapeHtml(item.image_url)}" alt="${escapeHtml(item.title)}" width="56" height="56"
              class="rounded object-fit-cover" onerror="this.src='${PLACEHOLDER_IMG}'" />
            <div class="flex-grow-1 min-w-0">
              <div class="fw-medium text-truncate">${escapeHtml(item.title)}</div>
              <div class="d-flex align-items-center gap-2 flex-wrap">
                <span class="small fw-bold ${active ? 'text-primary' : 'text-muted text-decoration-line-through'}">
                  ${formatPrice(item.price)}
                </span>
                ${
                  active
                    ? ''
                    : `<span class="badge text-bg-danger">${escapeHtml(statusLabel)}</span>`
                }
              </div>
            </div>
            <button type="button" class="btn btn-sm btn-outline-danger" data-remove-cart="${escapeHtml(item.product_id)}" aria-label="Xóa">
              <i class="bi bi-trash"></i>
            </button>
          </div>
        `;
      })
      .join('');

  listEl.querySelectorAll('[data-remove-cart]').forEach((btn) => {
    btn.addEventListener('click', () => removeFromCart(btn.dataset.removeCart));
  });
}

let paymentPollTimer = null;
let activePaymentOrderId = null;
let confirmedOrderId = null;
let isOpeningVietQR = false;
let boundPaymentSocket = null;

function stopPaymentPolling() {
  if (paymentPollTimer) {
    clearInterval(paymentPollTimer);
    paymentPollTimer = null;
  }
}

function handlePaymentSuccessSocketEvent(payload = {}) {
  const eventOrderId = payload?.order_id;
  if (!eventOrderId || !activePaymentOrderId) return;
  if (String(eventOrderId) === String(activePaymentOrderId)) {
    onPaymentConfirmed(activePaymentOrderId);
  }
}

function ensurePaymentSocketListener() {
  const socketInstance = state.socket || window.socket || null;
  if (!socketInstance || boundPaymentSocket === socketInstance) return;

  if (boundPaymentSocket && typeof boundPaymentSocket.off === 'function') {
    boundPaymentSocket.off('payment_success', handlePaymentSuccessSocketEvent);
  }
  if (typeof socketInstance.on === 'function') {
    socketInstance.on('payment_success', handlePaymentSuccessSocketEvent);
    boundPaymentSocket = socketInstance;
  }
}

function setTextById(id, text) {
  const el = document.getElementById(id);
  if (el) el.textContent = text;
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
  if (!orderId || confirmedOrderId === orderId) return;
  confirmedOrderId = orderId;

  stopPaymentPolling();
  const checkBtn = document.getElementById('btn-check-payment-now');
  const simBtn = document.getElementById('btn-simulate-payment');
  if (checkBtn) checkBtn.disabled = true;
  if (simBtn) simBtn.disabled = true;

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
    if (activePaymentOrderId !== orderId) return false;

    const info = res?.data || res;
    if (info?.status === 'completed' || info?.is_paid === true) {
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

  const unavailableItems = state.cart.filter((item) => !isCartItemActive(item));
  if (unavailableItems.length > 0) {
    showToast(
      `Vui lòng xóa sản phẩm không khả dụng (${unavailableItems.map((i) => i.title).join(', ')}) trước khi đặt hàng.`,
      'warning'
    );
    return;
  }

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
      await openVietQRModal(
        {
          ...createdOrders[0],
          shipping_name: shippingName,
          shipping_phone: shippingPhone,
          shipping_address: shippingAddress
        },
        createdOrders.length
      );
    }
  } catch (err) {
    showToast(err.message, 'danger');
  } finally {
    setSubmitButtonLoading(e.target, false);
  }
}

export async function openVietQRModal(order = {}, totalSplitOrders = 1) {
  if (isOpeningVietQR) return;
  isOpeningVietQR = true;

  try {
    stopPaymentPolling();
    activePaymentOrderId = null;
    confirmedOrderId = null;

    const orderId = order.order_id ?? order.id;
    if (!orderId || !state.token) {
      showToast('Không thể khởi tạo thanh toán cho đơn hàng này.', 'danger');
      return;
    }

    let res;
    try {
      res = await apiRequest('/payment/create-qr', {
        method: 'POST',
        body: JSON.stringify({ order_id: orderId })
      });
    } catch (err) {
      showToast(err.message || 'Không thể tạo mã VietQR. Vui lòng thử lại.', 'danger');
      return;
    }

    if (res?.already_paid) {
      showToast(res.message || 'Đơn hàng này đã được thanh toán!', 'info');
      if (state.currentView === 'dashboard') {
        const { loadBuyOrders } = await import('./dashboard.js');
        await loadBuyOrders();
      }
      return;
    }

    const qrData = res?.data;
    if (!qrData?.qr_url) {
      showToast(res?.message || 'Máy chủ không trả về mã VietQR hợp lệ.', 'danger');
      return;
    }

    activePaymentOrderId = orderId;
    ensurePaymentSocketListener();

    const orderLabel = `RM${orderId}`;
    const amount = Number(qrData.amount ?? order.total_amount ?? order.total ?? 0);
    const content = qrData.payment_content || '';
    const bankName = qrData.bank_id || '';
    const accountNo = qrData.account_no || '';
    const qrUrl = qrData.qr_url;
    const showSimulateBtn = res?.simulation_enabled === true;

    setTextById('vietqr-order-code', `#${orderLabel}`);
    const qrImg = document.getElementById('vietqr-img');
    if (qrImg) qrImg.src = qrUrl;
    setTextById('vietqr-bank', bankName);
    setTextById('vietqr-account', accountNo);
    setTextById('vietqr-amount', formatPrice(amount));
    setTextById('vietqr-content', content);

    const checkBtn = document.getElementById('btn-check-payment-now');
    if (checkBtn) checkBtn.disabled = false;

    const simBtn = document.getElementById('btn-simulate-payment');
    if (simBtn) {
      simBtn.hidden = !showSimulateBtn;
      simBtn.classList.toggle('d-none', !showSimulateBtn);
      simBtn.disabled = false;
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

    const shippingEl = document.getElementById('vietqr-shipping-info');
    if (shippingEl) {
      if (order.shipping_name || order.shipping_phone || order.shipping_address) {
        shippingEl.innerHTML = `
          <div class="fw-semibold"><i class="bi bi-geo-alt-fill text-danger me-1"></i>Địa chỉ nhận hàng</div>
          <div>${escapeHtml(order.shipping_name || '')} — ${escapeHtml(order.shipping_phone || '')}</div>
          <div class="text-muted">${escapeHtml(order.shipping_address || '')}</div>
        `;
        shippingEl.classList.remove('d-none');
      } else {
        shippingEl.classList.add('d-none');
      }
    }

    showModal('vietqrModal');

    paymentPollTimer = setInterval(() => {
      const isOpen = document.getElementById('vietqrModal')?.classList.contains('show');
      if (!isOpen || activePaymentOrderId !== orderId) {
        stopPaymentPolling();
        return;
      }
      checkPaymentStatusOnce(orderId, true);
    }, 3500);
  } finally {
    isOpeningVietQR = false;
  }
}

async function copyTextToClipboard(text) {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(text);
    return;
  }

  const textarea = document.createElement('textarea');
  textarea.value = text;
  textarea.style.position = 'fixed';
  textarea.style.opacity = '0';
  document.body.appendChild(textarea);
  textarea.select();
  const ok = document.execCommand('copy');
  document.body.removeChild(textarea);
  if (!ok) {
    throw new Error('Trình duyệt từ chối sao chép vào clipboard.');
  }
}

document.addEventListener('click', async (e) => {
  const checkBtn = e.target.closest('#btn-check-payment-now');
  if (checkBtn && activePaymentOrderId) {
    checkBtn.disabled = true;
    try {
      await checkPaymentStatusOnce(activePaymentOrderId, false);
    } finally {
      if (confirmedOrderId !== activePaymentOrderId) {
        checkBtn.disabled = false;
      }
    }
    return;
  }

  if (e.target.closest('#btn-copy-vietqr-content')) {
    const text = document.getElementById('vietqr-content')?.textContent?.trim() || '';
    if (!text) {
      showToast('Không có nội dung chuyển khoản để sao chép.', 'warning');
      return;
    }
    try {
      await copyTextToClipboard(text);
      showToast('Đã sao chép nội dung chuyển khoản.', 'success');
    } catch (err) {
      console.error('Lỗi sao chép clipboard:', err);
      showToast('Không thể sao chép tự động. Vui lòng bôi đen và sao chép thủ công.', 'danger');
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
      if (confirmedOrderId !== activePaymentOrderId) {
        simBtn.disabled = false;
      }
    }
  }
});

document.addEventListener('hidden.bs.modal', (e) => {
  if (e.target.id === 'vietqrModal') {
    stopPaymentPolling();
    activePaymentOrderId = null;
    confirmedOrderId = null;

    const simBtn = document.getElementById('btn-simulate-payment');
    if (simBtn) {
      simBtn.hidden = true;
      simBtn.classList.add('d-none');
      simBtn.disabled = false;
    }
  }
});