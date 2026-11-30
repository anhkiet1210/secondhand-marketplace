import os
import pymysql
from dotenv import load_dotenv

ENV_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "../code/backend/.env")
)
load_dotenv(ENV_PATH)


def _get_db_config():
    db_password = os.getenv("DB_PASSWORD")
    if db_password is None:
        raise RuntimeError(
            f"Thiếu biến môi trường DB_PASSWORD. "
            f"Hãy cấu hình trong {ENV_PATH} (để 'DB_PASSWORD=' nếu MySQL không có mật khẩu)."
        )

    raw_port = (os.getenv("DB_PORT") or "3306").strip()
    return {
        "host": os.getenv("DB_HOST") or "127.0.0.1",
        "port": int(raw_port),
        "user": os.getenv("DB_USER") or "root",
        "password": db_password,
        "database": os.getenv("DB_NAME") or "secondhand_marketplace_db",
        "charset": "utf8mb4",
        "autocommit": True,
    }


def run_migration():
    conn = pymysql.connect(**_get_db_config())
    cursor = conn.cursor()

    try:
        # 1. Check if public_id column exists in PRODUCT_IMAGES
        cursor.execute(
            """
            SELECT COUNT(*) FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND UPPER(TABLE_NAME) = 'PRODUCT_IMAGES'
              AND UPPER(COLUMN_NAME) = 'PUBLIC_ID'
            """
        )
        if cursor.fetchone()[0] == 0:
            cursor.execute(
                "ALTER TABLE PRODUCT_IMAGES ADD COLUMN public_id VARCHAR(255) NULL AFTER image_url"
            )
            print("-> Added column public_id to PRODUCT_IMAGES")
        else:
            print("-> Column PRODUCT_IMAGES.public_id already exists")

        # Helper function to add index if not exists
        def add_index_if_not_exists(table, index_name, columns):
            cursor.execute(
                """
                SELECT COUNT(*) FROM information_schema.STATISTICS
                WHERE TABLE_SCHEMA = DATABASE()
                  AND UPPER(TABLE_NAME) = UPPER(%s)
                  AND INDEX_NAME = %s
                """,
                (table, index_name),
            )
            if cursor.fetchone()[0] == 0:
                safe_table = table.replace("`", "``")
                safe_index = index_name.replace("`", "``")
                cursor.execute(
                    f"CREATE INDEX `{safe_index}` ON `{safe_table}` ({columns})"
                )
                print(f"-> Created index {index_name} on {table}")

        # 2. Add indexing for high concurrency and fast search
        add_index_if_not_exists("PRODUCTS", "idx_products_status_created", "status, created_at")
        add_index_if_not_exists("PRODUCTS", "idx_products_cat_price", "category_id, price")
        add_index_if_not_exists("PRODUCTS", "idx_products_seller_status", "seller_id, status")
        add_index_if_not_exists("ORDERS", "idx_orders_buyer", "buyer_id, created_at")
        add_index_if_not_exists("ORDERS", "idx_orders_seller_status", "seller_id, status")
        add_index_if_not_exists("ORDERS", "idx_orders_status", "status")
        add_index_if_not_exists("USERS", "idx_users_role", "role, is_active")

        # 3. Create MESSAGES table for Socket.IO Chat
        cursor.execute(
            """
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
            """
        )
        print("-> Table MESSAGES verified/created")

        # 4. Create PAYMENTS table for VietQR / VNPAY & Webhook
        cursor.execute(
            """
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
                INDEX idx_payment_status (status)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
            """
        )
        print("-> Table PAYMENTS verified/created")

        # 5. ORDERS.note: ghi chú của người mua khi đặt hàng (create_order lưu vào cột này)
        cursor.execute(
            """
            SELECT COUNT(*) FROM information_schema.COLUMNS
            WHERE TABLE_SCHEMA = DATABASE()
              AND UPPER(TABLE_NAME) = 'ORDERS'
              AND UPPER(COLUMN_NAME) = 'NOTE'
            """
        )
        if cursor.fetchone()[0] == 0:
            cursor.execute(
                "ALTER TABLE ORDERS ADD COLUMN note TEXT NULL AFTER shipping_address"
            )
            print("-> Added column note to ORDERS")
        else:
            print("-> Column ORDERS.note already exists")

        # 6. ORDER_ITEMS.product_id không được UNIQUE: đơn bị hủy trả sản phẩm về 'active' nhưng
        #    dòng ORDER_ITEMS vẫn còn, nên nếu giữ UNIQUE thì lần đặt mua tiếp theo sẽ lỗi trùng khóa.
        #    Tạo index thường TRƯỚC để khóa ngoại luôn có index hỗ trợ, rồi mới bỏ index UNIQUE.
        cursor.execute(
            """
            SELECT INDEX_NAME FROM information_schema.STATISTICS
            WHERE TABLE_SCHEMA = DATABASE()
              AND UPPER(TABLE_NAME) = 'ORDER_ITEMS'
              AND NON_UNIQUE = 0
              AND INDEX_NAME <> 'PRIMARY'
            GROUP BY INDEX_NAME
            HAVING COUNT(*) = 1 AND UPPER(MAX(COLUMN_NAME)) = 'PRODUCT_ID'
            """
        )

        unique_product_indexes = [row[0] for row in cursor.fetchall()]
        add_index_if_not_exists("ORDER_ITEMS", "idx_order_items_product", "product_id")
        if unique_product_indexes:
            for index_name in unique_product_indexes:
                safe_index = index_name.replace("`", "``")
                cursor.execute(f"ALTER TABLE ORDER_ITEMS DROP INDEX `{safe_index}`")
                print(f"-> Dropped UNIQUE index {index_name} on ORDER_ITEMS.product_id")
        else:
            print("-> ORDER_ITEMS.product_id is not UNIQUE (OK)")

        cursor.execute(
            """
            CREATE TABLE IF NOT EXISTS PAYMENT_LOGS (
                id BIGINT AUTO_INCREMENT PRIMARY KEY,
                order_id BIGINT NULL,
                payment_id BIGINT NULL,
                event_type VARCHAR(64) NOT NULL,
                reason VARCHAR(128) NOT NULL,
                paid_amount DECIMAL(15, 2) NULL,
                expected_amount DECIMAL(15, 2) NULL,
                raw_payload TEXT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                INDEX idx_payment_logs_order (order_id),
                INDEX idx_payment_logs_event (event_type)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
            """
        )

        print("=== TV6 Migration Completed Successfully! ===")
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    run_migration()