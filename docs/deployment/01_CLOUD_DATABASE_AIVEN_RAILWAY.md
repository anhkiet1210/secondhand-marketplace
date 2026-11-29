# Hướng Dẫn Triển Khai Cloud Database (Aiven / Railway)

---

## 1. Mục tiêu

Thiết lập cơ sở dữ liệu **MySQL 8.0+** trên môi trường đám mây (Cloud Database) có độ sẵn sàng cao để phục vụ Back-end Flask triển khai trên Render, đồng thời khởi tạo đầy đủ bảng cơ sở, bảng tính năng bổ sung (`MESSAGES`, `PAYMENTS`) và các chỉ mục tối ưu.

---

## 2. Phương án 1: Triển khai trên Aiven for MySQL (Khuyên dùng)

1. Đăng ký tài khoản tại [aiven.io](https://aiven.io).
2. Tạo Service mới:
   - **Service type:** `MySQL` (phiên bản 8.0 trở lên).
   - **Cloud provider:** `Google Cloud Platform` hoặc `AWS` (chọn khu vực Singapore `asia-southeast1` để độ trễ thấp về Việt Nam).
   - **Plan:** `Free Tier` hoặc `Startup`.
3. Lấy thông tin kết nối từ mục **Service Overview**:
   - **Host:** `mysql-xxxx.aivencloud.com`
   - **Port:** Cổng động của Aiven (ví dụ `12345`)
   - **User:** `avnadmin`
   - **Password:** Mật khẩu được Aiven cấp
   - **Database:** `defaultdb` (hoặc tạo mới cơ sở dữ liệu `secondhand_marketplace_db`)
4. **Lưu ý về SSL:** Aiven thường yêu cầu kết nối SSL (`ca.pem`). Hiện tại `code/backend/app/database.py` dùng `PyMySQL` mặc định chưa khai báo tham số `ssl`. Nếu dịch vụ Aiven bắt buộc xác thực chứng chỉ SSL, cần tải tệp `ca.pem` và truyền thêm tham số `ssl={"ca": "<duong_dan_ca.pem>"}` (hoặc cấu hình biến môi trường SSL tương ứng) vào `PooledDB` trong `code/backend/app/database.py`.

---

## 3. Phương án 2: Triển khai trên Railway.app

1. Truy cập [railway.app](https://railway.app) và đăng nhập bằng GitHub.
2. Nhấn **New Project** ➔ Chọn **Provision MySQL**.
3. Trong tab **Variables** của MySQL service, sao chép thông tin và ánh xạ sang biến môi trường của Back-end (`code/backend/.env` hoặc Render Environment Variables):

| Biến trên Railway | Biến dùng trong Back-end |
| :--- | :--- |
| `MYSQLHOST` | `DB_HOST` |
| `MYSQLPORT` | `DB_PORT` |
| `MYSQLUSER` | `DB_USER` |
| `MYSQLPASSWORD` | `DB_PASSWORD` |
| `MYSQLDATABASE` | `DB_NAME` |

---

## 4. Khởi tạo Schema & Chạy Migration

Thực hiện theo đúng 2 bước sau (chỉ chạy bước 1 một lần duy nhất vì `secondhand_marketplace_db.sql` có lệnh `DROP TABLE IF EXISTS`):

### Bước 1: Import 7 bảng cơ sở
```bash
mysql -h <DB_HOST> -P <DB_PORT> -u <DB_USER> -p <DB_NAME> < database/secondhand_marketplace_db.sql
```

### Bước 2: Chạy Migration bằng Python (`migrate_tv6.py`)
Sau khi đã điền thông tin kết nối Cloud DB vào `code/backend/.env`, chạy từ thư mục `code/backend`:
```bash
cd code/backend
python ../../database/migrate_tv6.py
```

Script `migrate_tv6.py` an toàn khi chạy nhiều lần (idempotent) và sẽ tự động:
- Thêm cột `PRODUCT_IMAGES.public_id` (lưu định danh ảnh Cloudinary).
- Thêm cột `ORDERS.note` (ghi chú đơn hàng của người mua).
- Bỏ ràng buộc `UNIQUE` trên `ORDER_ITEMS.product_id` và thay bằng index thường `idx_order_items_product` để sản phẩm đã hủy đơn có thể được đặt mua lại.
- Tạo bảng `MESSAGES` (Chat realtime) và bảng `PAYMENTS` (VietQR & Webhook).
- Tạo đầy đủ các index tối ưu hiệu năng cho MySQL 8.

> **Cảnh báo:** Không chạy tệp `database/optimize_and_extra_features.sql` trên MySQL 8 (Aiven / Railway), vì tệp này sử dụng cú pháp `ADD COLUMN IF NOT EXISTS` / `CREATE INDEX IF NOT EXISTS` chỉ tương thích với MariaDB và chưa bao gồm cập nhật `ORDERS.note` cũng như bỏ `UNIQUE` của `ORDER_ITEMS.product_id`.

---

## 5. Xác thực kết nối

1. Kiểm tra trực tiếp bằng script sao lưu / kiểm tra kết nối:
   ```bash
   python database/backup_db.py
   ```
2. Sau khi triển khai Back-end, gọi endpoint kiểm tra kết nối DB từ server:
   - `GET https://<backend-domain>/api/test-db`
   - Kết quả mong đợi: `200 OK` kèm `"status": "success"`.