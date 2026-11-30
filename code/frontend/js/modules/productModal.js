import { API_BASE, PLACEHOLDER_IMG } from '../config.js';
import { state } from '../state.js';
import {
  escapeHtml,
  showModal,
  hideModal,
  setSubmitButtonLoading,
  showToast
} from '../utils/dom.js';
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

const MAX_IMAGES = 3;
const MAX_IMAGE_URL_LENGTH = 255;
const VALID_CONDITIONS = new Set(['like_new', 'good', 'fair', 'poor']);

// Mỗi phần tử có dạng { url: string, public_id: string | null }
const selectedImagesMap = { post: [], edit: [] };
// Theo dõi trạng thái tải ảnh để chặn submit khi đang upload hoặc vừa gặp lỗi upload
const uploadStateMap = {
  post: { uploading: false, error: '' },
  edit: { uploading: false, error: '' }
};

let activeDetailRequestId = 0;
let activeEditRequestId = 0;

function sanitizeConditionStatus(value, fallback = 'good') {
  const normalized = normalizeConditionKey(value);
  if (normalized === 'new') return 'like_new';
  return VALID_CONDITIONS.has(normalized) ? normalized : fallback;
}

function normalizeImageEntries(rawImages) {
  if (!Array.isArray(rawImages)) return [];
  return rawImages
    .map((img) => {
      if (typeof img === 'string') {
        const url = img.trim();
        return url ? { url, public_id: null } : null;
      }
      if (img && typeof img === 'object') {
        const url = (img.url || img.image_url || '').trim();
        return url ? { url, public_id: img.public_id || null } : null;
      }
      return null;
    })
    .filter(Boolean);
}

function extractProductImages(product = {}) {
  const entries = normalizeImageEntries(product.images);
  if (entries.length > 0) return entries.map((item) => item.url);

  const single = product.thumbnail || product.image_url || product.image;
  return single ? [single] : [];
}

function splitUrlText(rawValue = '') {
  return String(rawValue)
    .split(/[\n,]+/)
    .map((url) => url.trim())
    .filter(Boolean);
}

function getFinalImages(prefix) {
  const list = selectedImagesMap[prefix] || [];
  if (list.length > 0) {
    return list.slice(0, MAX_IMAGES).map((item) => ({
      url: item.url,
      public_id: item.public_id || null
    }));
  }

  const hiddenVal = document.getElementById(`${prefix}-image`)?.value || '';
  const parsed = splitUrlText(hiddenVal).slice(0, MAX_IMAGES);
  return parsed.length > 0
    ? parsed.map((url) => ({ url, public_id: null }))
    : [{ url: PLACEHOLDER_IMG, public_id: null }];
}

function getSellerName(product = {}) {
  return (
    product.seller_name ||
    product.seller?.full_name ||
    product.seller?.name ||
    'Thành viên ReMarket'
  );
}

function getFormByPrefix(prefix) {
  return document.getElementById(
    prefix === 'post' ? 'post-product-form' : 'edit-product-form'
  );
}

function updateFormUploadAvailability(prefix) {
  const form = getFormByPrefix(prefix);
  const submitBtn = form?.querySelector('button[type="submit"]');
  if (!submitBtn) return;

  const { uploading, error } = uploadStateMap[prefix];
  submitBtn.disabled = Boolean(uploading || error);
}

function buildUploadErrorMessage(status, payload = {}) {
  const serverMsg = (payload?.error || payload?.message || '').trim();

  if (status === 413) {
    return (
      serverMsg ||
      'Ảnh tải lên vượt quá dung lượng cho phép. Vui lòng chọn ảnh nhẹ hơn.'
    );
  }
  if (status === 503) {
    return (
      serverMsg ||
      'Dịch vụ lưu trữ ảnh (Cloudinary) chưa được cấu hình trên máy chủ. Vui lòng cấu hình Cloudinary hoặc chuyển sang mục nhập URL ảnh.'
    );
  }
  if (status === 500) {
    return (
      serverMsg ||
      'Máy chủ gặp lỗi khi tải ảnh lên Cloudinary. Vui lòng thử lại sau hoặc chuyển sang nhập URL ảnh.'
    );
  }
  if (status === 401 || status === 403) {
    return (
      serverMsg ||
      'Phiên đăng nhập đã hết hạn hoặc không hợp lệ. Vui lòng đăng nhập lại để tải ảnh.'
    );
  }
  if (status === 400) {
    return serverMsg || 'Tệp hình ảnh không hợp lệ hoặc vượt quá số lượng cho phép.';
  }

  return serverMsg || `Tải ảnh lên thất bại (mã lỗi ${status}).`;
}

