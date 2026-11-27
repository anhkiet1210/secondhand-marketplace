# Hướng Dẫn Triển Khai Backend Lên Render.com
**Người phụ trách:** Thành viên 6 (DevOps, Cloud & Extra APIs)

---

## 1. Chuẩn bị tệp cấu hình Web Server
Để Flask chạy ổn định trên môi trường Linux của Render và hỗ trợ cả HTTP REST API lẫn WebSockets (Socket.IO), tạo tệp `Procfile` và cấu hình lệnh khởi chạy với Gunicorn:

### Lệnh chạy (Start Command):
```bash
gunicorn --worker-class eventlet -w 1 --bind 0.0.0.0:$PORT app:app
```
*(Hoặc chạy trực tiếp qua python: `python app.py` nếu cấu hình Web Service với `allow_unsafe_werkzeug=True`).*

---

## 2. Các bước cấu hình trên Render Dashboard
1. Truy cập [render.com](https://render.com) và đăng nhập bằng tài khoản GitHub chứa repository `secondhand-marketplace`.
2. Nhấn nút **New +** ➔ Chọn **Web Service**.
3. Chọn Repository `secondhand-marketplace`, chọn nhánh `feature/cloud-deployment-extras` hoặc `develop`.
4. Cấu hình các thông số cơ bản:
   - **Name:** `secondhand-marketplace-api`
   - **Root Directory:** `code/backend`
   - **Environment:** `Python 3`
   - **Region:** `Singapore (Southeast Asia)`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `python app.py` (hoặc `gunicorn -w 1 --threads 8 -b 0.0.0.0:$PORT app:app`)
   - **Plan:** `Free`

---

## 3. Cấu hình biến môi trường (Environment Variables)
Tại mục **Environment Variables** trên Render, thêm đầy đủ các biến sau:
| Tên biến | Giá trị mẫu | Mục đích |
| :--- | :--- | :--- |
| `DB_HOST` | `mysql-xxxx.aivencloud.com` | Địa chỉ Cloud MySQL |
| `DB_PORT` | `12345` | Cổng kết nối Cloud MySQL |
| `DB_USER` | `avnadmin` | Tài khoản quản trị DB |
| `DB_PASSWORD` | `********` | Mật khẩu DB |
| `DB_NAME` | `secondhand_marketplace_db` | Tên Database |
| `JWT_SECRET` | `secondhand_marketplace_secret_key_2026` | Khóa bí mật JWT |
| `CLOUDINARY_CLOUD_NAME` | `ten_cloud_cua_nhom` | Tên Cloudinary |
| `CLOUDINARY_API_KEY` | `api_key_cua_nhom` | API Key Cloudinary |
| `CLOUDINARY_API_SECRET` | `api_secret_cua_nhom` | API Secret Cloudinary |
| `PORT` | `5000` | Cổng ứng dụng (Render tự map) |

---

## 4. Kiểm tra sức khỏe Server sau khi Deploy
- Endpoint kiểm tra: `https://secondhand-marketplace-api.onrender.com/api/categories`
- Kết quả mong đợi: Mã trạng thái `200 OK` kèm danh sách JSON danh mục sản phẩm.
