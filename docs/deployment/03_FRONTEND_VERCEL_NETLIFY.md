# Hướng Dẫn Triển Khai Frontend Lên Vercel & Netlify
**Người phụ trách:** Thành viên 6 (DevOps, Cloud & Extra APIs)

---

## 1. Chuẩn bị tệp cấu hình URL API động
Trước khi deploy, cập nhật biến `API_BASE` trong `code/frontend/app.js` để tự động chuyển giữa môi trường Localhost và Cloud:
```javascript
const IS_PRODUCTION = window.location.hostname !== '127.0.0.1' && window.location.hostname !== 'localhost';
const API_BASE = IS_PRODUCTION 
    ? 'https://secondhand-marketplace-api.onrender.com/api' 
    : 'http://127.0.0.1:5000/api';
```

---

## 2. Triển khai lên Vercel
1. Đăng nhập [vercel.com](https://vercel.com) bằng tài khoản GitHub.
2. Chọn **Add New Project** ➔ Chọn repository `secondhand-marketplace`.
3. Cấu hình cài đặt dự án:
   - **Framework Preset:** `Other`
   - **Root Directory:** Click Edit và chọn `code/frontend`.
   - **Build Command:** Để trống.
   - **Output Directory:** Để trống (sử dụng thư mục gốc `code/frontend`).
4. Nhấn **Deploy**.
5. Sau khi hoàn thành, Vercel sẽ cấp domain public dạng `https://secondhand-marketplace-fe.vercel.app`.

---

## 3. Triển khai lên Netlify
1. Đăng nhập [netlify.com](https://netlify.com).
2. Nhấn **Add new site** ➔ **Import an existing project** ➔ Chọn GitHub repo `secondhand-marketplace`.
3. Cấu hình triển khai:
   - **Base directory:** `code/frontend`
   - **Publish directory:** `code/frontend`
4. Nhấn **Deploy Site**.
5. Netlify cung cấp domain miễn phí có SSL tự động: `https://secondhand-marketplace.netlify.app`.

---

## 4. Xử lý CORS và Domain Mapping
Đảm bảo Back-end Flask cho phép tên miền Frontend truy cập:
- Đã cấu hình `CORS(app, resources={r"/api/*": {"origins": "*"}}, supports_credentials=True)` trong `code/backend/app.py`.
- Cho phép trình duyệt gọi API mà không bị chặn chính sách bảo mật Cross-Origin Resource Sharing.
