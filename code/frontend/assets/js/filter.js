const FilterModule = (() => {
  const API_BASE = "http://127.0.0.1:5000/api";

  function getFilterParams() {
    const keyword = document.getElementById("searchInput")?.value.trim() || "";
    const categoryId = document.getElementById("filterCategory")?.value || "";
    const minPrice = document.getElementById("filterMinPrice")?.value || "";
    const maxPrice = document.getElementById("filterMaxPrice")?.value || "";
    const condition = document.getElementById("filterCondition")?.value || "";
    const location =
      document.getElementById("filterLocation")?.value.trim() || "";
    const sortBy = document.getElementById("sortSelect")?.value || "newest";

    const params = new URLSearchParams();
    if (keyword) params.append("q", keyword);
    if (categoryId) params.append("category_id", categoryId);
    if (minPrice) params.append("min_price", minPrice);
    if (maxPrice) params.append("max_price", maxPrice);
    if (condition) params.append("condition_status", condition);
    if (location) params.append("location", location);
    if (sortBy) params.append("sort", sortBy);

    return params.toString();
  }

  async function applyFilters() {
    const queryString = getFilterParams();
    const container =
      document.getElementById("productList") ||
      document.getElementById("productsContainer");
    if (!container) return;

    container.innerHTML =
      '<div class="text-center py-4">Đang lọc sản phẩm...</div>';

    try {
      const response = await fetch(`${API_BASE}/products?${queryString}`);
      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.message || "Không thể tải danh sách sản phẩm");
      }

      const products = result.data || result.products || result;
      renderFilteredProducts(products, container);
    } catch (error) {
      console.error("[FilterModule] Lỗi lọc sản phẩm:", error);
      container.innerHTML = `<div class="alert alert-danger">Lỗi tải dữ liệu: ${error.message}</div>`;
    }
  }

  function renderFilteredProducts(products, container) {
    if (!Array.isArray(products) || products.length === 0) {
      container.innerHTML =
        '<p class="text-muted text-center py-4">Không tìm thấy sản phẩm phù hợp với tiêu chí lọc.</p>';
      return;
    }

    container.innerHTML = products
      .map((item) => {
        const priceFormatted =
          Number(item.price || 0).toLocaleString("vi-VN") + " đ";
        const imgUrl =
          item.image_url ||
          item.thumbnail ||
          "https://via.placeholder.com/300x200?text=No+Image";
        const isLiked = item.is_wishlisted ? "active text-danger" : "";

        return `
                <div class="col-md-4 col-lg-3 mb-4">
                    <div class="card h-100 shadow-sm product-card" data-id="${item.id}">
                        <div class="position-relative">
                            <img src="${imgUrl}" class="card-img-top" alt="${item.title}" style="height: 180px; object-fit: cover;">
                            <button type="button"
                                class="btn btn-light btn-sm position-absolute top-0 end-0 m-2 rounded-circle btn-wishlist ${isLiked}"
                                onclick="ProfileModule.toggleWishlist(${item.id}, this)"
                                title="Thêm vào yêu thích">
                                ♥
                            </button>
                        </div>
                        <div class="card-body d-flex flex-column">
                            <h6 class="card-title text-truncate" title="${item.title}">${item.title}</h6>
                            <p class="text-danger fw-bold mb-1">${priceFormatted}</p>
                            <small class="text-muted mb-2">
                                Tình trạng: ${item.condition_status || "Đã qua sử dụng"} 
                                ${item.location ? `• ${item.location}` : ""}
                            </small>
                            <div class="mt-auto d-flex gap-2">
                                <button class="btn btn-warning btn-sm flex-grow-1" onclick="viewProductDetail(${item.id})">Xem chi tiết</button>
                                <button class="btn btn-outline-secondary btn-sm" onclick="ChatModule.openChatWithSeller(${item.seller_id}, '${item.title.replace(/'/g, "\\'")}')">Chat</button>
                            </div>
                        </div>
                    </div>
                </div>
            `;
      })
      .join("");
  }

  function resetFilters() {
    [
      "searchInput",
      "filterCategory",
      "filterMinPrice",
      "filterMaxPrice",
      "filterCondition",
      "filterLocation",
    ].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.value = "";
    });
    applyFilters();
  }

  function init() {
    const filterForm = document.getElementById("advancedFilterForm");
    if (filterForm) {
      filterForm.addEventListener("submit", (e) => {
        e.preventDefault();
        applyFilters();
      });
    }
    document
      .getElementById("btnApplyFilter")
      ?.addEventListener("click", applyFilters);
    document
      .getElementById("btnResetFilter")
      ?.addEventListener("click", resetFilters);
  }

  return { init, applyFilters, resetFilters };
})();

document.addEventListener("DOMContentLoaded", FilterModule.init);
