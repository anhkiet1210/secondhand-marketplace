# Tích Hợp WebSockets & Chat Thời Gian Thực (Socket.IO)

---

## 1. Kiến trúc Phòng Chat & Xác thực WebSocket (JWT)

Hệ thống sử dụng **Flask-SocketIO** (cấu hình mặc định `SOCKETIO_ASYNC_MODE=gevent` trên server thật, tự chuyển về `threading` khi chạy `pytest`) kết hợp xác thực **JWT (HS256)** để đảm bảo mọi kết nối thời gian thực đều định danh chính xác người dùng và chống giả mạo danh tính:

1. **Xác thực bắt buộc khi kết nối (`connect`):**
   * Client phải truyền JWT token qua `auth: { token: "<jwt>" }` (khuyên dùng) hoặc query string `?token=<jwt>` (hỗ trợ cả dạng có hoặc không có tiền tố `Bearer `).
   * Server giải mã token bằng `JWT_SECRET`. Nếu thiếu token, token hết hạn hoặc không hợp lệ, kết nối bị từ chối ngay (`return False`).
   * Khi hợp lệ, Server ánh xạ `request.sid -> user_id` trong bộ nhớ phiên (`connected_users`) và **tự động đưa client vào phòng cá nhân `user_<user_id>`**.
2. **Chống giả mạo người gửi (Anti-Spoofing):**
   * Server không lấy `user_id` hay `sender_id` do client tự truyền trong payload, mà luôn đọc trực tiếp từ phiên đã xác thực `connected_users[request.sid]`.
3. **Phòng chat 1-1 đối xứng (Dynamic Private Room):**
   * Thuật toán sinh Room ID: `f"chat_{min(user1, user2)}_{max(user1, user2)}"`.
   * Dù Người mua nhắn cho Người bán hay ngược lại, cả hai luôn vào chung một phòng riêng duy nhất.
4. **Kênh thông báo cá nhân (`user_<user_id>`):**
   * Dùng chung cho cả thông báo tin nhắn mới (`new_message_notification`) và thông báo thanh toán VietQR thành công (`payment_success`).

### Ví dụ kết nối từ Client (Socket.IO v4)

```javascript
const socket = io("http://127.0.0.1:5000", {
  auth: {
    token: localStorage.getItem("token")
  }
});

socket.on("connect", () => {
  socket.emit("join_chat", { partner_id: 2 });
});

socket.on("receive_message", (msg) => {
  console.log("Tin nhắn mới trong phòng:", msg);
});

socket.on("new_message_notification", (msg) => {
  console.log("Thông báo tin nhắn mới:", msg);
});
```

---

## 2. Các Sự kiện WebSocket (Socket.IO Events)

| Tên sự kiện (Event) | Hướng | Dữ liệu truyền tải | Mô tả |
| :--- | :--- | :--- | :--- |
| `connect` | Client ➔ Server | `auth: {"token": "<jwt>"}` hoặc `?token=<jwt>` | Xác thực JWT, lưu phiên `sid -> user_id` và tự động tham gia phòng `user_<user_id>` |
| `disconnect` | Client ➔ Server | *(Không có)* | Giải phóng `request.sid` khỏi danh sách phiên đang kết nối |
| `join_user_room` | Client ➔ Server | *(Không cần truyền `user_id`)* | Tham gia lại phòng cá nhân `user_<user_id>` theo phiên JWT hiện tại |
| `room_joined` | Server ➔ Client | `{"room": "user_1", "status": "success"}` | Xác nhận client đã vào phòng cá nhân thành công |
| `join_chat` | Client ➔ Server | `{"partner_id": 2}` | Tham gia phòng chat 1-1 `chat_<min>_<max>` giữa người dùng hiện tại và `partner_id` |
| `chat_ready` | Server ➔ Room | `{"room": "chat_1_2", "status": "connected"}` | Xác nhận phòng chat 1-1 đã sẵn sàng nhận tin |
| `send_realtime_message` | Client ➔ Server | `{"receiver_id": 2, "content": "...", "product_id": 10}` | Gửi tin nhắn mới (`product_id` tùy chọn; `sender_id` lấy từ JWT). Lưu vào bảng `MESSAGES` rồi phát tin |
| `receive_message` | Server ➔ Room | `{"id": 10, "sender_id": 1, "receiver_id": 2, "content": "...", "product_id": 10, "created_at": "2026-11-30 01:00:00"}` | Broadcast tin nhắn tức thời tới phòng `chat_<min>_<max>` |
| `new_message_notification` | Server ➔ User | Payload tương tự `receive_message` *(khi gửi qua REST có thêm `sender_name`)* | Đẩy thông báo tới phòng riêng `user_<receiver_id>` để cập nhật badge / popup khi người nhận ở tab khác |
| `error_message` | Server ➔ Client | `{"message": "..."}` | Trả về khi dữ liệu rỗng, tự gửi tin cho chính mình hoặc lỗi ghi cơ sở dữ liệu |

