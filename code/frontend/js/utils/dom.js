export function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
}

export function getModal(id) {
  const el = document.getElementById(id);
  if (!el || !window.bootstrap?.Modal) return null;
  return bootstrap.Modal.getOrCreateInstance(el);
}

export function showModal(id) {
  getModal(id)?.show();
}

export function hideModal(id) {
  getModal(id)?.hide();
}

export function setSubmitButtonLoading(formOrBtn, isLoading, loadingText = 'Đang xử lý...') {
  const btn =
    formOrBtn?.tagName === 'BUTTON'
      ? formOrBtn
      : formOrBtn?.querySelector('button[type="submit"]');
  if (!btn) return;

  if (isLoading) {
    if (!btn.dataset.originalHtml) {
      btn.dataset.originalHtml = btn.innerHTML;
    }
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>${escapeHtml(loadingText)}`;
  } else {
    btn.disabled = false;
    if (btn.dataset.originalHtml) {
      btn.innerHTML = btn.dataset.originalHtml;
    }
  }
}

export function showToast(message, type = 'primary', onClick = null) {
  const container = document.getElementById('toast-container');
  if (!container) return;

  const isLightBg = type === 'warning' || type === 'light' || type === 'info';
  const closeBtnClass = isLightBg ? 'btn-close' : 'btn-close btn-close-white';

  const toastEl = document.createElement('div');
  toastEl.className = `toast align-items-center text-bg-${type} border-0`;
  toastEl.setAttribute('role', 'alert');
  toastEl.innerHTML = `
    <div class="d-flex">
      <div class="toast-body">${escapeHtml(message)}</div>
      <button type="button" class="${closeBtnClass} me-2 m-auto" data-bs-dismiss="toast" aria-label="Đóng"></button>
    </div>
  `;
  container.appendChild(toastEl);

  const toast = new bootstrap.Toast(toastEl, { delay: onClick ? 8000 : 3200 });
  toastEl.addEventListener('hidden.bs.toast', () => toastEl.remove());

  // Thông báo có hành động (ví dụ mở hội thoại khi có tin nhắn mới): bấm vào nội dung để thực hiện
  if (typeof onClick === 'function') {
    const body = toastEl.querySelector('.toast-body');
    body.style.cursor = 'pointer';
    body.addEventListener('click', () => {
      toast.hide();
      onClick();
    });
  }

  toast.show();
}