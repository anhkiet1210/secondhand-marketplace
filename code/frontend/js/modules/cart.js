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

  const fallbackTotal = getCartTotal();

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

    const orderIds = createdOrders
      .map((o) => o.order_id ?? o.id)
      .filter((id) => id !== undefined && id !== null);

    const totalAmount =
      Number(res?.total_amount ?? res?.total) ||
      createdOrders.reduce((sum, o) => sum + (Number(o.total_amount ?? o.total ?? o.amount) || 0), 0) ||
      fallbackTotal;

    e.target.reset();
    hideModal('cartModal');
    await loadCart();
    showToast('Đặt hàng thành công!', 'success');

    openVietQRModal({
      orderCode: orderIds.length > 0 ? `RM${orderIds.join('-')}` : `RM${Date.now()}`,
      total_amount: totalAmount
    });
  } catch (err) {
    showToast(err.message, 'danger');
  } finally {
    setSubmitButtonLoading(e.target, false);
  }
}

export function openVietQRModal(order = {}) {
  const rawId = order.order_id ?? order.id;
  const orderCode = order.orderCode || (rawId ? `RM${rawId}` : `RM${Date.now()}`);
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