const API_BASE = 'http://127.0.0.1:5000/api';
const PLACEHOLDER_IMG = 'https://placehold.co/400x300/e9ecef/495057?text=Secondhand+Item';

let currentPage = 1;
let currentEditImages = [];

let selectedCategoryId = '';
let currentDashboardTab = 'buyer-orders';

// --- TIỆN ÍCH CHUNG ---
function formatVND(amount) {
    return new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' }).format(amount);
}

function formatDate(isoStr) {
    if (!isoStr) return '';
    return new Date(isoStr).toLocaleString('vi-VN', {
        day: '2-digit', month: '2-digit', year: 'numeric',
        hour: '2-digit', minute: '2-digit'
    });
}

function formatCondition(status) {
    const map = {
        'like_new': { text: 'Như mới', badge: 'bg-success' },
        'good': { text: 'Tốt', badge: 'bg-primary' },
        'fair': { text: 'Khá', badge: 'bg-warning text-dark' },
        'poor': { text: 'Cũ', badge: 'bg-secondary' }
    };
    return map[status] || { text: status, badge: 'bg-secondary' };
}

function formatProductStatus(status) {
    const map = {
        'pending':  { text: 'Chờ duyệt', badge: 'bg-warning text-dark' },
        'active':   { text: 'Đang bán',  badge: 'bg-success' },
        'sold':     { text: 'Đã bán',    badge: 'bg-secondary' },
        'rejected': { text: 'Từ chối',   badge: 'bg-danger' },
        'hidden':   { text: 'Đang ẩn',   badge: 'bg-dark' },
        'reserved': { text: 'Đã đặt',    badge: 'bg-info text-dark' }
    };
    return map[status] || { text: status, badge: 'bg-secondary' };
}

function formatOrderStatus(status) {
    const map = {
        'pending':   { text: 'Chờ xác nhận', badge: 'bg-warning text-dark' },
        'confirmed': { text: 'Đã xác nhận',  badge: 'bg-primary' },
        'shipping':  { text: 'Đang giao',    badge: 'bg-info text-dark' },
        'completed': { text: 'Hoàn thành',   badge: 'bg-success' },
        'cancelled': { text: 'Đã hủy',       badge: 'bg-danger' }
    };
    return map[status] || { text: status, badge: 'bg-secondary' };
}

function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    if (!container) return;

    const config = {
        success: { bg: 'text-bg-success', icon: 'bi-check-circle-fill', closeBtn: 'btn-close btn-close-white' },
        danger:  { bg: 'text-bg-danger',  icon: 'bi-exclamation-triangle-fill', closeBtn: 'btn-close btn-close-white' },
        warning: { bg: 'text-bg-warning', icon: 'bi-exclamation-circle-fill', closeBtn: 'btn-close' },
        info:    { bg: 'text-bg-dark',    icon: 'bi-info-circle-fill', closeBtn: 'btn-close btn-close-white' }
    };
    const style = config[type] || config.info;

    const toastEl = document.createElement('div');
    toastEl.className = `toast align-items-center ${style.bg} border-0 shadow`;
    toastEl.setAttribute('role', 'alert');
    toastEl.innerHTML = `
        <div class="d-flex">
            <div class="toast-body d-flex align-items-center gap-2">
                <i class="bi ${style.icon} fs-5"></i>
                <span class="toast-message"></span>
            </div>
            <button type="button" class="${style.closeBtn} me-2 m-auto" data-bs-dismiss="toast"></button>
        </div>
    `;
    toastEl.querySelector('.toast-message').textContent = message;

    container.appendChild(toastEl);
    const toast = new bootstrap.Toast(toastEl, { delay: 3500 });
    toast.show();
    toastEl.addEventListener('hidden.bs.toast', () => toastEl.remove());
}

function getToken() {
    return localStorage.getItem('token');
}

function getCurrentUser() {
    const raw = localStorage.getItem('user');
    return raw ? JSON.parse(raw) : null;
}

function getUserRole() {
    const user = getCurrentUser();
    if (user && user.role) return user.role;
    const token = getToken();
    if (!token) return 'user';
    try {
        const payload = JSON.parse(atob(token.split('.')[1]));
        return payload.role || 'user';
    } catch {
        return 'user';
    }
}

async function apiFetch(endpoint, options = {}) {
    const isFormData = options.body instanceof FormData;
    const headers = { ...(options.headers || {}) };

    if (!isFormData && !headers['Content-Type']) {
        headers['Content-Type'] = 'application/json';
    }

    const token = getToken();
    if (token) {
        headers['Authorization'] = `Bearer ${token}`;
    }

    const response = await fetch(`${API_BASE}${endpoint}`, { ...options, headers });
    const data = await response.json();

    if (!response.ok) {
        if (response.status === 401 && token) {
            logout(false);
            showToast('Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại!', 'warning');
        }
        throw new Error(data.message || 'Có lỗi xảy ra!');
    }
    return data;
}

// --- KHỞI TẠO TRANG ---
document.addEventListener('DOMContentLoaded', () => {
    renderNavbarAuth();
    loadCategories();
    loadProducts();
});

// --- ĐIỀU HƯỚNG GIỮA CHỢ ĐỒ CŨ & QUẢN LÝ CÁ NHÂN ---
function showMarketplaceView(reload = false) {
    document.getElementById('dashboard-view').classList.add('d-none');
    document.getElementById('marketplace-view').classList.remove('d-none');
    if (reload) loadProducts();
}

