# Tối Ưu Hóa Cơ Sở Dữ Liệu: Connection Pooling & Indexing

---

## 1. Vấn đề khi nhiều người truy cập đồng thời

Trong hệ thống thương mại điện tử, nhiều người dùng có thể cùng lúc:
- Đăng nhập, xác thực JWT.
- Tìm kiếm, lọc sản phẩm theo danh mục và khoảng giá.
- Thêm giỏ hàng, đặt hàng đồng thời hoặc nhận webhook thanh toán VietQR.

Nếu ứng dụng mở mới `pymysql.connect()` cho từng HTTP request:
1. **Tốn chi phí thiết lập kết nối:** Mỗi kết nối TCP mới mất thêm thời gian bắt tay và xác thực MySQL.
2. **Lỗi `Too many connections`:** Khi số kết nối đồng thời vượt ngưỡng `max_connections` của MySQL, request sẽ văng lỗi `OperationalError: (1040, 'Too many connections')`.
3. **Tranh chấp dữ liệu khi đặt hàng / thanh toán:** Thiếu transaction tường minh và khóa dòng (`SELECT ... FOR UPDATE`) có thể khiến hai người mua đặt trùng một sản phẩm đồ cũ hoặc ghi trùng bản ghi thanh toán.

---

## 2. Giải pháp 1: Connection Pooling & Quản lý Transaction (`code/backend/app/database.py`)

Hệ thống triển khai **Lazy Thread-Safe Connection Pool** với `DBUtils.PooledDB` và cung cấp 2 context manager chuẩn hóa để tách bạch truy vấn đọc nhanh và giao dịch ghi an toàn:

```python
from dbutils.pooled_db import PooledDB
import pymysql
import pymysql.cursors

_pool = PooledDB(
    creator=pymysql,
    mincached=int(os.getenv('DB_POOL_MIN', 2)),
    maxcached=int(os.getenv('DB_POOL_MAX_CACHED', 10)),
    maxconnections=int(os.getenv('DB_POOL_MAX_CONN', 30)),
    blocking=True,
    maxusage=None,
    setsession=['SET AUTOCOMMIT = 1'],
    ping=7,  # Tự ping kiểm tra và tái kết nối nếu connection bị đứt
    host=os.getenv('DB_HOST', '127.0.0.1'),
    port=int(os.getenv('DB_PORT', 3306)),
    user=os.getenv('DB_USER', 'root'),
    password=os.getenv('DB_PASSWORD', ''),
    database=os.getenv('DB_NAME', 'secondhand_marketplace_db'),
    charset='utf8mb4',
    cursorclass=pymysql.cursors.DictCursor
)
```

### Cơ chế quản lý Transaction an toàn
Mặc dù kết nối trong Pool mặc định ở chế độ `AUTOCOMMIT = 1` để phục vụ các truy vấn đọc nhẹ, mọi thao tác ghi đều chạy qua transaction tường minh:

1. **`get_db_transaction()`** (dùng trong `main.py` cho đăng ký, đặt hàng, cập nhật/hủy đơn, sửa/xóa sản phẩm):
   - Chủ động gọi `conn.begin()` trước khi thực thi (đảm bảo `SELECT ... FOR UPDATE` giữ khóa đúng trong suốt giao dịch).
   - Tự động `conn.commit()` khi hoàn tất và `conn.rollback()` nếu phát sinh ngoại lệ.
   - Luôn khôi phục `conn.autocommit(True)` và trả kết nối về Pool trong khối `finally`.
2. **`get_db_cursor(commit=False)`** (dùng cho truy vấn đọc nhanh hoặc luồng ghi gọn trong `payment.py` và `chat.py`):
   - Khi `commit=False`: chạy truy vấn đọc trực tiếp, tự đóng cursor và trả connection về Pool.
   - Khi `commit=True`: tự động mở `conn.begin()`, commit khi thành công, rollback khi lỗi và khôi phục `autocommit(True)` trước khi trả connection về Pool.

> **Lưu ý khi triển khai Cloud DB Free Tier:** Có thể điều chỉnh `DB_POOL_MAX_CONN` qua biến môi trường (ví dụ `10`–`15`) để không vượt quá giới hạn kết nối của gói Aiven/Railway miễn phí.

---

## 3. Giải pháp 2: Tối ưu Chỉ mục (Database Indexing)

Toàn bộ chỉ mục dưới đây được tạo và duy trì tự động bởi `database/migrate_tv6.py` (tương thích MySQL 8):

| Bảng | Tên Index | Các cột | Mục đích tối ưu |
| :--- | :--- | :--- | :--- |
| `PRODUCTS` | `idx_products_status_created` | `(status, created_at)` | Lọc sản phẩm đang bán (`active`) và sắp xếp mới nhất |
| `PRODUCTS` | `idx_products_cat_price` | `(category_id, price)` | Lọc theo danh mục và sắp xếp / lọc khoảng giá |
| `PRODUCTS` | `idx_products_seller_status` | `(seller_id, status)` | Quản lý tin đăng theo người bán trong Dashboard |
| `ORDERS` | `idx_orders_buyer` | `(buyer_id, created_at)` | Tải nhanh lịch sử đơn mua của người dùng |
| `ORDERS` | `idx_orders_seller_status` | `(seller_id, status)` | Quản lý đơn bán theo trạng thái xử lý |
| `ORDERS` | `idx_orders_status` | `(status)` | Lọc và thống kê đơn hàng theo trạng thái |
| `ORDER_ITEMS` | `idx_order_items_product` | `(product_id)` | Index thường thay cho ràng buộc `UNIQUE` cũ, cho phép đặt mua lại sản phẩm đã từng bị hủy đơn mà vẫn đảm bảo tốc độ tra cứu |
| `USERS` | `idx_users_role` | `(role, is_active)` | Kiểm tra vai trò và trạng thái hoạt động của tài khoản |
| `MESSAGES` | `idx_chat_users` | `(sender_id, receiver_id, created_at)` | Tải nhanh lịch sử hội thoại 1-1 |
| `MESSAGES` | `idx_unread` | `(receiver_id, is_read)` | Đếm nhanh số tin nhắn chưa đọc hiển thị badge |
| `PAYMENTS` | `idx_payment_order` | `(order_id)` | Tra cứu và khóa bản ghi thanh toán gần nhất của đơn hàng |
| `PAYMENTS` | `idx_payment_status` | `(status)` | Lọc giao dịch theo trạng thái thanh toán |
| `PAYMENTS` | `UNIQUE (transaction_code)` | `(transaction_code)` | Đối soát mã giao dịch duy nhất từ Webhook VietQR |

---

## 4. Kiểm thử tải đồng thời (Concurrency Test)

Kiểm thử tích hợp nằm tại `code/backend/tests/test_tv6_features.py` (chạy song song với bộ unit test offline bằng lệnh `pytest -v` trong thư mục `code/backend`):

1. Khởi chạy server Back-end (`python main.py`) đã kết nối MySQL và chạy `database/migrate_tv6.py`.
2. Chạy `pytest -v tests/test_tv6_features.py`.
3. Hàm `test_concurrency_connection_pool` dùng `ThreadPoolExecutor(max_workers=25)` gửi đồng thời 25 yêu cầu `GET /api/categories` để xác minh `PooledDB` phục vụ ổn định 100% mã `200 OK`, không xảy ra lỗi `Too many connections` hay nghẽn kết nối.