# Hướng Dẫn Triển Khai Frontend Lên Vercel & Netlify

---

## 1. Cấu trúc Frontend & Cấu hình URL API / Socket.IO động

Frontend được tổ chức theo dạng SPA mô-đun ES Modules trong thư mục `code/frontend/` (`index.html`, `partials/`, `css/`, `js/config.js`, `js/main.js`, `js/services/api.js`, `js/services/socket.js`, `js/modules/`).

Trước khi deploy, kiểm tra và cập nhật URL Back-end trong `code/frontend/js/config.js` để tự động chuyển đổi cả **REST API** lẫn **Socket.IO** giữa môi trường Localhost và Production:

```javascript
const IS_LOCAL =
  window.location.hostname === '127.0.0.1' ||
  window.location.hostname === 'localhost';

export const BACKEND_ORIGIN = IS_LOCAL
  ? 'http://127.0.0.1:5000'
  : 'https://secondhand-marketplace-api.onrender.com';

export const API_BASE = `${BACKEND_ORIGIN}/api`;
export const SOCKET_URL = BACKEND_ORIGIN;
```

> **Lưu ý:**
> - `js/services/api.js` gọi các REST endpoint dựa trên `API_BASE`.
> - `js/services/socket.js` khởi tạo kết nối WebSocket (`io(SOCKET_URL, { auth: { token } })`) dựa trên gốc domain Back-end (không có hậu tố `/api`) để nhận sự kiện chat thời gian thực và `payment_success`.

---

## 2. Triển khai lên Vercel

1. Đăng nhập [vercel.com](https://vercel.com) bằng tài khoản GitHub.
2. Chọn **Add New Project** ➔ Chọn repository `secondhand-marketplace`.
3. Cấu hình cài đặt dự án:
   - **Framework Preset:** `Other`
   - **Root Directory:** Nhấn **Edit** và chọn `code/frontend`.
   - **Build Command:** Để trống (dự án thuần HTML/CSS/ES Modules).
   - **Output Directory:** Để trống.
4. Nhấn **Deploy**.
5. Sau khi hoàn tất, Vercel cấp tên miền HTTPS (ví dụ `https://secondhand-marketplace-fe.vercel.app`).

---

## 3. Triển khai lên Netlify

1. Đăng nhập [netlify.com](https://netlify.com).
2. Nhấn **Add new site** ➔ **Import an existing project** ➔ Chọn GitHub repo `secondhand-marketplace`.
3. Cấu hình triển khai:
   - **Base directory:** `code/frontend`
   - **Publish directory:** `code/frontend`
   - **Build command:** Để trống.
4. Nhấn **Deploy Site**.
5. Netlify tự động cấp tên miền có chứng chỉ SSL (ví dụ `https://secondhand-marketplace.netlify.app`).

---

## 4. Cấu hình CORS & WebSocket giữa Frontend và Backend

Trong `code/backend/main.py`, Back-end hiện đã cấu hình CORS cho cả REST API và Socket.IO (Frontend xác thực bằng Header `Authorization: Bearer <token>` và `auth.token`, không dùng Cookie chéo miền):

```python
CORS(app)

socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode=ASYNC_MODE,
    ping_timeout=60,
    ping_interval=25
)
```

> **Khuyến nghị bảo mật khi lên Production:**
> - Không kết hợp `origins="*"` cùng `supports_credentials=True` (trình duyệt sẽ chặn theo chuẩn CORS).
> - Khi đã cố định tên miền Vercel/Netlify, nên giới hạn danh sách origin được phép (ví dụ qua biến môi trường `CORS_ORIGINS="https://secondhand-marketplace-fe.vercel.app,http://127.0.0.1:5500"`) cho cả `CORS(app, ...)` và `SocketIO(..., cors_allowed_origins=...)`.