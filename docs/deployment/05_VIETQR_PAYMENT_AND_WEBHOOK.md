# Tích Hợp Cổng Thanh Toán VietQR & Webhook Tự Động
**Người phụ trách:** Thành viên 6 (DevOps, Cloud & Extra APIs)

---

## 1. Giới thiệu giải pháp VietQR Sandbox
Hệ thống tích hợp cổng thanh toán chuẩn **VietQR NAPAS 24/7**, cho phép sinh mã QR động kèm số tiền và nội dung đơn hàng tương thích với 40+ ứng dụng ngân hàng tại Việt Nam (MBBank, Vietcombank, Techcombank, BIDV, v.v.).

---

## 2. Đặc tả API Thanh toán

### 2.1. API Tạo Mã Thanh Toán VietQR
- **Endpoint:** `POST /api/payment/create-qr`
- **Headers:** `Authorization: Bearer <token>`
- **Request Body:**
  ```json
  {
    "order_id": 12
  }
  ```
- **Response (200 OK):**
  ```json
  {
    "status": "success",
    "message": "Tạo mã VietQR thanh toán thành công!",
    "data": {
      "order_id": 12,
      "transaction_code": "SHP12_9E8A2F",
      "amount": 450000,
      "bank_id": "MB",
      "account_no": "0987654321",
      "account_name": "SECONDHAND MARKETPLACE",
      "payment_content": "THANH TOAN DON 12 SHP12_9E8A2F",
      "qr_url": "https://img.vietqr.io/image/MB-0987654321-compact2.png?amount=450000&addInfo=THANH%20TOAN%20DON%2012%20SHP12_9E8A2F..."
    }
  }
  ```

---

### 2.2. API Webhook Nhận Kết Quả Giao Dịch
- **Endpoint:** `POST /api/payment/webhook`
- **Request Body (Từ Gateway hoặc Casso/SePay):**
  ```json
  {
    "transaction_code": "SHP12_9E8A2F",
    "amount": 450000,
    "status": "completed"
  }
  ```
- **Xử lý phía Server:**
  1. Kiểm tra mã giao dịch trong bảng `PAYMENTS`.
  2. Cập nhật `PAYMENTS.status = 'completed'`.
  3. Tự động chuyển trạng thái đơn hàng `ORDERS.status = 'confirmed'`.

---

### 2.3. API Giả Lập Thanh Toán Dành Cho Demo (Chấm điểm đồ án)
- **Endpoint:** `POST /api/payment/simulate-success`
- **Headers:** `Authorization: Bearer <token>`
- **Request Body:** `{"order_id": 12}`
- **Công dụng:** Giúp người dùng hoặc giảng viên nhấn nút trực tiếp trên giao diện web để giả lập khách hàng đã quét mã thành công, hệ thống lập tức chốt đơn mà không cần nạp tiền thật.
