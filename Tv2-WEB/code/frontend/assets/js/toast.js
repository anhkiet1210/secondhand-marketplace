/* toast.js – thông báo Toast dùng chung cho cả website.
   Cần nạp SAU bootstrap.bundle.min.js.

   Cách dùng:
     showToast('Đăng nhập thành công');                  // màu xanh lá
     showToast('Email hoặc mật khẩu không đúng', 'error'); // màu đỏ
     showToast('Phiên đăng nhập đã hết hạn', 'warning');   // màu vàng
*/
function showToast(message, type) {
  var colors = { success: 'text-bg-success', error: 'text-bg-danger', warning: 'text-bg-warning' };
  var colorClass = colors[type] || colors.success;

  // Tạo khung chứa một lần duy nhất
  var container = document.getElementById('toastContainer');
  if (!container) {
    container = document.createElement('div');
    container.id = 'toastContainer';
    container.className = 'toast-container position-fixed top-0 end-0 p-3';
    document.body.appendChild(container);
  }

  var toast = document.createElement('div');
  toast.className = 'toast align-items-center border-0 ' + colorClass;
  toast.setAttribute('role', type === 'error' ? 'alert' : 'status');
  toast.setAttribute('aria-live', type === 'error' ? 'assertive' : 'polite');
  toast.setAttribute('aria-atomic', 'true');

  var wrapper = document.createElement('div');
  wrapper.className = 'd-flex';

  var body = document.createElement('div');
  body.className = 'toast-body';
  body.textContent = message; // textContent để tránh chèn mã độc từ nội dung lỗi

  var closeBtn = document.createElement('button');
  closeBtn.type = 'button';
  closeBtn.className = 'btn-close me-2 m-auto' + (type === 'warning' ? '' : ' btn-close-white');
  closeBtn.setAttribute('data-bs-dismiss', 'toast');
  closeBtn.setAttribute('aria-label', 'Đóng');

  wrapper.appendChild(body);
  wrapper.appendChild(closeBtn);
  toast.appendChild(wrapper);
  container.appendChild(toast);

  toast.addEventListener('hidden.bs.toast', function () { toast.remove(); });
  new bootstrap.Toast(toast, { delay: 4000 }).show();
}