function showDashboardView(tabName = 'buyer-orders') {
    if (!getToken()) {
        showToast('Vui lòng đăng nhập để truy cập trang quản lý!', 'warning');
        bootstrap.Modal.getOrCreateInstance(document.getElementById('authModal')).show();
        return;
    }

    const user = getCurrentUser();
    const role = getUserRole();
    document.getElementById('dashboard-user-subtitle').textContent =
        `Tài khoản: ${user.full_name} (${user.email}) — Vai trò: ${role === 'admin' ? 'Quản trị viên' : 'Thành viên'}`;

    // Hiển thị tab Duyệt tin đăng nếu là Admin
    const adminNav = document.getElementById('nav-item-admin-approval');
    if (role === 'admin') {
        adminNav.classList.remove('d-none');
        refreshPendingBadge();
    } else {
        adminNav.classList.add('d-none');
    }

    document.getElementById('marketplace-view').classList.add('d-none');
    document.getElementById('dashboard-view').classList.remove('d-none');
    switchDashboardTab(tabName);
}

function switchDashboardTab(tabName) {
    currentDashboardTab = tabName;
    document.querySelectorAll('#dashboard-tabs .nav-link').forEach(btn => btn.classList.remove('active'));
    document.getElementById(`btn-tab-${tabName}`)?.classList.add('active');

    if (tabName === 'buyer-orders') loadBuyerOrders();
    else if (tabName === 'seller-products') loadSellerProducts();
    else if (tabName === 'seller-orders') loadSellerOrders();
    else if (tabName === 'admin-approval') loadAdminPendingProducts();
}

// --- 1. XÁC THỰC NGƯỜI DÙNG ---
function showAuthError(formType, message) {
    const box = document.getElementById(`${formType}-error-box`);
    const text = document.getElementById(`${formType}-error-text`);
    if (box && text) {
        text.textContent = message;
        box.classList.remove('d-none');
        box.classList.add('d-flex');
    }
    if (formType === 'login') {
        document.getElementById('login-email').classList.add('is-invalid');
        document.getElementById('login-password').classList.add('is-invalid');
    } else if (formType === 'register') {
        document.getElementById('reg-email').classList.add('is-invalid');
    }
}

function clearAuthErrors() {
    ['login', 'register'].forEach(type => {
        const box = document.getElementById(`${type}-error-box`);
        if (box) {
            box.classList.add('d-none');
            box.classList.remove('d-flex');
        }
    });
    document.querySelectorAll('#authModal .form-control').forEach(input => input.classList.remove('is-invalid'));
}

function renderNavbarAuth() {
    const container = document.getElementById('nav-auth-area');
    const user = getCurrentUser();
    const role = getUserRole();

    if (user && getToken()) {
        const adminMenuItem = role === 'admin'
            ? `<li><button class="dropdown-item text-primary fw-semibold" onclick="showDashboardView('admin-approval')"><i class="bi bi-shield-check me-2"></i>Duyệt tin đăng (Admin)</button></li>`
            : '';

        container.innerHTML = `
            <button class="btn btn-warning btn-sm fw-semibold" data-bs-toggle="modal" data-bs-target="#postProductModal">
                <i class="bi bi-plus-circle me-1"></i>Đăng bán
            </button>
            <button class="btn btn-outline-light btn-sm position-relative" onclick="openCartModal()">
                <i class="bi bi-cart3"></i> Giỏ hàng
                <span id="cart-badge" class="badge bg-danger ms-1">0</span>
            </button>
            <div class="dropdown">
                <button class="btn btn-light btn-sm fw-semibold dropdown-toggle d-flex align-items-center gap-1" data-bs-toggle="dropdown">
                    <span class="badge rounded-pill bg-success p-1"></span>
                    <i class="bi bi-person-circle"></i>
                    <span>${user.full_name}</span>
                </button>
                <ul class="dropdown-menu dropdown-menu-end shadow-sm">
                    <li><button class="dropdown-item" onclick="showDashboardView('buyer-orders')"><i class="bi bi-bag-check me-2"></i>Lịch sử đơn mua</button></li>
                    <li><button class="dropdown-item" onclick="showDashboardView('seller-products')"><i class="bi bi-box-seam me-2"></i>Tin đăng của tôi</button></li>
                    <li><button class="dropdown-item" onclick="showDashboardView('seller-orders')"><i class="bi bi-receipt me-2"></i>Đơn khách đặt</button></li>
                    ${adminMenuItem}
                    <li><hr class="dropdown-divider"></li>
                    <li><button class="dropdown-item text-danger" onclick="logout()"><i class="bi bi-box-arrow-right me-2"></i>Đăng xuất</button></li>
                </ul>
            </div>
        `;
        updateCartBadge();
    } else {
        container.innerHTML = `
            <button class="btn btn-outline-light btn-sm" data-bs-toggle="modal" data-bs-target="#authModal" onclick="clearAuthErrors()">
                Đăng nhập / Đăng ký
            </button>
        `;
    }
}

async function handleLogin(e) {
    e.preventDefault();
    clearAuthErrors();

    const email = document.getElementById('login-email').value;
    const password = document.getElementById('login-password').value;
    const submitBtn = document.getElementById('login-submit-btn');

    submitBtn.disabled = true;
    submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Đang xác thực...';

    try {
        const res = await apiFetch('/login', {
            method: 'POST',
            body: JSON.stringify({ email, password })
        });

        localStorage.setItem('token', res.token);
        localStorage.setItem('user', JSON.stringify(res.user));

        submitBtn.classList.remove('btn-dark');
        submitBtn.classList.add('btn-success');
        submitBtn.innerHTML = '<i class="bi bi-check-circle-fill me-2"></i>Đăng nhập thành công!';

        setTimeout(() => {
            bootstrap.Modal.getInstance(document.getElementById('authModal'))?.hide();
            e.target.reset();
            submitBtn.disabled = false;
            submitBtn.classList.remove('btn-success');
            submitBtn.classList.add('btn-dark');
            submitBtn.innerHTML = 'Đăng nhập';

            renderNavbarAuth();
            showToast(`Đăng nhập thành công! Xin chào, ${res.user.full_name}.`, 'success');
        }, 650);
    } catch (err) {
        submitBtn.disabled = false;
        submitBtn.innerHTML = 'Đăng nhập';
        showAuthError('login', err.message);
    }
}

