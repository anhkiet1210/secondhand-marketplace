-- Tối ưu hóa Database: Indexing & Bảng tính năng phụ (Chat, Payment, Cloudinary public_id)
-- Phụ trách: Thành viên 6 (DevOps, Cloud & Extra APIs)

USE secondhand_marketplace_db;

-- 1. Thêm cột public_id cho bảng PRODUCT_IMAGES để quản lý và dọn dẹp ảnh rác trên Cloudinary
ALTER TABLE PRODUCT_IMAGES 
    ADD COLUMN IF NOT EXISTS public_id VARCHAR(255) NULL AFTER image_url;

-- 2. Thêm Index tối ưu truy vấn nhiều người dùng đồng thời (High Concurrency)
-- Tối ưu lọc sản phẩm theo trạng thái và thời gian tạo
CREATE INDEX IF NOT EXISTS idx_products_status_created ON PRODUCTS(status, created_at);

-- Tối ưu lọc sản phẩm theo khoảng giá và danh mục
CREATE INDEX IF NOT EXISTS idx_products_cat_price ON PRODUCTS(category_id, price);

-- Tối ưu quản lý tin đăng của người bán
CREATE INDEX IF NOT EXISTS idx_products_seller_status ON PRODUCTS(seller_id, status);

-- Tối ưu truy vấn đơn hàng của người mua và người bán
CREATE INDEX IF NOT EXISTS idx_orders_buyer ON ORDERS(buyer_id, created_at);
CREATE INDEX IF NOT EXISTS idx_orders_seller_status ON ORDERS(seller_id, status);
CREATE INDEX IF NOT EXISTS idx_orders_status ON ORDERS(status);

-- Tối ưu kiểm tra quyền hạn và trạng thái người dùng
CREATE INDEX IF NOT EXISTS idx_users_role ON USERS(role, is_active);

-- 3. Bảng MESSAGES phục vụ tính năng Chat thời gian thực (WebSockets / Socket.IO)
CREATE TABLE IF NOT EXISTS MESSAGES (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    sender_id BIGINT NOT NULL,
    receiver_id BIGINT NOT NULL,
    product_id BIGINT NULL,
    content TEXT NOT NULL,
    is_read BOOLEAN DEFAULT FALSE,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (sender_id) REFERENCES USERS(id) ON DELETE CASCADE,
    FOREIGN KEY (receiver_id) REFERENCES USERS(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES PRODUCTS(id) ON DELETE SET NULL,
    INDEX idx_chat_users (sender_id, receiver_id, created_at),
    INDEX idx_unread (receiver_id, is_read)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Bảng PAYMENTS phục vụ cổng thanh toán VietQR / VNPAY & Webhook
CREATE TABLE IF NOT EXISTS PAYMENTS (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_id BIGINT NOT NULL,
    payment_method ENUM('vietqr', 'vnpay', 'cod') DEFAULT 'vietqr',
    transaction_code VARCHAR(100) UNIQUE NOT NULL,
    amount DECIMAL(15, 2) NOT NULL,
    status ENUM('pending', 'completed', 'failed', 'refunded') DEFAULT 'pending',
    qr_code_url TEXT NULL,
    payment_gateway_response TEXT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (order_id) REFERENCES ORDERS(id) ON DELETE CASCADE,
    INDEX idx_payment_order (order_id),
    INDEX idx_payment_tx (transaction_code),
    INDEX idx_payment_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
