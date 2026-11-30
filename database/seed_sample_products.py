import os
import sys
import pymysql
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "../code/backend/.env"))

STANDARD_CATEGORIES = [
    (1, "Giáo trình & Sách", "giao-trinh-sach"),
    (2, "Đồ điện tử", "do-dien-tu"),
    (3, "Đồ dùng phòng trọ", "do-dung-phong-tro"),
    (4, "Thời trang & Phụ kiện", "thoi-trang-phu-kien"),
    (5, "Xe cộ & Di chuyển", "xe-co-di-chuyen"),
    (6, "Thể thao & Giải trí", "the-thao-giai-tri"),
    (7, "Khác", "khac"),
]


def ensure_categories(cursor):
    cursor.executemany(
        """
        INSERT INTO CATEGORIES (id, name, slug)
        VALUES (%s, %s, %s)
        ON DUPLICATE KEY UPDATE
            name = VALUES(name),
            slug = VALUES(slug)
        """,
        STANDARD_CATEGORIES,
    )


def seed_data():
    db_password = os.getenv("DB_PASSWORD")
    if db_password is None or db_password.strip() == "nhap_mat_khau_mysql_cua_ban":
        print(
            "[LỖI CẤU HÌNH] Chưa thiết lập DB_PASSWORD hợp lệ.\n"
            "Vui lòng tạo tệp code/backend/.env từ .env.example và điền mật khẩu MySQL của bạn trước khi chạy seed.",
            file=sys.stderr,
        )
        sys.exit(1)

    conn = pymysql.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", 3306)),
        user=os.getenv("DB_USER", "root"),
        password=db_password,
        database=os.getenv("DB_NAME", "secondhand_marketplace_db"),
        charset="utf8mb4",
        autocommit=False,
    )

    try:
        with conn.cursor() as cursor:
            # Luôn đảm bảo đủ 7 danh mục chuẩn trước khi nạp sản phẩm
            ensure_categories(cursor)

            # Kiểm tra đã có sản phẩm chưa
            cursor.execute("SELECT COUNT(*) FROM PRODUCTS")
            if cursor.fetchone()[0] > 0:
                conn.commit()
                print("Danh mục đã đồng bộ. Sản phẩm đã tồn tại, không nạp lại.")
                return

            # Lấy seller_id hợp lệ
            cursor.execute("SELECT id FROM USERS ORDER BY id ASC LIMIT 1")
            user_row = cursor.fetchone()
            if not user_row:
                conn.commit()
                print(
                    "[CẢNH BÁO] Đã đồng bộ danh mục, nhưng chưa có tài khoản nào trong bảng USERS. "
                    "Hãy đăng ký 1 tài khoản hoặc chạy scripts/create_admin.py trước khi nạp sản phẩm mẫu.",
                    file=sys.stderr,
                )
                sys.exit(1)

            seller_id = user_row[0]

            products = [
                (
                    seller_id, 2, "iPhone 13 Pro Max 128GB Xanh Sierra Bản VN/A",
                    "Máy nữ dùng kỹ dán cường lực và ốp lưng từ lúc mua, pin còn 87%, chưa từng sửa chữa, tặng kèm sạc nhanh 20W.",
                    13500000, "like_new", "active",
                    "https://images.unsplash.com/photo-1632661674596-df8be070a5c5?auto=format&fit=crop&w=600&q=80",
                ),
                (
                    seller_id, 2, "Laptop Dell XPS 13 9305 Màn hình InfinityEdge",
                    "Core i5 Gen 11, RAM 16GB, SSD NVMe 512GB siêu mượt. Máy mỏng nhẹ 1.2kg thích hợp sinh viên, dân văn phòng.",
                    10200000, "good", "active",
                    "https://images.unsplash.com/photo-1593642632823-8f785ba67e45?auto=format&fit=crop&w=600&q=80",
                ),
                (
                    seller_id, 2, "Tai nghe chống ồn Sony WH-1000XM4 Màu Đen",
                    "Chống ồn đỉnh cao, pin 30 tiếng, fullbox đầy đủ cáp sạc, jack máy bay và bao da đựng tai nghe zin.",
                    3800000, "like_new", "active",
                    "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=600&q=80",
                ),
                (
                    seller_id, 5, "Xe máy Honda Wave Alpha 2021 Chính chủ Biển TP",
                    "Xe đi làm hằng ngày bảo dưỡng định kỳ thay nhớt 1500km/lần, máy êm nguyên bản, giấy tờ sang tên nhanh chóng.",
                    12000000, "good", "active",
                    "https://images.unsplash.com/photo-1558981806-ec527fa84c39?auto=format&fit=crop&w=600&q=80",
                ),
                (
                    seller_id, 1, "Combo Giáo trình Lập trình Web & Hệ quản trị CSDL",
                    "Sách phục vụ môn Công nghệ Web và CSDL trường ĐH, bìa bọc kính cẩn thận, không rách giấy.",
                    120000, "good", "active",
                    "https://images.unsplash.com/photo-1544716278-ca5e3f4abd8c?auto=format&fit=crop&w=600&q=80",
                ),
                (
                    seller_id, 3, "Bàn học & làm việc gỗ thông gấp gọn thông minh",
                    "Kích thước 100x50x75cm, khung sắt sơn tĩnh điện, chân bàn gấp gọn dễ di chuyển phòng trọ.",
                    350000, "fair", "active",
                    "https://images.unsplash.com/photo-1518455027359-f3f8164ba6bd?auto=format&fit=crop&w=600&q=80",
                ),
            ]

            for p in products:
                cursor.execute(
                    """
                    INSERT INTO PRODUCTS (seller_id, category_id, title, description, price, condition_status, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    p[:7],
                )
                prod_id = cursor.lastrowid
                cursor.execute(
                    """
                    INSERT INTO PRODUCT_IMAGES (product_id, image_url, sort_order)
                    VALUES (%s, %s, 0)
                    """,
                    (prod_id, p[7]),
                )

        conn.commit()
        print("-> Đã đồng bộ danh mục và nạp 6 sản phẩm mẫu thành công!")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    seed_data()