async function handleRegister(e) {
    e.preventDefault();
    clearAuthErrors();

    const submitBtn = document.getElementById('reg-submit-btn');
    submitBtn.disabled = true;
    submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Đang tạo tài khoản...';

    const payload = {
        full_name: document.getElementById('reg-name').value,
        email: document.getElementById('reg-email').value,
        phone: document.getElementById('reg-phone').value,
        password: document.getElementById('reg-password').value
    };

    try {
        const res = await apiFetch('/register', {
            method: 'POST',
            body: JSON.stringify(payload)
        });

        e.target.reset();
        const loginTabBtn = document.querySelector('[data-bs-target="#login-tab"]');
        if (loginTabBtn) bootstrap.Tab.getOrCreateInstance(loginTabBtn).show();
        document.getElementById('login-email').value = payload.email;
        showToast(res.message + ' Vui lòng nhập mật khẩu để đăng nhập.', 'success');
    } catch (err) {
        showAuthError('register', err.message);
    } finally {
        submitBtn.disabled = false;
        submitBtn.innerHTML = 'Tạo tài khoản';
    }
}

function logout(notify = true) {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    renderNavbarAuth();
    showMarketplaceView();
    if (notify) showToast('Bạn đã đăng xuất khỏi hệ thống.', 'info');
}

// --- 2. DANH MỤC & DANH SÁCH SẢN PHẨM ---
async function loadCategories() {
    try {
        const res = await apiFetch('/categories');
        const filterContainer = document.getElementById('category-filters');
        const postSelect = document.getElementById('post-category');
        const editSelect = document.getElementById('edit-category');

        res.categories.forEach(cat => {
            const btn = document.createElement('button');
            btn.className = 'btn btn-sm btn-outline-dark';
            btn.textContent = cat.name;
            btn.onclick = () => selectCategory(btn, cat.id);
            filterContainer.appendChild(btn);

            [postSelect, editSelect].forEach(sel => {
                if (sel) {
                    const opt = document.createElement('option');
                    opt.value = cat.id;
                    opt.textContent = cat.name;
                    sel.appendChild(opt);
                }
            });
        });
    } catch (err) {
        console.error('Lỗi tải danh mục:', err);
    }
}

function selectCategory(clickedBtn, catId) {
    document.querySelectorAll('#category-filters .btn').forEach(b => {
        b.classList.remove('btn-dark', 'active');
        b.classList.add('btn-outline-dark');
    });
    clickedBtn.classList.remove('btn-outline-dark');
    clickedBtn.classList.add('btn-dark', 'active');

    selectedCategoryId = catId;
    loadProducts();
}

function handleSearch(e) {
    e.preventDefault();
    showMarketplaceView();
    loadProducts();
}

async function loadProducts(page = 1) {
    currentPage = page;
    const grid = document.getElementById('product-grid');
    const paginationNav = document.getElementById('pagination-container');
    grid.innerHTML = '<div class="col-12 text-center py-5 text-muted">Đang tải sản phẩm...</div>';

    const params = new URLSearchParams();
    const q = document.getElementById('search-input').value.trim();
    const sort = document.getElementById('sort-select').value;

    params.append('page', currentPage);
    params.append('limit', 12);
    if (q) params.append('q', q);
    if (selectedCategoryId) params.append('category_id', selectedCategoryId);
    if (sort) params.append('sort', sort);

    try {
        const res = await apiFetch(`/products?${params.toString()}`);
        if (res.products.length === 0) {
            grid.innerHTML = '<div class="col-12 text-center py-5 text-muted">Không tìm thấy sản phẩm đang bán nào.</div>';
            if (paginationNav) paginationNav.innerHTML = '';
            return;
        }

        grid.innerHTML = res.products.map(p => {
            const cond = formatCondition(p.condition_status);
            return `
                <div class="col">
                    <div class="card h-100 product-card border-0 shadow-sm" onclick="openProductDetail(${p.id})">
                        <img src="${p.thumbnail || PLACEHOLDER_IMG}" 
                             onerror="this.onerror=null;this.src='${PLACEHOLDER_IMG}';" 
                             class="card-img-top product-img" alt="${p.title}">
                        <div class="card-body d-flex flex-column">
                            <div class="mb-1">
                                <span class="badge ${cond.badge}">${cond.text}</span>
                                <small class="text-muted ms-1">${p.category_name || ''}</small>
                            </div>
                            <h6 class="card-title text-truncate" title="${p.title}">${p.title}</h6>
                            <div class="price-text mt-auto">${formatVND(p.price)}</div>
                        </div>
                        <div class="card-footer bg-white border-top-0 small text-muted">
                            <i class="bi bi-person me-1"></i>${p.seller_name}
                        </div>
                    </div>
                </div>
            `;
        }).join('');

        renderPagination(res.pagination);
    } catch (err) {
        grid.innerHTML = `<div class="col-12 text-danger text-center py-4">${err.message}</div>`;
        if (paginationNav) paginationNav.innerHTML = '';
    }
}

function renderPagination(pagination) {
    const nav = document.getElementById('pagination-container');
    if (!nav) return;

    const { page, total_pages } = pagination;
    if (total_pages <= 1) {
        nav.innerHTML = '';
        return;
    }

    let itemsHtml = `
        <li class="page-item ${page <= 1 ? 'disabled' : ''}">
            <button class="page-link" onclick="changeProductPage(${page - 1})">&laquo; Trước</button>
        </li>
    `;

    for (let i = 1; i <= total_pages; i++) {
        itemsHtml += `
            <li class="page-item ${i === page ? 'active' : ''}">
                <button class="page-link" onclick="changeProductPage(${i})">${i}</button>
            </li>
        `;
    }

    itemsHtml += `
        <li class="page-item ${page >= total_pages ? 'disabled' : ''}">
            <button class="page-link" onclick="changeProductPage(${page + 1})">Sau &raquo;</button>
        </li>
    `;

    nav.innerHTML = `<ul class="pagination shadow-sm mb-0">${itemsHtml}</ul>`;
}