---

## 3. HTTP REST API (Tải Dữ Liệu & Cơ Chế Dự Phòng)

Tất cả các endpoint dưới đây đều bắt buộc kèm header `Authorization: Bearer <token>` (thiếu hoặc sai token trả `401 Unauthorized`).

### 3.1. Lấy danh sách hội thoại gần đây
* **Endpoint:** `GET /api/chat/conversations`
* **Chức năng:** Trả về danh sách đối tác đã từng nhắn tin kèm nội dung tin cuối và số tin chưa đọc, sắp xếp theo thời gian tin nhắn mới nhất.
* **Response (`200 OK`):**

```json
{
  "status": "success",
  "conversations": [
    {
      "partner_id": 2,
      "partner_name": "Trần Thị B",
      "partner_email": "b@example.com",
      "last_message": "Sản phẩm này còn không bạn?",
      "last_time": "2026-11-30 01:15:00",
      "unread_count": 1
    }
  ]
}
```

### 3.2. Lấy lịch sử tin nhắn với một đối tác
* **Endpoint:** `GET /api/chat/history/<partner_id>`
* **Xử lý phía Server:**
  1. Tự động đánh dấu toàn bộ tin nhắn đối tác gửi tới người dùng hiện tại là đã đọc (`is_read = TRUE`).
  2. Lấy thông tin đối tác (`id`, `full_name`, `email`, `role`); trả `404` nếu không tìm thấy người dùng đối tác.
  3. Trả về danh sách tin nhắn theo thứ tự thời gian tăng dần, kèm thông tin sản phẩm đính kèm (`product_id`, `product_title`, `product_price`) nếu có.
* **Response (`200 OK`):**

```json
{
  "status": "success",
  "partner": {
    "id": 2,
    "full_name": "Trần Thị B",
    "email": "b@example.com",
    "role": "user"
  },
  "messages": [
    {
      "id": 10,
      "sender_id": 1,
      "receiver_id": 2,
      "content": "Sản phẩm này còn không bạn?",
      "is_read": true,
      "created_at": "2026-11-30 01:15:00",
      "product_id": 5,
      "product_title": "Laptop Dell XPS 13 cũ",
      "product_price": 12500000
    }
  ]
}
```

### 3.3. Gửi tin nhắn qua HTTP REST (Fallback kèm đẩy Realtime)
* **Endpoint:** `POST /api/chat/send`
* **Request Body:**

```json
{
  "receiver_id": 2,
  "content": "Sản phẩm này còn hàng không bạn?",
  "product_id": 5
}
```

*(Trường `product_id` là tùy chọn.)*

* **Xử lý phía Server:**
  1. Kiểm tra `receiver_id`, `content` hợp lệ và chặn tự gửi tin cho chính mình (`400 Bad Request`).
  2. Lưu bản ghi vào bảng `MESSAGES` và truy vấn lại kèm tên người gửi (`sender_name`).
  3. Sau khi commit DB thành công, gọi `push_new_message()` để phát sự kiện `new_message_notification` tới phòng `user_<receiver_id>` qua Socket.IO (lỗi realtime chỉ ghi cảnh báo, không làm hỏng yêu cầu lưu tin).
* **Response (`201 Created`):**

```json
{
  "status": "success",
  "message": "Đã gửi tin nhắn thành công!",
  "data": {
    "id": 11,
    "sender_id": 1,
    "receiver_id": 2,
    "content": "Sản phẩm này còn hàng không bạn?",
    "created_at": "2026-11-30 01:16:00",
    "product_id": 5,
    "sender_name": "Nguyễn Văn A"
  }
}
```

---

## 4. Lưu ý Cơ sở dữ liệu & Triển khai

* Bảng `MESSAGES` (kèm hai chỉ mục `idx_chat_users` và `idx_unread`) được tạo bởi kịch bản `database/migrate_tv6.py`.
* Khi triển khai lên môi trường thực tế (Render), cần chạy Gunicorn với **1 worker** hỗ trợ WebSocket (`gunicorn -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 -b 0.0.0.0:$PORT main:app`) để bộ nhớ phiên `connected_users` và các phòng Socket.IO hoạt động đồng bộ.