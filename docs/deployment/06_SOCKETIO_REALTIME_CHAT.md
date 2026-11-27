# Tích Hợp WebSockets & Chat Thời Gian Thực (Socket.IO)
**Người phụ trách:** Thành viên 6 (DevOps, Cloud & Extra APIs)

---

## 1. Kiến trúc Phòng Chat (Room Management)
Nhằm đảm bảo tính bảo mật và riêng tư giữa Người mua (Buyer) và Người bán (Seller), hệ thống áp dụng cơ chế **Dynamic Private Room**:
- Thuật toán sinh Room ID: `f"chat_{min(user1, user2)}_{max(user1, user2)}"`
- Đảm bảo dù User 1 nhắn cho User 2 hay User 2 nhắn cho User 1 thì cả hai đều vào chung một Room duy nhất.

---

## 2. Các Sự kiện WebSocket (Socket.IO Events)

| Tên sự kiện (Event) | Hướng | Dữ liệu truyền tải | Mô tả |
| :--- | :--- | :--- | :--- |
| `join_user_room` | Client ➔ Server | `{"user_id": 1}` | Đăng ký kênh cá nhân để nhận thông báo tin nhắn mới |
| `join_chat` | Client ➔ Server | `{"user_id": 1, "partner_id": 2}` | Tham gia vào phòng chat đối kháng giữa 2 người |
| `send_realtime_message` | Client ➔ Server | `{"sender_id": 1, "receiver_id": 2, "content": "..."}` | Gửi tin nhắn mới |
| `receive_message` | Server ➔ Room | `{"id": 10, "sender_id": 1, "content": "...", "created_at": "..."}` | Broadcast tin nhắn tức thời tới cả 2 bên |
| `new_message_notification` | Server ➔ User | `{"sender_id": 1, "content": "..."}` | Bắn popup thông báo nếu người nhận đang ở tab khác |

---

## 3. Cơ chế Dự phòng (HTTP REST Fallback)
Nếu môi trường mạng của người dùng chặn WebSockets, ứng dụng tự động fallback về REST API:
- `GET /api/chat/conversations`: Lấy danh sách hội thoại gần đây.
- `GET /api/chat/history/<partner_id>`: Tải lịch sử tin nhắn.
- `POST /api/chat/send`: Gửi tin nhắn qua HTTP POST.
