# Hướng Dẫn Cài Đặt & Chạy Dự Án

Tài liệu này hướng dẫn các thành viên trong nhóm cách thiết lập cơ sở dữ liệu **MySQL**, cấu hình biến môi trường **`.env`** và khởi chạy hệ thống **Front-end / Back-end** trên máy cá nhân sau khi `git clone` từ GitHub.

---

## 1. Yêu cầu cài đặt sẵn trên máy
Trước khi bắt đầu, hãy đảm bảo máy tính của bạn đã cài đặt:
* **Python 3.10+** (khi cài trên Windows nhớ tích chọn *Add Python to PATH*).
* **MySQL Server 8.0+** và **MySQL Workbench**.
* **Visual Studio Code** (cài thêm extension **Live Server**).

---

## 2. Cấu trúc thư mục dự án
Sau khi `git clone`, cấu trúc thư mục của dự án sẽ như sau:

```text
secondhand-marketplace/
├── .gitignore
├── README.md                          <-- Tệp hướng dẫn này
├── docs/                              <-- SRS, quy trình Git, hướng dẫn triển khai
├── database/
│   ├── secondhand_marketplace_db.sql  <-- Tạo 7 bảng cơ sở (có lệnh DROP TABLE, chỉ chạy lần đầu)
│   ├── migrate_tv6.py                 <-- Bổ sung bảng MESSAGES, PAYMENTS, cột public_id, ORDERS.note, bỏ UNIQUE của ORDER_ITEMS.product_id và index
│   ├── seed_sample_products.py        <-- Nạp sản phẩm mẫu
│   └── backup_db.py                   <-- Sao lưu cơ sở dữ liệu
├── code/
│   ├── backend/
│   │   ├── main.py                    <-- Điểm khởi chạy Flask REST API + Socket.IO
│   │   ├── app/                       <-- config, database (connection pool), routes (chat, payment), services
│   │   ├── tests/                     <-- Bộ kiểm thử pytest
│   │   ├── .env.example               <-- Tệp mẫu cấu hình biến môi trường
│   │   └── requirements.txt           <-- Danh sách thư viện Python cần cài
│   └── frontend/
│       ├── index.html                 <-- Giao diện chính (SPA)
│       ├── partials/                  <-- Các khối HTML (navbar, modal, ...)
│       ├── css/                       <-- Stylesheet theo thành phần
│       └── js/                        <-- Logic (modules, services, utils)
└── scripts/
    └── create_admin.py                <-- Tạo mới hoặc nâng quyền tài khoản Admin        
```

---

## 3. Bước 1: Thiết lập Cơ sở dữ liệu (Database)

1. Mở phần mềm **MySQL Workbench** và đăng nhập vào kết nối **Local instance MySQL** của bạn.
2. Trên thanh menu góc trên bên trái, chọn **File** ➔ **Open SQL Script...** (hoặc nhấn `Ctrl + Shift + O`).
3. Tìm và mở tệp `database/secondhand_marketplace_db.sql` trong thư mục dự án vừa clone về.
4. Nhấn biểu tượng **tia sét (Execute)** trên thanh công cụ để chạy toàn bộ script.
5. Nhấn nút **Refresh** (biểu tượng mũi tên xoay tròn) ở cột **Schemas** bên trái để kiểm tra: cơ sở dữ liệu **`secondhand_marketplace_db`** cùng **7 bảng** (`USERS`, `CATEGORIES`, `PRODUCTS`, `PRODUCT_IMAGES`, `CART_ITEMS`, `ORDERS`, `ORDER_ITEMS`) đã xuất hiện đầy đủ.

> **Cảnh báo:** tệp SQL này bắt đầu bằng `DROP TABLE IF EXISTS ...` nên chạy lại sẽ **xóa toàn bộ dữ liệu**. Chỉ chạy một lần khi khởi tạo. Các bảng `MESSAGES`, `PAYMENTS` (chat, thanh toán) và cột `PRODUCT_IMAGES.public_id` chưa có ở bước này, sẽ được tạo bởi migration ở **Bước 3**.

