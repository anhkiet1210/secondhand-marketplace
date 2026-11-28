import { VIETQR_CONFIG, PLACEHOLDER_IMG } from '../config.js';
import { state } from '../state.js';
import { escapeHtml, showModal, hideModal, setSubmitButtonLoading, showToast } from '../utils/dom.js';
import { formatPrice } from '../utils/format.js';
import { apiRequest } from '../services/api.js';
import { openAuthModal } from './auth.js';

export function saveCart() {
  localStorage.setItem('rm_cart', JSON.stringify(state.cart));
  updateCartBadge();
}

export function updateCartBadge() {
  const badge = document.getElementById('cart-badge');
  if (!badge) return;
  const count = state.cart.length;
  badge.textContent = String(count);
  badge.classList.toggle('d-none', count === 0);
}

export function addToCart(product) {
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

export function removeFromCart(productId) {
  state.cart = state.cart.filter((item) => String(item.id) !== String(productId));
  saveCart();
  renderCartModal();
}

export function renderCartModal() {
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

export async function handleCheckout(e) {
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

export function openVietQRModal(order) {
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