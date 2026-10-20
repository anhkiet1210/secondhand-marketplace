# Hướng Dẫn Thiết Lập Môi Trường Cloud & Backend

Tài liệu hướng dẫn cấu hình môi trường kết nối Cloud MySQL và Cloudinary cho dự án Secondhand Marketplace.

---

## 1. Yêu cầu hệ thống
- Python 3.10 trở lên
- Trình quản lý gói `pip`
- Git

---

## 2. Thiết lập Dịch vụ Cloud

### 2.1. Cloudinary (Lưu trữ ảnh)
1. Đăng ký tài khoản tại [cloudinary.com](https://cloudinary.com) và vào Dashboard.
2. Lấy 3 thông số: `Cloud Name`, `API Key`, `API Secret`.
3. Cấu hình upload lưu trữ tại thư mục: `secondhand_products`.

### 2.2. Cloud MySQL (Cơ sở dữ liệu đám mây)
- Database: `secondhand_market`
- Cấu hình các bảng dữ liệu chính: `users`, `products`.
- Lấy thông tin kết nối gồm: Host, Port, User, Password.

---

## 3. Cài đặt và Khởi chạy Backend

1. Mở terminal và chuyển vào thư mục backend:
   ```bash
   cd code/backend