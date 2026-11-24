const ProfileModule = (() => {
  const API_BASE = "http://127.0.0.1:5000/api";

  function getAuthHeaders(isJson = true) {
    const token =
      localStorage.getItem("token") || localStorage.getItem("access_token");
    const headers = {};
    if (isJson) headers["Content-Type"] = "application/json";
    if (token) headers["Authorization"] = `Bearer ${token}`;
    return headers;
  }

  // 1. HỒ SƠ CÁ NHÂN & ĐỔI MẬT KHẨU
  async function loadUserProfile() {
    try {
      const res = await fetch(`${API_BASE}/users/profile`, {
        headers: getAuthHeaders(),
      });
      if (!res.ok) return;
      const data = await res.json();
      const user = data.user || data;

      if (document.getElementById("profileFullName"))
        document.getElementById("profileFullName").value = user.full_name || "";
      if (document.getElementById("profilePhone"))
        document.getElementById("profilePhone").value = user.phone || "";
      if (document.getElementById("profileAddress"))
        document.getElementById("profileAddress").value = user.address || "";
    } catch (err) {
      console.error("[ProfileModule] Lỗi tải hồ sơ:", err);
    }
  }

  async function updateProfile(payload) {
    const res = await fetch(`${API_BASE}/users/profile`, {
      method: "PUT",
      headers: getAuthHeaders(),
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.message || "Cập nhật hồ sơ thất bại");
    alert("Cập nhật thông tin cá nhân thành công!");
    return data;
  }

  async function changePassword(oldPassword, newPassword) {
    const res = await fetch(`${API_BASE}/users/password`, {
      method: "PUT",
      headers: getAuthHeaders(),
      body: JSON.stringify({
        old_password: oldPassword,
        new_password: newPassword,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.message || "Đổi mật khẩu thất bại");
    alert("Đổi mật khẩu thành công!");
    return data;
  }

  // 2. THAO TÁC WISHLIST (THẢ TIM)
  async function toggleWishlist(productId, btnElement) {
    const token =
      localStorage.getItem("token") || localStorage.getItem("access_token");
    if (!token) {
      alert("Vui lòng đăng nhập để lưu sản phẩm yêu thích!");
      return;
    }

    const isCurrentlyLiked = btnElement?.classList.contains("active");
    const method = isCurrentlyLiked ? "DELETE" : "POST";

    try {
      const res = await fetch(`${API_BASE}/wishlist/${productId}`, {
        method,
        headers: getAuthHeaders(),
      });
      const data = await res.json();
      if (!res.ok)
        throw new Error(data.message || "Thao tác Wishlist thất bại");

      if (btnElement) {
        btnElement.classList.toggle("active");
        btnElement.classList.toggle("text-danger");
      }
      loadWishlist();
    } catch (err) {
      console.error("[Wishlist] Lỗi:", err);
      alert(err.message);
    }
  }

  async function loadWishlist() {
    const container = document.getElementById("wishlistContainer");
    if (!container) return;

    try {
      const res = await fetch(`${API_BASE}/wishlist`, {
        headers: getAuthHeaders(),
      });
      if (!res.ok) return;
      const data = await res.json();
      const items = data.items || data.wishlist || [];

      container.innerHTML =
        items.length === 0
          ? '<p class="text-muted">Danh sách yêu thích đang trống.</p>'
          : items
              .map(
                (p) => `
                    <div class="d-flex justify-content-between align-items-center border-bottom py-2">
                        <div>
                            <strong>${p.title}</strong>
                            <div class="text-danger small">${Number(p.price).toLocaleString("vi-VN")} đ</div>
                        </div>
                        <button class="btn btn-sm btn-outline-danger" onclick="ProfileModule.toggleWishlist(${p.id})">Bỏ thích</button>
                    </div>
                `,
              )
              .join("");
    } catch (err) {
      console.error("[Wishlist] Lỗi tải danh sách:", err);
    }
  }

  // 3. RENDER CHUÔNG THÔNG BÁO
  async function fetchAndRenderNotifications() {
    const badge = document.getElementById("notificationBadge");
    const listEl = document.getElementById("notificationDropdownList");
    const token =
      localStorage.getItem("token") || localStorage.getItem("access_token");
    if (!token || !listEl) return;

    try {
      const res = await fetch(`${API_BASE}/notifications`, {
        headers: getAuthHeaders(),
      });
      if (!res.ok) return;
      const data = await res.json();
      const notifications = data.notifications || data || [];
      const unreadCount = notifications.filter((n) => !n.is_read).length;

      if (badge) {
        badge.textContent = unreadCount;
        badge.style.display = unreadCount > 0 ? "inline-block" : "none";
      }

      listEl.innerHTML =
        notifications.length === 0
          ? '<li class="dropdown-item text-muted small">Chưa có thông báo mới</li>'
          : notifications
              .map(
                (n) => `
                    <li class="dropdown-item small ${n.is_read ? "text-muted" : "fw-bold bg-light"}"
                        style="white-space: normal; cursor: pointer;"
                        onclick="ProfileModule.markNotificationRead(${n.id})">
                        <div>${n.message || n.content}</div>
                        <span class="text-secondary" style="font-size: 11px;">${n.created_at || ""}</span>
                    </li>
                `,
              )
              .join("");
    } catch (err) {
      console.error("[Notifications] Lỗi:", err);
    }
  }

  async function markNotificationRead(notificationId) {
    try {
      await fetch(`${API_BASE}/notifications/${notificationId}/read`, {
        method: "PATCH",
        headers: getAuthHeaders(),
      });
      fetchAndRenderNotifications();
    } catch (err) {
      console.error("[Notifications] Lỗi đánh dấu đã đọc:", err);
    }
  }

  // 4. FORM ĐÁNH GIÁ SAO (RATING & REVIEW)
  async function submitReview(orderId, sellerId, rating, comment) {
    const res = await fetch(`${API_BASE}/reviews`, {
      method: "POST",
      headers: getAuthHeaders(),
      body: JSON.stringify({
        order_id: orderId,
        seller_id: sellerId,
        rating: Number(rating),
        comment: comment.trim(),
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.message || "Gửi đánh giá thất bại");
    alert("Cảm ơn bạn đã gửi đánh giá!");
    return data;
  }

  // 5. XỬ LÝ GIAO DIỆN CHUYỂN HƯỚNG THANH TOÁN (CHECKOUT REDIRECT)
  async function handleCheckoutRedirect(checkoutPayload) {
    const btnCheckout = document.getElementById("btnConfirmCheckout");
    if (btnCheckout) {
      btnCheckout.disabled = true;
      btnCheckout.textContent = "Đang khởi tạo cổng thanh toán...";
    }

    try {
      const res = await fetch(`${API_BASE}/orders/checkout`, {
        method: "POST",
        headers: getAuthHeaders(),
        body: JSON.stringify(checkoutPayload),
      });
      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.message || "Không thể tạo phiên thanh toán");
      }

      // Nếu backend trả về payment_url (VNPay/MoMo/Stripe) thì chuyển hướng ngay
      if (data.payment_url) {
        window.location.href = data.payment_url;
        return;
      }

      // Nếu thanh toán COD / nội bộ thành công
      alert("Đặt hàng thành công! Đang chuyển sang trang quản lý đơn hàng.");
      window.location.hash = "#orders";
    } catch (err) {
      console.error("[Checkout] Lỗi thanh toán:", err);
      alert(`Lỗi thanh toán: ${err.message}`);
    } finally {
      if (btnCheckout) {
        btnCheckout.disabled = false;
        btnCheckout.textContent = "Thanh toán ngay";
      }
    }
  }

  function init() {
    document
      .getElementById("profileUpdateForm")
      ?.addEventListener("submit", async (e) => {
        e.preventDefault();
        try {
          await updateProfile({
            full_name: document.getElementById("profileFullName")?.value,
            phone: document.getElementById("profilePhone")?.value,
            address: document.getElementById("profileAddress")?.value,
          });
        } catch (err) {
          alert(err.message);
        }
      });

    document
      .getElementById("changePasswordForm")
      ?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const oldPass = document.getElementById("oldPassword")?.value;
        const newPass = document.getElementById("newPassword")?.value;
        try {
          await changePassword(oldPass, newPass);
          e.target.reset();
        } catch (err) {
          alert(err.message);
        }
      });

    document
      .getElementById("reviewForm")
      ?.addEventListener("submit", async (e) => {
        e.preventDefault();
        const orderId = document.getElementById("reviewOrderId")?.value;
        const sellerId = document.getElementById("reviewSellerId")?.value;
        const rating =
          document.querySelector('input[name="rating"]:checked')?.value || 5;
        const comment = document.getElementById("reviewComment")?.value || "";
        try {
          await submitReview(orderId, sellerId, rating, comment);
          e.target.reset();
        } catch (err) {
          alert(err.message);
        }
      });

    fetchAndRenderNotifications();
  }

  return {
    init,
    loadUserProfile,
    updateProfile,
    changePassword,
    toggleWishlist,
    loadWishlist,
    fetchAndRenderNotifications,
    markNotificationRead,
    submitReview,
    handleCheckoutRedirect,
  };
})();

document.addEventListener("DOMContentLoaded", ProfileModule.init);
