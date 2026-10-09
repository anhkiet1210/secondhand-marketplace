# Tài liệu Đặc tả Yêu cầu (SRS) - Dự án Ứng dụng Mua Bán Đồ Cũ

## 1. Tổng quan dự án
- **Tên dự án:** Nền tảng trung gian kết nối người mua và người bán đồ cũ.  
- **Mục tiêu:** Giúp sinh viên/người dùng thanh lý đồ dùng không còn nhu cầu (sách, thiết bị điện tử, quần áo) một cách nhanh chóng và an toàn.
- **Tech Stack:** HTML/CSS/JS (Bootstrap) + Python (Flask) + MySQL.

## 2. Các vai trò
1. **Khách vãng lai (Guest):** Có thể xem danh sách sản phẩm, tìm kiếm, nhưng không thể mua hoặc bán.
2. **Người dùng (User):** Cần đăng nhập để đăng bán đồ cũ, nhắn tin/bình luận, thêm đồ vào giỏ hàng và đặt mua.
3. **Quản trị viên (Admin):** Có quyền duyệt/xóa bài đăng vi phạm, khóa tài khoản lừa đảo, quản lý danh mục sản phẩm.

## 3. Yêu cầu chức năng

### 3.1. Phân hệ tài khoản
- `F-AUTH-01`: Đăng ký tài khoản (Email, Password, Họ tên, SĐT).
- `F-AUTH-02`: Đăng nhập/Đăng xuất (Sử dụng JWT).
- `F-AUTH-03`: Xem và chỉnh sửa thông tin cá nhân (Profile).

### 3.2. Phân hệ sản phẩm
- `F-PROD-01`: Đăng bán mặt hàng (Tên, Giá, Mô tả, Tình trạng, Upload tối đa 3 ảnh).
- `F-PROD-02`: Hiển thị danh sách đồ cũ ở trang chủ theo phân trang (Pagination).
- `F-PROD-03`: Tìm kiếm sản phẩm theo từ khóa (Tên).
- `F-PROD-04`: Lọc sản phẩm theo danh mục và khoảng giá.
- `F-PROD-05`: Xem chi tiết sản phẩm.

### 3.3. Phân hệ giao dịch
- `F-CART-01`: Thêm sản phẩm vào giỏ hàng.
- `F-CART-02`: Xem giỏ hàng, xóa sản phẩm khỏi giỏ.
- `F-ORD-01`: Tiến hành đặt hàng (Checkout).
- `F-ORD-02`: Xem lịch sử đơn hàng đã đặt.

## 4. Yêu cầu phi chức năng
- **Bảo mật:** Mật khẩu phải được băm (hash) bằng `bcrypt` trước khi lưu vào DB. Hệ thống API phải chặn CORS đối với các domain không hợp lệ.
- **Hiệu năng:** Tải trang chủ hiển thị 20 sản phẩm đầu tiên dưới 2 giây.
- **Tương thích:** Giao diện hiển thị tốt trên Desktop và thiết bị di động (Responsive với Bootstrap 5).