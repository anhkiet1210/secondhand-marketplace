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
├── database/
│   └── secondhand_marketplace_db.sql  <-- Tệp khởi tạo cấu trúc & dữ liệu mẫu MySQL
└── code/
    ├── backend/
    │   ├── .env.example               <-- Tệp mẫu cấu hình biến môi trường
    │   ├── app.py                     <-- Mã nguồn Flask REST API
    │   └── requirements.txt           <-- Danh sách thư viện Python cần cài
    └── frontend/
        ├── index.html                 <-- Giao diện chính (SPA)
        └── app.js                     <-- Logic gọi API và xử lý giao diện
```

---

## 3. Bước 1: Thiết lập Cơ sở dữ liệu (Database)

1. Mở phần mềm **MySQL Workbench** và đăng nhập vào kết nối **Local instance MySQL** của bạn.
2. Trên thanh menu góc trên bên trái, chọn **File** ➔ **Open SQL Script...** (hoặc nhấn `Ctrl + Shift + O`).
3. Tìm và mở tệp `database/secondhand_marketplace_db.sql` trong thư mục dự án vừa clone về.
4. Nhấn biểu tượng **tia sét (Execute)** trên thanh công cụ để chạy toàn bộ script.
5. Nhấn nút **Refresh** (biểu tượng mũi tên xoay tròn) ở cột **Schemas** bên trái để kiểm tra: cơ sở dữ liệu **`secondhand_marketplace_db`** cùng **7 bảng** (`USERS`, `CATEGORIES`, `PRODUCTS`, `PRODUCT_IMAGES`, `CART_ITEMS`, `ORDERS`, `ORDER_ITEMS`) đã xuất hiện đầy đủ.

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

# 2. Khóa bí mật tạo JWT Token (có thể giữ nguyên chuỗi mặc định)
JWT_SECRET_KEY=secondhand_marketplace_secret_key_2026

# 3. Cấu hình Cloudinary để upload ảnh thật (Lấy thông tin nhóm trưởng gửi)
CLOUDINARY_CLOUD_NAME=ten_cloud_cua_nhom
CLOUDINARY_API_KEY=api_key_cua_nhom
CLOUDINARY_API_SECRET=api_secret_cua_nhom
```

> **Lưu ý quan trọng:**
> * **`DB_PASSWORD`**: Phải điền đúng mật khẩu tài khoản `root` MySQL mà bạn đã đặt khi cài MySQL Server trên máy mình.
> * **`CLOUDINARY_...`**: Nhập đúng 3 thông số mà trưởng nhóm đã gửi qua nhóm chat để cả nhóm dùng chung kho lưu trữ ảnh.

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
5. Khởi chạy server Back-end:
   ```bash
   python app.py
   ```
   Nếu Terminal hiển thị `Running on http://127.0.0.1:5000` nghĩa là server API và kết nối MySQL đã hoạt động bình thường. **Giữ nguyên cửa sổ Terminal này chạy trong suốt quá trình sử dụng.**

---

## 6. Bước 4: Khởi chạy Front-end

1. Trong VS Code, mở tệp `code/frontend/index.html`.
2. Nhấp chuột phải vào vùng soạn thảo và chọn **Open with Live Server** (hoặc nhấn nút **Go Live** ở góc dưới bên phải VS Code).
3. Trình duyệt sẽ tự động mở trang web tại địa chỉ `http://127.0.0.1:5500/code/frontend/index.html`.

---

## 7. Xử lý một số lỗi thường gặp

* **Lỗi `Access denied for user 'root'@'localhost'` khi chạy `python app.py`:**
  * Sai mật khẩu MySQL trong tệp `code/backend/.env`. Hãy mở lại `.env` và kiểm tra giá trị `DB_PASSWORD` (đảm bảo không thừa dấu cách ở cuối dòng).
* **Lỗi `Unknown database 'secondhand_marketplace_db'`:**
  * Bạn chưa chạy tệp `database/secondhand_marketplace_db.sql` trong MySQL Workbench. Hãy quay lại **Bước 1**.
* **Lỗi khi đăng bán sản phẩm báo `Must supply api_key` hoặc lỗi Cloudinary:**
  * Kiểm tra lại 3 dòng `CLOUDINARY_...` trong tệp `.env` xem đã điền đủ và chính xác chưa, sau đó khởi động lại `python app.py` (`Ctrl + C` rồi chạy lại).
* **Front-end báo lỗi `Failed to fetch`:**
  * Server Flask chưa được bật hoặc đã tắt. Kiểm tra lại Terminal đang chạy `python app.py` ở cổng `5000`.