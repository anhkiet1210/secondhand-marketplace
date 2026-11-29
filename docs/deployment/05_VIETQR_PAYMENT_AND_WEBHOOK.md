# Tích Hợp Cổng Thanh Toán VietQR & Webhook Tự Động

---

## 1. Tổng quan & Biến môi trường cấu hình
Hệ thống tích hợp cổng thanh toán chuẩn **VietQR NAPAS 24/7**, sinh mã QR động kèm số tiền và nội dung chuyển khoản định danh đơn hàng, tương thích với hơn 40 ứng dụng ngân hàng tại Việt Nam. Đồng thời, hệ thống hỗ trợ đối soát tự động qua Webhook có chữ ký **HMAC-SHA256** và thông báo kết quả tức thời qua **Socket.IO**.

### Biến môi trường cần thiết (`.env` / Render)
| Biến môi trường | Bắt buộc | Mô tả |
| :--- | :---: | :--- |
| `VIETQR_BANK_ID` | Có | Mã ngân hàng thụ hưởng theo chuẩn VietQR (VD: `MB`, `VCB`, `TCB`) |
| `VIETQR_ACCOUNT_NO` | Có | Số tài khoản ngân hàng nhận thanh toán |
| `VIETQR_ACCOUNT_NAME` | Không | Tên chủ tài khoản hiển thị trên mã QR |
| `PAYMENT_WEBHOOK_SECRET` | Có | Khóa bí mật dùng để xác thực chữ ký HMAC-SHA256 cho Webhook (thiếu sẽ luôn trả `401`) |
| `ALLOW_PAYMENT_SIMULATION` | Không | Bật/tắt chế độ giả lập thanh toán (`true`/`false`). Nếu bỏ trống sẽ lấy theo `FLASK_DEBUG` |

---

## 2. Đặc tả API Thanh toán

### 2.1. Tạo Mã Thanh Toán VietQR
- **Endpoint:** `POST /api/payment/create-qr`
- **Headers:** `Authorization: Bearer <token>`
- **Phân quyền:** Chỉ **người mua (`buyer_id`)** của đơn hàng hoặc **`admin`** (trả `403` nếu không đủ quyền).
- **Request Body:**
  ```json
  {
    "order_id": 12
  }
  ```
- **Xử lý phía Server:**
  1. Kiểm tra `order_id` là số nguyên dương và server đã cấu hình đủ `VIETQR_BANK_ID`, `VIETQR_ACCOUNT_NO` (thiếu trả `500`).
  2. Khóa bản ghi bằng `SELECT ... FOR UPDATE` trên bảng `ORDERS` và `PAYMENTS` để tránh tạo giao dịch trùng khi gọi đồng thời.
  3. Từ chối đơn hàng không tồn tại (`404`), đã hủy (`cancelled`), đã hoàn tất (`completed`) hoặc giá trị `<= 0` (`400`).
  4. Nếu đơn hàng đã có bản ghi thanh toán `status = 'completed'`, trả về `200 OK` kèm `"already_paid": true`.
  5. Sinh mã giao dịch dạng `SHP<order_id>_<6 ký tự hex>` (VD: `SHP12_9E8A2F`) và nội dung `THANH TOAN DON <order_id> <tx_code>`.
  6. Cập nhật trực tiếp bản ghi `PAYMENTS` đang chờ (hoặc chèn mới nếu chưa có) để không phát sinh dòng trùng lặp.
- **Response (`200 OK`):**
  ```json
  {
    "status": "success",
    "message": "Tạo mã VietQR thanh toán thành công!",
    "simulation_enabled": true,
    "data": {
      "order_id": 12,
      "transaction_code": "SHP12_9E8A2F",
      "amount": 450000,
      "bank_id": "MB",
      "account_no": "0987654321",
      "account_name": "SECONDHAND MARKETPLACE",
      "payment_content": "THANH TOAN DON 12 SHP12_9E8A2F",
      "qr_url": "https://img.vietqr.io/image/MB-0987654321-compact2.png?amount=450000&addInfo=THANH%20TOAN%20DON%2012%20SHP12_9E8A2F&accountName=SECONDHAND%20MARKETPLACE"
    }
  }
  ```

---

### 2.2. Kiểm Tra Trạng Thái Thanh Toán Đơn Hàng
- **Endpoint:** `GET /api/payment/status/<order_id>`
- **Headers:** `Authorization: Bearer <token>`
- **Phân quyền:** Chỉ **người mua (`buyer_id`)**, **người bán (`seller_id`)**, hoặc **`admin`** (trả `403` nếu không phải người liên quan, `404` nếu đơn không tồn tại).
- **Response (`200 OK`):**
  ```json
  {
    "status": "success",
    "data": {
      "order_id": 12,
      "transaction_code": "SHP12_9E8A2F",
      "amount": 450000.0,
      "status": "completed",
      "is_paid": true,
      "payment_method": "vietqr",
      "order_status": "confirmed",
      "updated_at": "2026-11-30T01:00:00"
    }
  }
  ```

---

