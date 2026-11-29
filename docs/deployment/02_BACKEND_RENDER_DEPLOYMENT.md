# Hướng Dẫn Triển Khai Backend Lên Render.com

---

## 1. Cấu hình Web Server (Gunicorn + Gevent WebSocket)

Back-end nằm tại `code/backend/main.py` (khởi tạo đối tượng Flask `app` và Flask-SocketIO `socketio` với `gevent.monkey.patch_all()`). Tệp `code/backend/Procfile` và `code/backend/requirements.txt` đã được cấu hình sẵn để chạy cả HTTP REST API lẫn WebSockets (Socket.IO) trên Linux:

### Nội dung `code/backend/Procfile` / Start Command:
```bash
gunicorn --worker-class geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 --timeout 120 --bind 0.0.0.0:$PORT main:app
```

> **Lưu ý kỹ thuật:**
> - **Bắt buộc giữ `-w 1`** (1 worker) khi chưa dùng Redis Message Queue, vì bản đồ phiên `connected_users` và các phòng Socket.IO (`user_<id>`, `chat_<u1>_<u2>`) trong `app/routes/chat.py` được lưu trong bộ nhớ của tiến trình hiện tại.
> - Sử dụng `gevent` + `gevent-websocket` theo đúng `requirements.txt` (không dùng `eventlet`, không chạy `python main.py` hay `--threads` trên production).

---

## 2. Các bước cấu hình trên Render Dashboard

1. Truy cập [render.com](https://render.com) và đăng nhập bằng tài khoản GitHub chứa repository `secondhand-marketplace`.
2. Nhấn **New +** ➔ Chọn **Web Service**.
3. Chọn repository `secondhand-marketplace` và nhánh triển khai chính của nhóm (ví dụ `main` hoặc `develop`).
4. Thiết lập các thông số:
   - **Name:** `secondhand-marketplace-api`
   - **Root Directory:** `code/backend`
   - **Runtime:** `Python 3`
   - **Region:** `Singapore (Southeast Asia)`
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:**
     ```bash
     gunicorn --worker-class geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 --timeout 120 --bind 0.0.0.0:$PORT main:app
     ```
   - **Plan:** `Free`

---

## 3. Cấu hình biến môi trường (Environment Variables)

Tại mục **Environment** trên Render, khai báo đầy đủ các biến sau (không cần tự đặt biến `PORT` vì Render tự động cấp `$PORT` lúc khởi chạy):

| Tên biến | Bắt buộc | Giá trị mẫu / Khuyến nghị | Mục đích |
| :--- | :---: | :--- | :--- |
| `DB_HOST` | Có | `mysql-xxxx.aivencloud.com` | Địa chỉ Cloud MySQL |
| `DB_PORT` | Có | `12345` | Cổng kết nối Cloud MySQL |
| `DB_USER` | Có | `avnadmin` | Tài khoản CSDL |
| `DB_PASSWORD` | Có | `********` | Mật khẩu CSDL |
| `DB_NAME` | Có | `secondhand_marketplace_db` | Tên Database |
| `JWT_SECRET` | Có | `<chuỗi ngẫu nhiên mạnh >= 32 ký tự>` | Khóa bí mật ký và xác thực JWT |
| `PAYMENT_WEBHOOK_SECRET` | Có | `<chuỗi bí mật HMAC>` | Khóa xác thực chữ ký HMAC-SHA256 cho `/api/payment/webhook` (thiếu sẽ luôn trả `401`) |
| `CLOUDINARY_CLOUD_NAME` | Có | `ten_cloud_cua_nhom` | Tên Cloudinary lưu ảnh sản phẩm |
| `CLOUDINARY_API_KEY` | Có | `api_key_cua_nhom` | API Key Cloudinary |
| `CLOUDINARY_API_SECRET` | Có | `api_secret_cua_nhom` | API Secret Cloudinary |
| `VIETQR_BANK_ID` | Có | `MB` | Mã ngân hàng VietQR (thiếu sẽ khiến `/api/payment/create-qr` trả `500`) |
| `VIETQR_ACCOUNT_NO` | Có | `0123456789` | Số tài khoản nhận thanh toán VietQR |
| `VIETQR_ACCOUNT_NAME` | Không | `NGUYEN VAN A` | Tên chủ tài khoản hiển thị trên QR |
| `SOCKETIO_ASYNC_MODE` | Khuyến nghị | `gevent` | Chế độ bất đồng bộ cho Flask-SocketIO |
| `ALLOW_PAYMENT_SIMULATION` | Khuyến nghị | `false` *(bật `true` khi demo)* | Bật/tắt API giả lập thanh toán cho người dùng thường |
| `AUTO_APPROVE_PRODUCTS` | Khuyến nghị | `false` *(hoặc `true`)* | `false`: tin đăng mới ở trạng thái `pending` chờ admin duyệt |
| `FLASK_DEBUG` | Khuyến nghị | `false` | Tắt chế độ debug để tránh lộ chi tiết lỗi nội bộ |
| `DB_POOL_MIN` | Tùy chọn | `2` | Số kết nối tối thiểu giữ sẵn trong Pool |
| `DB_POOL_MAX_CACHED` | Tùy chọn | `10` | Số kết nối rảnh tối đa trong Pool |
| `DB_POOL_MAX_CONN` | Tùy chọn | `15` *(hoặc `30`)* | Giới hạn kết nối đồng thời (chỉnh thấp hơn giới hạn gói Cloud DB Free Tier) |

---

## 4. Kiểm tra sức khỏe Server sau khi Deploy

Sau khi Render báo trạng thái **Live**, kiểm tra lần lượt các endpoint sau:

1. **API sống:** `GET https://secondhand-marketplace-api.onrender.com/`
   - Mong đợi: `200 OK` kèm `"Secondhand Marketplace API đang hoạt động!"`.
2. **Kết nối Cloud Database:** `GET https://secondhand-marketplace-api.onrender.com/api/test-db`
   - Mong đợi: `200 OK` kèm `"status": "success"`.
3. **Truy vấn dữ liệu bảng:** `GET https://secondhand-marketplace-api.onrender.com/api/categories`
   - Mong đợi: `200 OK` kèm danh sách JSON danh mục sản phẩm.