function changeProductPage(newPage) {
    loadProducts(newPage);
    document.getElementById('marketplace-view')?.scrollIntoView({ behavior: 'smooth' });
}

// --- 3. CHI TIẾT SẢN PHẨM & ĐĂNG BÁN ---
async function openProductDetail(productId) {
    try {
        const res = await apiFetch(`/products/${productId}`);
        const p = res.product;
        const cond = formatCondition(p.condition_status);
        const mainImg = p.images.length > 0 ? p.images[0].image_url : PLACEHOLDER_IMG;

        // Render dải ảnh thu nhỏ nếu sản phẩm có từ 2 ảnh trở lên
        const thumbsHtml = p.images.length > 1
            ? `<div class="d-flex gap-2 mt-2 justify-content-center">
                ${p.images.map((img, idx) => `
                    <img src="${img.image_url}" 
                         onerror="this.onerror=null;this.src='${PLACEHOLDER_IMG}';"
                         class="gallery-thumb ${idx === 0 ? 'active' : ''}" 
                         onclick="switchDetailImage(this, '${img.image_url}')">
                `).join('')}
               </div>`
            : '';

        document.getElementById('product-detail-content').innerHTML = `
            <div class="modal-header">
                <h5 class="modal-title fw-bold">${p.title}</h5>
                <button type="button" class="btn-close" data-bs-dismiss="modal"></button>
            </div>
            <div class="modal-body">
                <div class="row g-4">
                    <div class="col-md-6">
                        <img id="detail-main-img" src="${mainImg}" 
                             onerror="this.onerror=null;this.src='${PLACEHOLDER_IMG}';" 
                             class="img-fluid rounded border w-100" style="height: 320px; object-fit: cover;">
                        ${thumbsHtml}
                    </div>
                    <div class="col-md-6 d-flex flex-column">
                        <div class="mb-2">
                            <span class="badge ${cond.badge}">${cond.text}</span>
                            <span class="badge bg-light text-dark border ms-1">${p.category.name}</span>
                        </div>
                        <h3 class="price-text my-2">${formatVND(p.price)}</h3>
                        <p class="text-muted">${p.description || 'Không có mô tả chi tiết.'}</p>
                        <div class="bg-light p-3 rounded mb-3 small">
                            <div><strong>Người bán:</strong> ${p.seller.full_name}</div>
                            <div><strong>Điện thoại:</strong> ${p.seller.phone || 'Chưa cập nhật'}</div>
                        </div>
                        <button class="btn btn-warning fw-bold mt-auto w-100" onclick="addToCart(${p.id})">
                            <i class="bi bi-cart-plus me-1"></i>Thêm vào giỏ hàng
                        </button>
                    </div>
                </div>
            </div>
        `;
        new bootstrap.Modal(document.getElementById('productDetailModal')).show();
    } catch (err) {
        showToast(err.message, 'danger');
    }
}

function switchDetailImage(thumbEl, imageUrl) {
    const mainImg = document.getElementById('detail-main-img');
    if (mainImg) mainImg.src = imageUrl;

    document.querySelectorAll('#product-detail-content .gallery-thumb').forEach(el => {
        el.classList.remove('active');
    });
    thumbEl.classList.add('active');
}

function handleImagePreview(e) {
    const container = document.getElementById('image-preview-container');
    container.innerHTML = '';
    const files = Array.from(e.target.files);

    if (files.length > 3) {
        showToast('Chỉ được chọn tối đa 3 hình ảnh!', 'warning');
        e.target.value = '';
        return;
    }

    files.forEach((file, index) => {
        if (file.size > 5 * 1024 * 1024) {
            showToast(`Ảnh "${file.name}" vượt quá 5MB, vui lòng chọn ảnh nhẹ hơn!`, 'warning');
            e.target.value = '';
            container.innerHTML = '';
            return;
        }

        const previewUrl = URL.createObjectURL(file);
        const wrapper = document.createElement('div');
        wrapper.className = 'position-relative border rounded overflow-hidden';
        wrapper.style.width = '88px';
        wrapper.style.height = '88px';
        wrapper.innerHTML = `
            <img src="${previewUrl}" class="w-100 h-100" style="object-fit: cover;">
            ${index === 0 ? '<span class="badge bg-dark position-absolute bottom-0 start-0 w-100 rounded-0" style="font-size: 0.65rem;">Ảnh bìa</span>' : ''}
        `;
        container.appendChild(wrapper);
    });
}