---

## 4. Bước 2: Tạo và cấu hình tệp `.env`

Vì lý do bảo mật, tệp `.env` thật không được đẩy lên GitHub. Mỗi thành viên cần tự tạo tệp này theo các bước sau:

1. Mở thư mục `code/backend/`.
2. Tạo một bản sao của tệp `.env.example` và đổi tên thành **`.env`** (lưu ý có dấu chấm ở đầu và không có đuôi `.txt`).
   * *Cách tạo nhanh bằng Terminal trong `code/backend`:*
     * **Windows (CMD):** `copy .env.example .env`
     * **macOS / Linux / Git Bash:** `cp .env.example .env`
3. Mở tệp `code/backend/.env` bằng VS Code và điền đầy đủ các thông số:

```env
# 1. Cấu hình kết nối MySQL trên máy cá nhân của bạn
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=nhap_mat_khau_mysql_cua_ban
DB_NAME=secondhand_marketplace_db

# 2. Bảo mật JWT & Webhook thanh toán
#    Tên biến chuẩn là JWT_SECRET (JWT_SECRET_KEY cũ vẫn được chấp nhận)
JWT_SECRET=secondhand_marketplace_secret_key_2026
PAYMENT_WEBHOOK_SECRET=replace_with_webhook_hmac_secret

# 3. Cấu hình Cloudinary để upload ảnh thật (Lấy thông tin nhóm trưởng gửi)
CLOUDINARY_CLOUD_NAME=ten_cloud_cua_nhom
CLOUDINARY_API_KEY=api_key_cua_nhom
CLOUDINARY_API_SECRET=api_secret_cua_nhom

# 4. Cấu hình tài khoản nhận tiền VietQR (bắt buộc cho API tạo mã QR)
VIETQR_BANK_ID=MB
VIETQR_ACCOUNT_NO=0123456789
VIETQR_ACCOUNT_NAME=NGUYEN VAN A

# 5. Tùy chọn vận hành & tính năng
FLASK_DEBUG=true
PORT=5000
ALLOW_PAYMENT_SIMULATION=true
AUTO_APPROVE_PRODUCTS=false
SOCKETIO_ASYNC_MODE=gevent
```

---

## 5. Bước 3: Cài đặt thư viện & Chạy Back-end (Flask)

1. Mở Terminal trong VS Code (`Ctrl + ~`) và di chuyển vào thư mục `code/backend`:
   ```bash
   cd code/backend
   ```
2. Tạo môi trường ảo `venv`:
   ```bash
   python -m venv venv
   ```
3. Kích hoạt môi trường ảo:
   * **Trên Windows (PowerShell / CMD):**
     ```bash
     venv\Scripts\activate
     ```
   * **Trên macOS / Linux:**
     ```bash
     source venv/bin/activate
     ```
   *(Khi thấy chữ `(venv)` xuất hiện ở đầu dòng lệnh là kích hoạt thành công).*

4. Cài đặt toàn bộ thư viện từ `requirements.txt`:
   ```bash
   pip install -r requirements.txt
   ```
5. Chạy migration để tạo thêm bảng `MESSAGES`, `PAYMENTS`, cột `PRODUCT_IMAGES.public_id`, cột `ORDERS.note` (ghi chú đơn hàng), bỏ ràng buộc `UNIQUE` của `ORDER_ITEMS.product_id` (nếu không, sản phẩm đã từng bị hủy đơn sẽ không thể đặt mua lại) và các index (**bắt buộc**, nếu bỏ qua thì chat, thanh toán, đặt hàng và đăng bán sản phẩm có thể lỗi). **Ai đã có database từ trước cũng cần chạy lại lệnh này** để nhận các thay đổi mới. Cần đã điền `.env` ở Bước 2; lệnh an toàn khi chạy nhiều lần:
   ```bash
   python ../../database/migrate_tv6.py
   ```
   *(Không chạy `optimize_and_extra_features.sql` trên MySQL 8: tệp đó dùng cú pháp `IF NOT EXISTS` của MariaDB.)*