### 2.3. Webhook Nhận Kết Quả Giao Dịch (Có Xác Thực HMAC-SHA256)
- **Endpoint:** `POST /api/payment/webhook`
- **Cơ chế xác thực chữ ký (bắt buộc — thiếu hoặc sai trả `401 Unauthorized`):**
  - **Cách 1 (Ưu tiên):** Truyền qua HTTP Header `X-Webhook-Signature` hoặc `X-Signature` (hỗ trợ tiền tố `sha256=`). Chữ ký được tính bằng `HMAC-SHA256(PAYMENT_WEBHOOK_SECRET, raw_request_body)`.
  - **Cách 2 (Fallback):** Truyền trường `secure_hash` trong JSON body. Chữ ký được tính trên JSON body đã loại bỏ `secure_hash`, sắp xếp khóa tăng dần (`sort_keys=True`), không có khoảng trắng thừa (`separators=(',', ':')`, `ensure_ascii=False`).
- **Request Body mẫu (tương thích Casso / SePay / Gateway tùy biến):**
  ```json
  {
    "transaction_code": "SHP12_9E8A2F",
    "amount": 450000,
    "content": "THANH TOAN DON 12 SHP12_9E8A2F"
  }
  ```
  *(Server tự động nhận diện mã `SHP\d+_[A-Z0-9]{6}` trong các trường `transaction_code`, `content`, `description`, `addInfo`, hoặc fallback theo `order_id` / mẫu `DON <id>` / `RM <id>`. Số tiền chấp nhận khóa `amount` hoặc `transferAmount`.)*
- **Xử lý phía Server:**
  1. Xác thực chữ ký HMAC-SHA256 bằng `hmac.compare_digest`.
  2. Kiểm tra số tiền hợp lệ bằng `Decimal` hữu hạn `> 0`; từ chối (`400`) nếu số tiền nhận được nhỏ hơn giá trị đơn hàng.
  3. Khóa bản ghi giao dịch (`FOR UPDATE`); nếu đã `completed` thì trả `200 OK` (đảm bảo idempotent, không ghi đè); nếu đơn hàng đã `cancelled` thì trả `400`.
  4. Cập nhật `PAYMENTS.status = 'completed'` và lưu nguyên bản payload vào cột `payment_gateway_response`.
  5. Tự động chuyển `ORDERS.status = 'confirmed'` (nếu đơn đang ở trạng thái `pending`).
  6. Phát sự kiện Socket.IO `payment_success` tới phòng riêng `user_<buyer_id>` để Frontend cập nhật ngay trạng thái đã thanh toán.
- **Response (`200 OK`):**
  ```json
  {
    "status": "success",
    "message": "Đã xác nhận thanh toán thành công cho đơn hàng #12!",
    "data": {
      "order_id": 12,
      "status": "completed",
      "order_status": "confirmed"
    }
  }
  ```

---

### 2.4. Giả Lập Thanh Toán Dành Cho Demo / Sandbox
- **Endpoint:** `POST /api/payment/simulate-success`
- **Headers:** `Authorization: Bearer <token>`
- **Công dụng:** Giúp người dùng hoặc giảng viên nhấn nút trực tiếp trên giao diện web để giả lập khách hàng đã quét mã thành công; hệ thống lập tức xác nhận thanh toán và chốt đơn mà không cần chuyển tiền thật.
- **Điều kiện & Phân quyền:**
  - Chỉ hoạt động khi `ALLOW_PAYMENT_SIMULATION=true` (hoặc `FLASK_DEBUG=true` khi không khai báo biến này) **hoặc** tài khoản gọi có vai trò `admin`; ngược lại trả `403 Forbidden`.
  - Người gọi phải là `buyer_id` của đơn hàng hoặc `admin`.
- **Request Body:**
  ```json
  {
    "order_id": 12
  }
  ```
- **Xử lý phía Server:**
  1. Kiểm tra trạng thái đơn hàng (`cancelled` hoặc `completed` trả `400`; nếu đã thanh toán trả `200 OK` kèm `"already_paid": true`).
  2. Cập nhật bản ghi `PAYMENTS` hiện có sang `completed`, hoặc tự chèn bản ghi mới với mã `SHP<order_id>_SIM<3 ký tự hex>` và ghi nhận `{"simulated": true, "by_user_id": ...}` vào `payment_gateway_response`.
  3. Chuyển `ORDERS.status = 'confirmed'` (nếu đang là `pending`) và phát sự kiện Socket.IO `payment_success` tới phòng `user_<buyer_id>`.
- **Response (`200 OK`):**
  ```json
  {
    "status": "success",
    "message": "Giả lập thanh toán thành công cho đơn hàng #12!",
    "data": {
      "order_id": 12,
      "transaction_code": "SHP12_9E8A2F",
      "status": "completed",
      "is_paid": true,
      "order_status": "confirmed"
    }
  }
  ```

---

## 3. Sự kiện Realtime sau khi thanh toán thành công
Khi Webhook hoặc API giả lập xác nhận thanh toán thành công, Server chủ động phát sự kiện Socket.IO tới phòng cá nhân của người mua (`user_<buyer_id>`) để giao diện tự động đóng modal QR và cập nhật trạng thái đơn hàng:

- **Tên sự kiện:** `payment_success`
- **Phòng nhận:** `user_<buyer_id>`
- **Payload:**
  ```json
  {
    "order_id": 12,
    "status": "completed",
    "is_paid": true,
    "order_status": "confirmed"
  }
  ```