async function handleCreateProduct(e) {
    e.preventDefault();
    const fileInput = document.getElementById('post-images-input');
    const files = Array.from(fileInput.files);

    if (files.length === 0 || files.length > 3) {
        showToast('Vui lòng chọn từ 1 đến 3 hình ảnh hợp lệ!', 'warning');
        return;
    }

    const submitBtn = document.getElementById('post-submit-btn');
    submitBtn.disabled = true;

    try {
        // Bước 1: Tải file ảnh lên Cloudinary qua POST /api/upload
        submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Đang tải ảnh lên...';
        const formData = new FormData();
        files.forEach(file => formData.append('images', file));

        const uploadRes = await apiFetch('/upload', {
            method: 'POST',
            body: formData
        });

        // Bước 2: Lưu thông tin sản phẩm kèm danh sách URL thật vừa nhận được
        submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Đang đăng tin...';
        const payload = {
            title: document.getElementById('post-title').value,
            category_id: Number(document.getElementById('post-category').value),
            condition_status: document.getElementById('post-condition').value,
            price: Number(document.getElementById('post-price').value),
            description: document.getElementById('post-description').value,
            images: uploadRes.urls
        };

        const res = await apiFetch('/products', {
            method: 'POST',
            body: JSON.stringify(payload)
        });

        bootstrap.Modal.getInstance(document.getElementById('postProductModal')).hide();
        e.target.reset();
        document.getElementById('image-preview-container').innerHTML = '';
        showToast(res.message, 'success');

        if (!document.getElementById('dashboard-view').classList.contains('d-none')) {
            switchDashboardTab('seller-products');
        }
    } catch (err) {
        showToast(err.message, 'danger');
    } finally {
        submitBtn.disabled = false;
        submitBtn.innerHTML = 'Đăng tin';
    }
}

// --- 4. GIỎ HÀNG & ĐẶT HÀNG ---
async function updateCartBadge() {
    if (!getToken()) return;
    try {
        const res = await apiFetch('/cart');
        const badge = document.getElementById('cart-badge');
        if (badge) badge.textContent = res.total_items;
    } catch (err) {
        console.error(err);
    }
}

async function addToCart(productId) {
    if (!getToken()) {
        showToast('Vui lòng đăng nhập để thêm sản phẩm vào giỏ hàng!', 'warning');
        bootstrap.Modal.getInstance(document.getElementById('productDetailModal'))?.hide();
        bootstrap.Modal.getOrCreateInstance(document.getElementById('authModal')).show();
        return;
    }
    try {
        const res = await apiFetch('/cart', {
            method: 'POST',
            body: JSON.stringify({ product_id: productId })
        });
        showToast(res.message, 'success');
        updateCartBadge();
        bootstrap.Modal.getInstance(document.getElementById('productDetailModal'))?.hide();
    } catch (err) {
        showToast(err.message, 'danger');
    }
}

async function openCartModal() {
    try {
        const res = await apiFetch('/cart');
        const container = document.getElementById('cart-items-container');
        const checkoutForm = document.getElementById('checkout-form');

        if (res.items.length === 0) {
            container.innerHTML = '<p class="text-center text-muted my-4">Giỏ hàng của bạn đang trống.</p>';
            checkoutForm.classList.add('d-none');
        } else {
            container.innerHTML = res.items.map(item => `
                <div class="d-flex justify-content-between align-items-center border-bottom py-2">
                    <div>
                        <div class="fw-semibold">${item.title}</div>
                        <small class="text-muted">Người bán: ${item.seller_name}</small>
                    </div>
                    <div class="d-flex align-items-center gap-3">
                        <span class="price-text">${formatVND(item.price)}</span>
                        <button class="btn btn-sm btn-outline-danger" onclick="removeFromCart(${item.product_id})">
                            <i class="bi bi-trash"></i>
                        </button>
                    </div>
                </div>
            `).join('');

            document.getElementById('cart-total-price').textContent = formatVND(res.total_amount);
            checkoutForm.classList.remove('d-none');
        }
        bootstrap.Modal.getOrCreateInstance(document.getElementById('cartModal')).show();
    } catch (err) {
        showToast(err.message, 'danger');
    }
}

async function removeFromCart(productId) {
    try {
        const res = await apiFetch(`/cart/${productId}`, { method: 'DELETE' });
        showToast(res.message, 'info');
        updateCartBadge();
        openCartModal();
    } catch (err) {
        showToast(err.message, 'danger');
    }
}

async function handleCheckout(e) {
    e.preventDefault();
    const payload = {
        shipping_name: document.getElementById('ship-name').value,
        shipping_phone: document.getElementById('ship-phone').value,
        shipping_address: document.getElementById('ship-address').value
    };

    try {
        const res = await apiFetch('/orders', {
            method: 'POST',
            body: JSON.stringify(payload)
        });
        showToast(res.message, 'success');
        bootstrap.Modal.getInstance(document.getElementById('cartModal')).hide();
        e.target.reset();
        updateCartBadge();
        loadProducts();
    } catch (err) {
        showToast(err.message, 'danger');
    }
}

// --- 5. TRANG QUẢN LÝ CÁ NHÂN (DASHBOARD) ---

// Tab 1: Lịch sử đơn mua của tôi
async function loadBuyerOrders() {
    const container = document.getElementById('dashboard-content');
    container.innerHTML = '<div class="text-center py-5 text-muted">Đang tải lịch sử đơn mua...</div>';

    try {
        const res = await apiFetch('/orders');
        if (res.orders.length === 0) {
            container.innerHTML = '<div class="bg-white p-5 rounded shadow-sm text-center text-muted">Bạn chưa có đơn mua hàng nào.</div>';
            return;
        }

        container.innerHTML = res.orders.map(order => {
            const st = formatOrderStatus(order.status);
            const cancelBtn = order.status === 'pending'
                ? `<button class="btn btn-sm btn-outline-danger" onclick="changeOrderStatus(${order.id}, 'cancelled')">Hủy đơn</button>`
                : '';

            const itemsHtml = order.items.map(it => `
                <div class="d-flex align-items-center justify-content-between py-2 border-bottom">
                    <div class="d-flex align-items-center gap-3">
                        <img src="${it.thumbnail || PLACEHOLDER_IMG}" onerror="this.onerror=null;this.src='${PLACEHOLDER_IMG}';" class="thumb-sm">
                        <div>
                            <div class="fw-semibold">${it.title_snapshot}</div>
                            <small class="text-muted">Mã SP: #${it.product_id}</small>
                        </div>
                    </div>
                    <div class="fw-semibold">${formatVND(it.price_snapshot)}</div>
                </div>
            `).join('');

            return `
                <div class="card border-0 shadow-sm mb-3">
                    <div class="card-header bg-white d-flex flex-wrap justify-content-between align-items-center gap-2">
                        <div>
                            <span class="fw-bold me-2">Đơn hàng #${order.id}</span>
                            <span class="text-muted small me-2"><i class="bi bi-shop me-1"></i>Người bán: ${order.seller_name}</span>
                            <span class="text-muted small"><i class="bi bi-clock me-1"></i>${formatDate(order.created_at)}</span>
                        </div>
                        <span class="badge ${st.badge}">${st.text}</span>
                    </div>
                    <div class="card-body">
                        ${itemsHtml}
                        <div class="d-flex flex-wrap justify-content-between align-items-center mt-3 gap-2">
                            <div class="small text-muted">
                                <i class="bi bi-geo-alt me-1"></i>Nhận hàng: <strong>${order.shipping_name}</strong> (${order.shipping_phone}) — ${order.shipping_address}
                            </div>
                            <div class="d-flex align-items-center gap-3">
                                ${cancelBtn}
                                <div>Tổng tiền: <span class="price-text">${formatVND(order.total_amount)}</span></div>
                            </div>
                        </div>
                    </div>
                </div>
            `;
        }).join('');
    } catch (err) {
        container.innerHTML = `<div class="alert alert-danger">${err.message}</div>`;
    }
}

