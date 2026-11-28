import { PLACEHOLDER_IMG } from '../config.js';
import { state } from '../state.js';
import { showModal, hideModal, setSubmitButtonLoading, showToast } from '../utils/dom.js';
import {
  formatPrice,
  normalizeConditionKey,
  formatConditionBadge,
  getCategoryByValue,
  getProductCategoryLabel
} from '../utils/format.js';
import { apiRequest } from '../services/api.js';
import { openAuthModal } from './auth.js';
import { addToCart } from './cart.js';
import { openChatModal } from './chat.js';
import { loadProducts } from './catalog.js';
import { loadMyProducts } from './dashboard.js';

const VALID_CONDITIONS = new Set(['like_new', 'good', 'fair', 'poor']);

function sanitizeConditionStatus(value, fallback = 'good') {
  const normalized = normalizeConditionKey(value);
  if (normalized === 'new') return 'like_new';
  return VALID_CONDITIONS.has(normalized) ? normalized : fallback;
}

function extractProductImages(product = {}) {
  const fromArray = Array.isArray(product.images)
    ? product.images
        .map((img) => (typeof img === 'string' ? img : img?.image_url || img?.url))
        .filter(Boolean)
    : [];

  if (fromArray.length > 0) return fromArray;

  const single = product.thumbnail || product.image_url || product.image;
  return single ? [single] : [];
}

function parseImageUrls(rawValue = '') {
  const urls = String(rawValue)
    .split(/[\n,]+/)
    .map((url) => url.trim())
    .filter(Boolean);

  return urls.length > 0 ? urls : [PLACEHOLDER_IMG];
}

function getSellerName(product = {}) {
  return (
    product.seller_name ||
    product.seller?.full_name ||
    product.seller?.name ||
    'Thành viên ReMarket'
  );
}

export function openProductDetail(product) {
  const imgEl = document.getElementById('detail-image');
  const images = extractProductImages(product);
  const sellerName = getSellerName(product);

  if (imgEl) {
    imgEl.src = images[0] || PLACEHOLDER_IMG;
    imgEl.onerror = () => {
      imgEl.src = PLACEHOLDER_IMG;
    };
  }

  document.getElementById('detail-title').textContent = product.title || '';
  document.getElementById('detail-price').textContent = formatPrice(product.price);
  document.getElementById('detail-category').textContent = getProductCategoryLabel(product);
  document.getElementById('detail-condition').innerHTML = formatConditionBadge(
    product.condition_status || product.condition
  );
  document.getElementById('detail-seller').textContent = `Người bán: ${sellerName}`;
  document.getElementById('detail-description').textContent =
    product.description || 'Chưa có mô tả chi tiết.';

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
      openChatModal(product.seller_id, sellerName, product.id, product.title);
    };
  }

  showModal('productDetailModal');
}

export function openPostProductModal() {
  if (!state.user) {
    showToast('Vui lòng đăng nhập để đăng bán sản phẩm.', 'warning');
    openAuthModal('login');
    return;
  }
  showModal('postProductModal');
}

export async function handlePostProduct(e) {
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
    condition_status: sanitizeConditionStatus(
      document.getElementById('post-condition')?.value,
      'like_new'
    ),
    price: Number(document.getElementById('post-price')?.value),
    images: parseImageUrls(document.getElementById('post-image')?.value),
    description: document.getElementById('post-description')?.value.trim()
  };

  if (!payload.title || Number.isNaN(payload.price) || payload.price <= 0) {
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

export function openEditProductModal(product) {
  const images = extractProductImages(product);

  document.getElementById('edit-id').value = product.id;
  document.getElementById('edit-title').value = product.title || '';
  document.getElementById('edit-price').value = product.price ?? '';
  document.getElementById('edit-image').value = images.join(', ');
  document.getElementById('edit-description').value = product.description || '';
  document.getElementById('edit-condition').value = sanitizeConditionStatus(
    product.condition_status || product.condition,
    'good'
  );

  const catObj = getCategoryByValue(product.category_id ?? product.category);
  const editCatSelect = document.getElementById('edit-category');
  if (editCatSelect && catObj) {
    editCatSelect.value = String(catObj.id);
  }

  showModal('editProductModal');
}

export async function handleEditProduct(e) {
  e.preventDefault();
  const id = document.getElementById('edit-id')?.value;
  const categoryVal = document.getElementById('edit-category')?.value;
  const catObj = getCategoryByValue(categoryVal);

  const payload = {
    title: document.getElementById('edit-title')?.value.trim(),
    category_id: Number.isNaN(Number(categoryVal)) ? categoryVal : Number(categoryVal),
    category: catObj?.slug || categoryVal,
    condition_status: sanitizeConditionStatus(
      document.getElementById('edit-condition')?.value,
      'good'
    ),
    price: Number(document.getElementById('edit-price')?.value),
    images: parseImageUrls(document.getElementById('edit-image')?.value),
    description: document.getElementById('edit-description')?.value.trim()
  };

  if (!payload.title || Number.isNaN(payload.price) || payload.price <= 0) {
    showToast('Vui lòng nhập tên sản phẩm và giá hợp lệ.', 'warning');
    return;
  }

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

export async function deleteProduct(productId) {
  if (!confirm('Bạn có chắc muốn xóa sản phẩm này không?')) return;
  try {
    await apiRequest(`/products/${productId}`, { method: 'DELETE' });
    showToast('Đã xóa sản phẩm.', 'success');
    await Promise.all([loadProducts(), loadMyProducts()]);
  } catch (err) {
    showToast(err.message, 'danger');
  }
}