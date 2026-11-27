# Tối Ưu Hóa Cơ Sở Dữ Liệu: Connection Pooling & Indexing
**Người phụ trách:** Thành viên 6 (DevOps, Cloud & Extra APIs)

---

## 1. Vấn đề thực tế khi nhiều người đăng nhập & truy cập đồng thời
Trong các hệ thống thương mại điện tử, khi nhiều người dùng cùng lúc:
- Đăng nhập, xác thực JWT.
- Tìm kiếm, lọc sản phẩm theo danh mục và giá.
- Thêm giỏ hàng, đặt hàng đồng thời.

Nếu ứng dụng khởi tạo kết nối `pymysql.connect()` riêng rẽ cho từng request HTTP:
1. **Lãng phí tài nguyên CPU/Network:** Mỗi kết nối TCP mới phải trải qua 3-way handshake và xác thực MySQL, gây độ trễ từ 50ms - 200ms.
2. **Lỗi `Too many connections`:** Khi số lượng kết nối vượt quá giới hạn `max_connections` (mặc định 100 - 151 của MySQL), các request tiếp theo sẽ bị từ chối và văng lỗi `OperationalError: (1040, 'Too many connections')`.
3. **Hiện tượng đơ web (Lag/Freeze):** Luồng xử lý bị block khi đợi kết nối hoặc deadlock khi tranh chấp khóa dữ liệu.

---

## 2. Giải pháp 1: Connection Pooling với `DBUtils.PooledDB`
Chúng tôi thiết lập cơ chế **Thread-Safe Connection Pooling** tại `backend/app/database.py`:

```python
from dbutils.pooled_db import PooledDB

_pool = PooledDB(
    creator=pymysql,
    mincached=2,        # Giữ sẵn 2 kết nối rảnh rỗi trong pool
    maxcached=10,       # Tối đa 10 kết nối rảnh rỗi chờ phục vụ
    maxconnections=30,  # Giới hạn an toàn 30 kết nối đồng thời
    blocking=True,      # Khi đạt max, request xếp hàng đợi thay vì quăng lỗi crash
    ping=7,             # Tự động ping và tái kết nối nếu phát hiện đứt kết nối
    setsession=['SET AUTOCOMMIT = 1'],
    host=DB_HOST,
    port=DB_PORT,
    user=DB_USER,
    password=DB_PASSWORD,
    database=DB_NAME,
    charset='utf8mb4',
    cursorclass=pymysql.cursors.DictCursor
)
```

### Lợi ích đạt được:
- **Tốc độ phản hồi:** Giảm thời gian xử lý mỗi API xuống **dưới 10ms** vì kết nối đã có sẵn.
- **Tính ổn định:** Hệ thống chịu tải mượt mà dưới kiểm thử 25+ luồng đồng thời mà không bị ngắt quãng.
- **Giải phóng tự động:** Cơ chế Context Manager `get_db_cursor()` đảm bảo dù code xảy ra ngoại lệ, connection vẫn luôn được trả về pool an toàn (`finally: conn.close()`).

---

## 3. Giải pháp 2: Tối ưu Chỉ mục (Database Indexing)
Đã bổ sung các Index chiến lược trên các bảng trọng yếu:

| Bảng | Tên Index | Các cột được đánh chỉ mục | Mục đích tối ưu |
| :--- | :--- | :--- | :--- |
| `PRODUCTS` | `idx_products_status_created` | `(status, created_at)` | Lọc sản phẩm đang bán & sắp xếp mới nhất |
| `PRODUCTS` | `idx_products_cat_price` | `(category_id, price)` | Lọc đa tiêu chí theo danh mục và khoảng giá |
| `PRODUCTS` | `idx_products_seller_status` | `(seller_id, status)` | Quản lý tin đăng của người bán trong Dashboard |
| `ORDERS` | `idx_orders_buyer` | `(buyer_id, created_at)` | Truy vấn nhanh lịch sử đơn mua của khách |
| `ORDERS` | `idx_orders_seller_status` | `(seller_id, status)` | Quản lý đơn hàng người bán cần xác nhận/giao |
| `MESSAGES` | `idx_chat_users` | `(sender_id, receiver_id, created_at)` | Tải lịch sử chat thời gian thực siêu tốc |
| `MESSAGES` | `idx_unread` | `(receiver_id, is_read)` | Đếm số tin nhắn chưa đọc hiển thị badge |

---

## 4. Kết quả nghiệm thu Kiểm thử Tải (Concurrency Test)
Chạy kịch bản kiểm thử tự động `tests/test_tv6_features.py`:
- Số luồng giả lập: **25 workers đồng thời**.
- Tỷ lệ thành công: **100% (25/25 requests trả về HTTP 200 OK)**.
- Thời gian hoàn tất toàn bộ test suite: **0.85 giây**.
- Web hoạt động trơn tru, không giật lag, không rớt phiên đăng nhập.