// Tab 2: Tin đăng của tôi
async function loadSellerProducts() {
    const container = document.getElementById('dashboard-content');
    container.innerHTML = '<div class="text-center py-5 text-muted">Đang tải danh sách tin đăng...</div>';

    try {
        const res = await apiFetch('/seller/products');
        if (res.products.length === 0) {
            container.innerHTML = '<div class="bg-white p-5 rounded shadow-sm text-center text-muted">Bạn chưa đăng bán sản phẩm nào.</div>';
            return;
        }

        const rows = res.products.map(p => {
            const st = formatProductStatus(p.status);
            const cond = formatCondition(p.condition_status);
            const safeTitle = p.title.replace(/'/g, "\\'").replace(/"/g, '&quot;');

            let actions = [];
            if (p.status === 'active') {
                actions.push(`<button class="btn btn-sm btn-outline-secondary" title="Ẩn tin" onclick="toggleVisibility(${p.id})"><i class="bi bi-eye-slash"></i></button>`);
            } else if (p.status === 'hidden') {
                actions.push(`<button class="btn btn-sm btn-outline-success" title="Hiển thị lại" onclick="toggleVisibility(${p.id})"><i class="bi bi-eye"></i></button>`);
            }

            if (p.status !== 'sold' && p.status !== 'reserved') {
                actions.push(`<button class="btn btn-sm btn-outline-primary" title="Chỉnh sửa" onclick="openEditProductModal(${p.id})"><i class="bi bi-pencil"></i></button>`);
                actions.push(`<button class="btn btn-sm btn-outline-danger" title="Xóa tin" onclick="confirmDeleteProduct(${p.id}, '${safeTitle}')"><i class="bi bi-trash"></i></button>`);
            }

            const actionHtml = actions.length > 0
                ? `<div class="btn-group btn-group-sm">${actions.join('')}</div>`
                : '<span class="text-muted small">—</span>';

            return `
                <tr>
                    <td>
                        <div class="d-flex align-items-center gap-3">
                            <img src="${p.thumbnail || PLACEHOLDER_IMG}" onerror="this.onerror=null;this.src='${PLACEHOLDER_IMG}';" class="thumb-sm">
                            <div>
                                <div class="fw-semibold">${p.title}</div>
                                <small class="text-muted">${p.category_name || ''} • ${cond.text}</small>
                            </div>
                        </div>
                    </td>
                    <td class="price-text">${formatVND(p.price)}</td>
                    <td><span class="badge ${st.badge}">${st.text}</span></td>
                    <td class="small text-muted">${formatDate(p.created_at)}</td>
                    <td class="text-end">${actionHtml}</td>
                </tr>
            `;
        }).join('');

        container.innerHTML = `
            <div class="card border-0 shadow-sm">
                <div class="table-responsive">
                    <table class="table table-hover align-middle mb-0">
                        <thead class="table-light">
                            <tr>
                                <th>Sản phẩm</th>
                                <th>Giá bán</th>
                                <th>Trạng thái</th>
                                <th>Ngày đăng</th>
                                <th class="text-end">Thao tác</th>
                            </tr>
                        </thead>
                        <tbody>${rows}</tbody>
                    </table>
                </div>
            </div>
        `;
    } catch (err) {
        container.innerHTML = `<div class="alert alert-danger">${err.message}</div>`;
    }
}

async function openEditProductModal(productId) {
    try {
        const res = await apiFetch(`/seller/products/${productId}`);
        const p = res.product;

        document.getElementById('edit-product-id').value = p.id;
        document.getElementById('edit-title').value = p.title;
        document.getElementById('edit-category').value = p.category_id;
        document.getElementById('edit-condition').value = p.condition_status;
        document.getElementById('edit-price').value = p.price;
        document.getElementById('edit-description').value = p.description || '';

        // Lưu danh sách URL ảnh hiện tại
        currentEditImages = p.images.map(img => img.image_url);
        document.getElementById('edit-images-input').value = '';
        document.getElementById('edit-new-image-preview').innerHTML = '';

        const currentContainer = document.getElementById('edit-current-images');
        currentContainer.innerHTML = currentEditImages.map((url, idx) => `
            <div class="position-relative border rounded overflow-hidden" style="width: 72px; height: 72px;">
                <img src="${url}" onerror="this.onerror=null;this.src='${PLACEHOLDER_IMG}';" class="w-100 h-100" style="object-fit: cover;">
                ${idx === 0 ? '<span class="badge bg-dark position-absolute bottom-0 start-0 w-100 rounded-0" style="font-size: 0.6rem;">Ảnh bìa</span>' : ''}
            </div>
        `).join('');

        bootstrap.Modal.getOrCreateInstance(document.getElementById('editProductModal')).show();
    } catch (err) {
        showToast(err.message, 'danger');
    }
}

