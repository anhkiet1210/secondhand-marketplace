CREATE DATABASE IF NOT EXISTS secondhand_marketplace_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

USE secondhand_marketplace_db;

DROP TABLE IF EXISTS ORDER_ITEMS, ORDERS, CART_ITEMS, PRODUCT_IMAGES, PRODUCTS, CATEGORIES, USERS;

CREATE TABLE USERS (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    email VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(100) NOT NULL,
    phone VARCHAR(20),
    role ENUM('user', 'admin') DEFAULT 'user',
    is_active BOOLEAN DEFAULT TRUE,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE CATEGORIES (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) UNIQUE NOT NULL,
    slug VARCHAR(100) UNIQUE NOT NULL
);

INSERT INTO CATEGORIES (id, name, slug) VALUES
    (1, 'Giáo trình & Sách', 'giao-trinh-sach'),
    (2, 'Đồ điện tử', 'do-dien-tu'),
    (3, 'Đồ dùng phòng trọ', 'do-dung-phong-tro'),
    (4, 'Thời trang & Phụ kiện', 'thoi-trang-phu-kien'),
    (5, 'Xe cộ & Di chuyển', 'xe-co-di-chuyen'),
    (6, 'Thể thao & Giải trí', 'the-thao-giai-tri'),
    (7, 'Khác', 'khac')
ON DUPLICATE KEY UPDATE
    name = VALUES(name),
    slug = VALUES(slug);

CREATE TABLE PRODUCTS (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    seller_id BIGINT NOT NULL,
    category_id INT,
    title VARCHAR(255) NOT NULL,
    description TEXT,
    price DECIMAL(15, 2) NOT NULL,
    condition_status ENUM('like_new', 'good', 'fair', 'poor') NOT NULL,
    status ENUM('pending', 'active', 'reserved', 'sold', 'rejected', 'hidden') DEFAULT 'pending',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (seller_id) REFERENCES USERS(id) ON DELETE CASCADE,
    FOREIGN KEY (category_id) REFERENCES CATEGORIES(id) ON DELETE SET NULL,
    FULLTEXT(title)
);

CREATE TABLE PRODUCT_IMAGES (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    product_id BIGINT NOT NULL,
    image_url VARCHAR(255) NOT NULL,
    sort_order TINYINT DEFAULT 0,
    FOREIGN KEY (product_id) REFERENCES PRODUCTS(id) ON DELETE CASCADE
);

CREATE TABLE CART_ITEMS (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    user_id BIGINT NOT NULL,
    product_id BIGINT NOT NULL,
    added_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES USERS(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES PRODUCTS(id) ON DELETE CASCADE
);

CREATE TABLE ORDERS (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    buyer_id BIGINT NOT NULL,
    seller_id BIGINT NOT NULL,
    total_amount DECIMAL(15, 2) NOT NULL,
    status ENUM('pending', 'confirmed', 'completed', 'cancelled') DEFAULT 'pending',
    shipping_name VARCHAR(100) NOT NULL,
    shipping_phone VARCHAR(20) NOT NULL,
    shipping_address TEXT NOT NULL,
    note TEXT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (buyer_id) REFERENCES USERS(id),
    FOREIGN KEY (seller_id) REFERENCES USERS(id)
);

CREATE TABLE ORDER_ITEMS (
    id BIGINT AUTO_INCREMENT PRIMARY KEY,
    order_id BIGINT NOT NULL,
    product_id BIGINT NOT NULL,
    title_snapshot VARCHAR(255) NOT NULL,
    price_snapshot DECIMAL(15, 2) NOT NULL,
    FOREIGN KEY (order_id) REFERENCES ORDERS(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES PRODUCTS(id),
    INDEX idx_order_items_product (product_id)
);