async function uploadFilesToServer(files) {
  const token =
    state.token ||
    localStorage.getItem('token') ||
    localStorage.getItem('rm_token') ||
    '';

  if (!token) {
    throw new Error('Vui lòng đăng nhập lại để tải ảnh sản phẩm lên máy chủ.');
  }

  const formData = new FormData();
  files.forEach((file) => formData.append('images', file));

  let res;
  try {
    res = await fetch(`${API_BASE}/upload`, {
      method: 'POST',
      headers: { Authorization: `Bearer ${token}` },
      body: formData
    });
  } catch {
    throw new Error(
      'Không thể kết nối tới API tải ảnh. Vui lòng kiểm tra kết nối mạng hoặc chuyển sang mục nhập URL ảnh.'
    );
  }

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(buildUploadErrorMessage(res.status, data));
  }

  const uploaded = normalizeImageEntries(data?.images).filter(
    (item) =>
      !item.url.toLowerCase().startsWith('data:') &&
      item.url.length <= MAX_IMAGE_URL_LENGTH
  );

  if (uploaded.length === 0) {
    throw new Error('Máy chủ không trả về đường dẫn ảnh hợp lệ sau khi tải lên.');
  }

  return uploaded;
}

function validateImagesBeforeSubmit(prefix) {
  const uploadState = uploadStateMap[prefix];
  if (uploadState.uploading) {
    showToast('Ảnh đang được tải lên máy chủ, vui lòng chờ hoàn tất.', 'warning');
    return null;
  }

  if (uploadState.error) {
    showToast(
      `Không thể gửi tin: ${uploadState.error}`,
      'danger'
    );
    return null;
  }

  const images = getFinalImages(prefix);
  for (const item of images) {
    const url = typeof item === 'string' ? item : item.url;
    if (url.toLowerCase().startsWith('data:')) {
      showToast(
        'Không hỗ trợ lưu ảnh dạng Base64. Vui lòng tải ảnh qua máy chủ hoặc nhập URL ảnh hợp lệ.',
        'danger'
      );
      return null;
    }
    if (url.length > MAX_IMAGE_URL_LENGTH) {
      showToast(
        `Đường dẫn ảnh vượt quá ${MAX_IMAGE_URL_LENGTH} ký tự. Vui lòng sử dụng đường dẫn ngắn hơn.`,
        'danger'
      );
      return null;
    }
  }

  return images;
}

function switchImagePickerMode(prefix, mode) {
  ['file', 'preset', 'url'].forEach((item) => {
    const groupEl = document.getElementById(`${prefix}-image-${item}-group`);
    if (groupEl) {
      groupEl.classList.toggle('d-none', item !== mode);
    }
  });
}

function syncImagePickerUI(prefix) {
  const images = selectedImagesMap[prefix] || [];
  const { uploading, error } = uploadStateMap[prefix];
  const hiddenInput = document.getElementById(`${prefix}-image`);
  const previewEl = document.getElementById(`${prefix}-image-preview`);

  if (hiddenInput) {
    hiddenInput.value = images.map((item) => item.url).join(', ');
  }
  updateFormUploadAvailability(prefix);

  if (!previewEl) return;

  let statusHtml = '';
  if (uploading) {
    statusHtml = `
      <div class="w-100 alert alert-info py-2 px-3 small d-flex align-items-center gap-2 mb-2">
        <div class="spinner-border spinner-border-sm" role="status"></div>
        <span>Đang tải ảnh lên máy chủ...</span>
      </div>
    `;
  } else if (error) {
    statusHtml = `
      <div class="w-100 alert alert-danger py-2 px-3 small mb-2">
        <i class="bi bi-exclamation-triangle-fill me-1"></i>${escapeHtml(error)}
      </div>
    `;
  }

  if (images.length === 0) {
    previewEl.innerHTML = statusHtml;
    return;
  }

  const countNote = `<div class="w-100 small text-muted">Đã chọn <strong>${images.length}/${MAX_IMAGES}</strong> ảnh (ảnh đầu tiên là ảnh bìa):</div>`;
  const thumbsHtml = images
    .map(
      (item, idx) => `
      <div class="position-relative d-inline-block">
        <img src="${escapeHtml(item.url)}" alt="Ảnh ${idx + 1}" width="64" height="64"
          class="rounded border object-fit-cover ${idx === 0 ? 'border-primary border-2' : ''}"
          onerror="this.src='${PLACEHOLDER_IMG}'" />
        <button type="button"
          class="btn btn-danger btn-sm position-absolute top-0 end-0 translate-middle badge rounded-pill"
          data-remove-preview-prefix="${prefix}"
          data-remove-preview-idx="${idx}"
          aria-label="Xóa ảnh">×</button>
      </div>
    `
    )
    .join('');

  previewEl.innerHTML = statusHtml + countNote + thumbsHtml;
}