function handleEditImagePreview(e) {
    const container = document.getElementById('edit-new-image-preview');
    container.innerHTML = '';
    const files = Array.from(e.target.files);

    if (files.length > 3) {
        showToast('Chỉ được chọn tối đa 3 hình ảnh!', 'warning');
        e.target.value = '';
        return;
    }

    files.forEach((file, index) => {
        if (file.size > 5 * 1024 * 1024) {
            showToast(`Ảnh "${file.name}" vượt quá 5MB!`, 'warning');
            e.target.value = '';
            container.innerHTML = '';
            return;
        }
        const previewUrl = URL.createObjectURL(file);
        const wrapper = document.createElement('div');
        wrapper.className = 'position-relative border border-primary rounded overflow-hidden';
        wrapper.style.width = '72px';
        wrapper.style.height = '72px';
        wrapper.innerHTML = `
            <img src="${previewUrl}" class="w-100 h-100" style="object-fit: cover;">
            ${index === 0 ? '<span class="badge bg-primary position-absolute bottom-0 start-0 w-100 rounded-0" style="font-size: 0.6rem;">Ảnh bìa mới</span>' : ''}
        `;
        container.appendChild(wrapper);
    });
}

async function handleUpdateProduct(e) {
    e.preventDefault();
    const productId = document.getElementById('edit-product-id').value;
    const fileInput = document.getElementById('edit-images-input');
    const newFiles = Array.from(fileInput.files);

    const submitBtn = document.getElementById('edit-submit-btn');
    submitBtn.disabled = true;

    try {
        let finalImages = currentEditImages;

        // Nếu người dùng chọn file ảnh mới -> tải lên Cloudinary trước
        if (newFiles.length > 0) {
            submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Đang tải ảnh mới...';
            const formData = new FormData();
            newFiles.forEach(file => formData.append('images', file));
            const uploadRes = await apiFetch('/upload', { method: 'POST', body: formData });
            finalImages = uploadRes.urls;
        }

        submitBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Đang lưu...';
        const payload = {
            title: document.getElementById('edit-title').value,
            category_id: Number(document.getElementById('edit-category').value),
            condition_status: document.getElementById('edit-condition').value,
            price: Number(document.getElementById('edit-price').value),
            description: document.getElementById('edit-description').value,
            images: finalImages
        };

        const res = await apiFetch(`/products/${productId}`, {
            method: 'PUT',
            body: JSON.stringify(payload)
        });

        bootstrap.Modal.getInstance(document.getElementById('editProductModal'))?.hide();
        showToast(res.message, 'success');
        loadSellerProducts();
    } catch (err) {
        showToast(err.message, 'danger');
    } finally {
        submitBtn.disabled = false;
        submitBtn.innerHTML = 'Lưu thay đổi';
    }
}

function confirmDeleteProduct(productId, title) {
    document.getElementById('delete-product-title').textContent = `"${title}"`;
    const confirmBtn = document.getElementById('confirm-delete-btn');

    confirmBtn.onclick = async () => {
        confirmBtn.disabled = true;
        confirmBtn.textContent = 'Đang xóa...';
        try {
            const res = await apiFetch(`/products/${productId}`, { method: 'DELETE' });
            bootstrap.Modal.getInstance(document.getElementById('confirmDeleteModal'))?.hide();
            showToast(res.message, 'info');
            loadSellerProducts();
        } catch (err) {
            showToast(err.message, 'danger');
        } finally {
            confirmBtn.disabled = false;
            confirmBtn.textContent = 'Xóa ngay';
        }
    };

    bootstrap.Modal.getOrCreateInstance(document.getElementById('confirmDeleteModal')).show();
}

async function toggleVisibility(productId) {
    try {
        const res = await apiFetch(`/seller/products/${productId}/visibility`, { method: 'PATCH' });
        showToast(res.message, 'info');
        loadSellerProducts();
    } catch (err) {
        showToast(err.message, 'danger');
    }
}