6. *(Tùy chọn)* Tạo tài khoản Quản trị viên (Admin) để dùng các API duyệt tin (`GET/PATCH /api/admin/products`) hoặc hủy/hoàn tiền đơn hàng đã thanh toán:
   ```bash
   python ../../scripts/create_admin.py
   
7. Khởi chạy server Back-end:
   ```bash
   python main.py
   ```
   Nếu Terminal hiển thị `Running on http://127.0.0.1:5000` nghĩa là server API và kết nối MySQL đã hoạt động bình thường. **Giữ nguyên cửa sổ Terminal này chạy trong suốt quá trình sử dụng.**

---

## 6. Bước 4: Khởi chạy Front-end

1. Trong VS Code, mở tệp `code/frontend/index.html`.
2. Nhấp chuột phải vào vùng soạn thảo và chọn **Open with Live Server** (hoặc nhấn nút **Go Live** ở góc dưới bên phải VS Code).
3. Trình duyệt sẽ tự động mở trang web tại địa chỉ `http://127.0.0.1:5500/code/frontend/index.html`.

---

## 7. Xử lý một số lỗi thường gặp

* **Lỗi `Access denied for user 'root'@'localhost'` khi chạy `python main.py`:**
  * Sai mật khẩu MySQL trong tệp `code/backend/.env`. Hãy mở lại `.env` và kiểm tra giá trị `DB_PASSWORD` (đảm bảo không thừa dấu cách ở cuối dòng).
* **Lỗi `Unknown database 'secondhand_marketplace_db'`:**
  * Bạn chưa chạy tệp `database/secondhand_marketplace_db.sql` trong MySQL Workbench. Hãy quay lại **Bước 1**.
* **Lỗi khi đăng bán sản phẩm báo `Must supply api_key` hoặc lỗi Cloudinary:**
  * Kiểm tra lại 3 dòng `CLOUDINARY_...` trong tệp `.env` xem đã điền đủ và chính xác chưa, sau đó khởi động lại `python main.py` (`Ctrl + C` rồi chạy lại).
* **Front-end báo lỗi `Failed to fetch`:**
  * Server Flask chưa được bật hoặc đã tắt. Kiểm tra lại Terminal đang chạy `python main.py` ở cổng `5000`.
* **Đăng nhập báo `Thiếu cấu hình JWT_SECRET`:**
  * Trong `code/backend/.env` chưa có `JWT_SECRET` (hoặc `JWT_SECRET_KEY`). Thêm dòng `JWT_SECRET=...` rồi khởi động lại server.
* **Tạo mã VietQR báo lỗi `500` (thiếu cấu hình `VIETQR`):**
  * Kiểm tra đã khai báo đủ `VIETQR_BANK_ID`, `VIETQR_ACCOUNT_NO`, `VIETQR_ACCOUNT_NAME` trong `code/backend/.env` rồi khởi động lại server.
* **Webhook thanh toán luôn trả `401`:**
  * Chưa cấu hình `PAYMENT_WEBHOOK_SECRET` trong `.env` hoặc chữ ký HMAC trong header `X-Webhook-Signature` / trường `secure_hash` không khớp.
* **Lỗi `Table '...messages' doesn't exist`, `Table '...payments' doesn't exist`, `Unknown column 'public_id'` hoặc `Unknown column 'note'`:**
  * Chưa chạy (hoặc chưa chạy lại) migration. Thực hiện `python ../../database/migrate_tv6.py` trong `code/backend` (xem **Bước 3**).

---

## 8. Chạy kiểm thử (pytest)

Trong `code/backend` (đã kích hoạt `venv`):

```bash
pytest
```

* `tests/test_auth.py`, `tests/test_products.py`, `tests/test_payment.py`, `tests/test_chat.py` chạy offline (giả lập DB), không cần MySQL hay server.
* `tests/test_tv6_features.py` là kiểm thử tích hợp: cần bật server (`python main.py`) và đã chạy migration. Nếu server chưa chạy, các test này tự động bị bỏ qua (skip).