function resetImagePicker(prefix, defaultMode = 'file', initialImages = []) {
  selectedImagesMap[prefix] = normalizeImageEntries(initialImages)
    .filter((item) => !item.url.toLowerCase().startsWith('data:'))
    .slice(0, MAX_IMAGES);
  uploadStateMap[prefix] = { uploading: false, error: '' };

  const modeSelect = document.getElementById(`${prefix}-image-mode`);
  const fileInput = document.getElementById(`${prefix}-image-file`);
  const presetSelect = document.getElementById(`${prefix}-image-preset`);
  const urlInput = document.getElementById(`${prefix}-image-url-input`);

  if (modeSelect) modeSelect.value = defaultMode;
  if (fileInput) fileInput.value = '';
  if (presetSelect) presetSelect.value = '';
  if (urlInput) {
    urlInput.value = selectedImagesMap[prefix].map((item) => item.url).join(', ');
  }

  switchImagePickerMode(prefix, defaultMode);
  syncImagePickerUI(prefix);
}

// Lắng nghe tương tác bộ chọn ảnh (cộng dồn tối đa 3 ảnh)
document.addEventListener('change', async (e) => {
  const target = e.target;

  if (target.id === 'post-image-mode' || target.id === 'edit-image-mode') {
    const prefix = target.id.startsWith('post-') ? 'post' : 'edit';
    if (target.value !== 'file' && uploadStateMap[prefix].error) {
      uploadStateMap[prefix].error = '';
    }
    switchImagePickerMode(prefix, target.value);
    syncImagePickerUI(prefix);
    return;
  }

  if (target.id === 'post-image-file' || target.id === 'edit-image-file') {
    const prefix = target.id.startsWith('post-') ? 'post' : 'edit';
    const files = Array.from(target.files || []);
    target.value = '';
    if (files.length === 0) return;

    const remainingSlots = MAX_IMAGES - selectedImagesMap[prefix].length;
    if (remainingSlots <= 0) {
      showToast(`Mỗi sản phẩm chỉ được chọn tối đa ${MAX_IMAGES} ảnh.`, 'warning');
      return;
    }

    const acceptedFiles = files.slice(0, remainingSlots);
    if (files.length > remainingSlots) {
      showToast(`Chỉ thêm được ${remainingSlots} ảnh nữa (tối đa ${MAX_IMAGES} ảnh).`, 'warning');
    }

    uploadStateMap[prefix] = { uploading: true, error: '' };
    syncImagePickerUI(prefix);

    try {
      const uploadedEntries = await uploadFilesToServer(acceptedFiles);
      selectedImagesMap[prefix] = [
        ...selectedImagesMap[prefix],
        ...uploadedEntries
      ].slice(0, MAX_IMAGES);
      uploadStateMap[prefix] = { uploading: false, error: '' };
    } catch (err) {
      uploadStateMap[prefix] = {
        uploading: false,
        error: err.message || 'Không thể tải ảnh lên máy chủ.'
      };
      showToast(uploadStateMap[prefix].error, 'danger');
    } finally {
      uploadStateMap[prefix].uploading = false;
      syncImagePickerUI(prefix);
    }
    return;
  }

  if (target.id === 'post-image-preset' || target.id === 'edit-image-preset') {
    const prefix = target.id.startsWith('post-') ? 'post' : 'edit';
    const url = target.value;
    target.value = '';
    if (!url) return;

    uploadStateMap[prefix].error = '';
    if (selectedImagesMap[prefix].some((item) => item.url === url)) {
      syncImagePickerUI(prefix);
      return;
    }
    if (selectedImagesMap[prefix].length >= MAX_IMAGES) {
      showToast(`Mỗi sản phẩm chỉ được chọn tối đa ${MAX_IMAGES} ảnh.`, 'warning');
      syncImagePickerUI(prefix);
      return;
    }

    selectedImagesMap[prefix] = [...selectedImagesMap[prefix], { url, public_id: null }];
    syncImagePickerUI(prefix);
  }
});