// Tab 3: Đơn khách đặt
async function loadSellerOrders() {
    const container = document.getElementById('dashboard-content');
    container.innerHTML = '<div class="text-center py-5 text-muted">Đang tải danh sách đơn khách đặt...</div>';

    try {
        const res = await apiFetch('/seller/orders');
        if (res.orders.length === 0) {
            container.innerHTML = '<div class="bg-white p-5 rounded shadow-sm text-center text-muted">Chưa có khách hàng nào đặt mua sản phẩm của bạn.</div>';
            return;
        }

        container.innerHTML = res.orders.map(order => {
            const st = formatOrderStatus(order.status);
            let actionButtons = '';

            if (order.status === 'pending') {
                actionButtons = `
                    <button class="btn btn-sm btn-primary" onclick="changeOrderStatus(${order.id}, 'confirmed')">Xác nhận đơn</button>
                    <button class="btn btn-sm btn-outline-danger" onclick="changeOrderStatus(${order.id}, 'cancelled')">Từ chối / Hủy</button>
                `;
            } else if (order.status === 'confirmed') {
                actionButtons = `
                    <button class="btn btn-sm btn-success" onclick="changeOrderStatus(${order.id}, 'completed')">Đã giao thành công</button>
                    <button class="btn btn-sm btn-outline-danger" onclick="changeOrderStatus(${order.id}, 'cancelled')">Hủy đơn</button>
                `;
            }

            const itemsHtml = order.items.map(it => `
                <div class="d-flex align-items-center justify-content-between py-2 border-bottom">
                    <div class="d-flex align-items-center gap-3">
                        <img src="${it.thumbnail || PLACEHOLDER_IMG}" onerror="this.onerror=null;this.src='${PLACEHOLDER_IMG}';" class="thumb-sm">
                        <div class="fw-semibold">${it.title_snapshot}</div>
                    </div>
                    <div class="fw-semibold">${formatVND(it.price_snapshot)}</div>
                </div>
            `).join('');

            return `
                <div class="card border-0 shadow-sm mb-3">
                    <div class="card-header bg-white d-flex flex-wrap justify-content-between align-items-center gap-2">
                        <div>
                            <span class="fw-bold me-2">Đơn bán #${order.id}</span>
                            <span class="text-muted small me-2"><i class="bi bi-person me-1"></i>Khách: ${order.buyer_name}</span>
                            <span class="text-muted small"><i class="bi bi-clock me-1"></i>${formatDate(order.created_at)}</span>
                        </div>
                        <span class="badge ${st.badge}">${st.text}</span>
                    </div>
                    <div class="card-body">
                        ${itemsHtml}
                        <div class="d-flex flex-wrap justify-content-between align-items-center mt-3 gap-2">
                            <div class="small text-muted">
                                <i class="bi bi-truck me-1"></i>Giao tới: <strong>${order.shipping_name}</strong> (${order.shipping_phone}) — ${order.shipping_address}
                            </div>
                            <div class="d-flex align-items-center gap-2">
                                ${actionButtons}
                                <span class="ms-2">Doanh thu: <span class="price-text">${formatVND(order.total_amount)}</span></span>
                            </div>
                        </div>
                    </div>
                </div>
            `;
        }).join('');
    } catch (err) {
        container.innerHTML = `<div class="alert alert-danger">${err.message}</div>`;
    }
}

async function changeOrderStatus(orderId, status) {
    try {
        const res = await apiFetch(`/orders/${orderId}/status`, {
            method: 'PATCH',
            body: JSON.stringify({ status })
        });
        showToast(res.message, 'success');
        switchDashboardTab(currentDashboardTab);
    } catch (err) {
        showToast(err.message, 'danger');
    }
}

// Tab 4: Duyệt tin đăng (Admin)
async function refreshPendingBadge() {
    if (getUserRole() !== 'admin') return;
    try {
        const res = await apiFetch('/admin/products?status=pending');
        const badge = document.getElementById('pending-count-badge');
        if (badge) badge.textContent = res.products.length;
    } catch (err) {
        console.error(err);
    }
}

async function loadAdminPendingProducts() {
    const container = document.getElementById('dashboard-content');
    container.innerHTML = '<div class="text-center py-5 text-muted">Đang tải danh sách tin chờ duyệt...</div>';

    try {
        const res = await apiFetch('/admin/products?status=pending');
        const badge = document.getElementById('pending-count-badge');
        if (badge) badge.textContent = res.products.length;

        if (res.products.length === 0) {
            container.innerHTML = '<div class="bg-white p-5 rounded shadow-sm text-center text-muted"><i class="bi bi-check2-circle fs-2 text-success d-block mb-2"></i>Không còn tin đăng nào đang chờ duyệt.</div>';
            return;
        }

        const rows = res.products.map(p => {
            const cond = formatCondition(p.condition_status);
            return `
                <tr>
                    <td>
                        <div class="d-flex align-items-center gap-3">
                            <img src="${p.thumbnail || PLACEHOLDER_IMG}" onerror="this.onerror=null;this.src='${PLACEHOLDER_IMG}';" class="thumb-sm">
                            <div>
                                <div class="fw-semibold">${p.title}</div>
                                <small class="text-muted">${p.category_name || ''} • ${cond.text}</small>
                                <div class="small text-secondary text-truncate" style="max-width: 300px;">${p.description || ''}</div>
                            </div>
                        </div>
                    </td>
                    <td>
                        <div class="fw-semibold small">${p.seller_name}</div>
                        <small class="text-muted">${p.seller_email}</small>
                    </td>
                    <td class="price-text">${formatVND(p.price)}</td>
                    <td class="small text-muted">${formatDate(p.created_at)}</td>
                    <td class="text-end text-nowrap">
                        <button class="btn btn-sm btn-success me-1" onclick="moderateProduct(${p.id}, 'active')">
                            <i class="bi bi-check-lg me-1"></i>Duyệt
                        </button>
                        <button class="btn btn-sm btn-outline-danger" onclick="moderateProduct(${p.id}, 'rejected')">
                            <i class="bi bi-x-lg me-1"></i>Từ chối
                        </button>
                    </td>
                </tr>
            `;
        }).join('');

        container.innerHTML = `
            <div class="card border-0 shadow-sm">
                <div class="table-responsive">
                    <table class="table table-hover align-middle mb-0">
                        <thead class="table-light">
                            <tr>
                                <th>Sản phẩm chờ duyệt</th>
                                <th>Người đăng</th>
                                <th>Giá bán</th>
                                <th>Thời gian gửi</th>
                                <th class="text-end">Phê duyệt</th>
                            </tr>
                        </thead>
                        <tbody>${rows}</tbody>
                    </table>
                </div>
            </div>
        `;
    } catch (err) {
        container.innerHTML = `<div class="alert alert-danger">${err.message}</div>`;
    }
}

async function moderateProduct(productId, status) {
    try {
        const res = await apiFetch(`/admin/products/${productId}/status`, {
            method: 'PATCH',
            body: JSON.stringify({ status })
        });
        showToast(res.message, status === 'active' ? 'success' : 'warning');
        loadAdminPendingProducts();
    } catch (err) {
        showToast(err.message, 'danger');
    }
}