document.addEventListener('input', (e) => {
  const target = e.target;
  if (target.id === 'post-image-url-input' || target.id === 'edit-image-url-input') {
    const prefix = target.id.startsWith('post-') ? 'post' : 'edit';
    uploadStateMap[prefix].error = '';

    const existingByUrl = new Map(
      selectedImagesMap[prefix].map((item) => [item.url, item.public_id])
    );
    const typedEntries = splitUrlText(target.value).map((url) => ({
      url,
      public_id: existingByUrl.get(url) || null
    }));

    if (typedEntries.length > MAX_IMAGES) {
      showToast(`Mỗi sản phẩm chỉ lưu tối đa ${MAX_IMAGES} ảnh đầu tiên.`, 'warning');
    }
    selectedImagesMap[prefix] = typedEntries.slice(0, MAX_IMAGES);
    syncImagePickerUI(prefix);
  }
});

document.addEventListener('click', (e) => {
  const removeBtn = e.target.closest('[data-remove-preview-prefix]');
  if (!removeBtn) return;

  const prefix = removeBtn.dataset.removePreviewPrefix;
  const idx = Number(removeBtn.dataset.removePreviewIdx);
  selectedImagesMap[prefix].splice(idx, 1);

  const urlInput = document.getElementById(`${prefix}-image-url-input`);
  if (urlInput) {
    urlInput.value = selectedImagesMap[prefix].map((item) => item.url).join(', ');
  }

  syncImagePickerUI(prefix);
});

function renderDetailGallery(images, title = '') {
  const imgEl = document.getElementById('detail-image');
  const thumbsEl = document.getElementById('detail-thumbs');
  const counterEl = document.getElementById('detail-img-counter');
  if (!imgEl) return;

  const list = images.length > 0 ? images : [PLACEHOLDER_IMG];
  imgEl.src = list[0];
  imgEl.onerror = () => {
    imgEl.src = PLACEHOLDER_IMG;
  };

  if (counterEl) {
    if (list.length > 1) {
      counterEl.textContent = `1 / ${list.length}`;
      counterEl.classList.remove('d-none');
    } else {
      counterEl.classList.add('d-none');
    }
  }

  if (!thumbsEl) return;
  if (list.length <= 1) {
    thumbsEl.innerHTML = '';
    return;
  }

  thumbsEl.innerHTML = list
    .map(
      (url, idx) => `
      <img src="${escapeHtml(url)}" alt="${escapeHtml(title)} (${idx + 1})" width="64" height="64"
        class="rounded border object-fit-cover ${idx === 0 ? 'border-primary border-2' : 'opacity-75'}"
        style="cursor: pointer;"
        data-thumb-idx="${idx}"
        data-thumb-url="${escapeHtml(url)}"
        onerror="this.src='${PLACEHOLDER_IMG}'" />
    `
    )
    .join('');

  thumbsEl.querySelectorAll('[data-thumb-url]').forEach((thumb) => {
    thumb.addEventListener('click', () => {
      imgEl.src = thumb.dataset.thumbUrl;
      if (counterEl) {
        counterEl.textContent = `${Number(thumb.dataset.thumbIdx) + 1} / ${list.length}`;
      }
      thumbsEl.querySelectorAll('img').forEach((t) => {
        t.classList.remove('border-primary', 'border-2');
        t.classList.add('opacity-75');
      });
      thumb.classList.remove('opacity-75');
      thumb.classList.add('border-primary', 'border-2');
    });
  });
}

export async function openProductDetail(product) {
  const requestId = ++activeDetailRequestId;

  const renderDetail = (item, isLoadingDesc = false) => {
    const images = extractProductImages(item);
    const sellerName = getSellerName(item);

    renderDetailGallery(images, item.title || '');
    document.getElementById('detail-title').textContent = item.title || '';
    document.getElementById('detail-price').textContent = formatPrice(item.price);
    document.getElementById('detail-category').textContent = getProductCategoryLabel(item);
    document.getElementById('detail-condition').innerHTML = formatConditionBadge(
      item.condition_status || item.condition
    );
    document.getElementById('detail-seller').textContent = `Người bán: ${sellerName}`;
    document.getElementById('detail-description').textContent = isLoadingDesc
      ? 'Đang tải mô tả chi tiết...'
      : item.description || 'Chưa có mô tả chi tiết.';

    const addBtn = document.getElementById('btn-detail-add-cart');
    const chatBtn = document.getElementById('btn-detail-chat');
    const isOwnProduct = state.user && String(item.seller_id) === String(state.user.id);

    if (addBtn) {
      addBtn.disabled = Boolean(isOwnProduct);
      addBtn.innerHTML = isOwnProduct
        ? 'Sản phẩm của bạn'
        : '<i class="bi bi-cart-plus me-1"></i>Thêm vào giỏ';
      addBtn.onclick = () => addToCart(item);
    }
    if (chatBtn) {
      chatBtn.disabled = Boolean(isOwnProduct);
      chatBtn.onclick = () => {
        hideModal('productDetailModal');
        openChatModal(item.seller_id, sellerName, item.id, item.title);
      };
    }
  };

  renderDetail(product, !product.description);
  showModal('productDetailModal');

  if (!product?.id) return;
  try {
    const data = await apiRequest(`/products/${product.id}`);
    if (requestId !== activeDetailRequestId) return;
    const fullProduct = data?.product || data;
    if (fullProduct) {
      renderDetail({ ...product, ...fullProduct }, false);
    }
  } catch {
    if (requestId === activeDetailRequestId && !product.description) {
      document.getElementById('detail-description').textContent = 'Chưa có mô tả chi tiết.';
    }
  }
}

export function openPostProductModal() {
  if (!state.user) {
    showToast('Vui lòng đăng nhập để đăng bán sản phẩm.', 'warning');
    openAuthModal('login');
    return;
  }
  document.getElementById('post-product-form')?.reset();
  resetImagePicker('post', 'file', []);
  showModal('postProductModal');
}

export async function handlePostProduct(e) {
  e.preventDefault();
  if (!state.user) {
    openAuthModal('login');
    return;
  }

  const validatedImages = validateImagesBeforeSubmit('post');
  if (!validatedImages) return;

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
    images: validatedImages,
    description: document.getElementById('post-description')?.value.trim()
  };

  if (!payload.title || Number.isNaN(payload.price) || payload.price <= 0) {
    showToast('Vui lòng nhập tên sản phẩm và giá hợp lệ.', 'warning');
    return;
  }

  setSubmitButtonLoading(e.target, true, 'Đang đăng bán...');
  try {
    const res = await apiRequest('/products', {
      method: 'POST',
      body: JSON.stringify(payload)
    });
    e.target.reset();
    resetImagePicker('post', 'file', []);
    hideModal('postProductModal');
    showToast(res?.message || 'Đăng bán sản phẩm thành công!', 'success');
    await loadProducts();
    if (state.currentView === 'dashboard') {
      await loadMyProducts();
    }
  } catch (err) {
    showToast(err.message, 'danger');
  } finally {
    setSubmitButtonLoading(e.target, false);
    updateFormUploadAvailability('post');
  }
}

export async function openEditProductModal(product) {
  const requestId = ++activeEditRequestId;

  const populateEditForm = (item) => {
    const initialEntries =
      Array.isArray(item.images) && item.images.length > 0
        ? normalizeImageEntries(item.images)
        : normalizeImageEntries(extractProductImages(item));

    document.getElementById('edit-id').value = item.id;
    document.getElementById('edit-title').value = item.title || '';
    document.getElementById('edit-price').value = item.price ?? '';
    document.getElementById('edit-description').value = item.description || '';
    document.getElementById('edit-condition').value = sanitizeConditionStatus(
      item.condition_status || item.condition,
      'good'
    );

    resetImagePicker('edit', 'url', initialEntries);

    const catObj = getCategoryByValue(item.category_id ?? item.category ?? item.category_name);
    const editCatSelect = document.getElementById('edit-category');
    if (editCatSelect && catObj) {
      editCatSelect.value = String(catObj.id);
    }
  };

  populateEditForm(product);
  showModal('editProductModal');

  if (!product?.id) return;
  try {
    const data = await apiRequest(`/seller/products/${product.id}`);
    if (requestId !== activeEditRequestId) return;
    if (data?.product) {
      populateEditForm({ ...product, ...data.product });
    }
  } catch {
    // Giữ nguyên dữ liệu ban đầu nếu không tải thêm được chi tiết
  }
}

export async function handleEditProduct(e) {
  e.preventDefault();

  const validatedImages = validateImagesBeforeSubmit('edit');
  if (!validatedImages) return;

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
    images: validatedImages,
    description: document.getElementById('edit-description')?.value.trim()
  };

  if (!payload.title || Number.isNaN(payload.price) || payload.price <= 0) {
    showToast('Vui lòng nhập tên sản phẩm và giá hợp lệ.', 'warning');
    return;
  }

  setSubmitButtonLoading(e.target, true, 'Đang lưu...');
  try {
    const res = await apiRequest(`/products/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload)
    });
    hideModal('editProductModal');
    showToast(res?.message || 'Cập nhật sản phẩm thành công!', 'success');
    await Promise.all([loadProducts(), loadMyProducts()]);
  } catch (err) {
    showToast(err.message, 'danger');
  } finally {
    setSubmitButtonLoading(e.target, false);
    updateFormUploadAvailability('edit');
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