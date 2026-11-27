import os
import pymysql
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), '../code/backend/.env'))

def seed_data():
    conn = pymysql.connect(
        host=os.getenv('DB_HOST', '127.0.0.1'),
        port=int(os.getenv('DB_PORT', 3306)),
        user=os.getenv('DB_USER', 'root'),
        password=os.getenv('DB_PASSWORD', 'Thai123@'),
        database=os.getenv('DB_NAME', 'secondhand_marketplace_db'),
        charset='utf8mb4',
        autocommit=True
    )
    cursor = conn.cursor()

    # Kiểm tra đã có sản phẩm chưa
    cursor.execute("SELECT COUNT(*) FROM PRODUCTS")
    if cursor.fetchone()[0] > 0:
        print("Sản phẩm đã tồn tại, không nạp lại.")
        conn.close()
        return

    # Lấy seller_id hợp lệ
    cursor.execute("SELECT id FROM USERS ORDER BY id ASC LIMIT 1")
    user_row = cursor.fetchone()
    seller_id = user_row[0] if user_row else 1

    products = [
        (
            seller_id, 2, "iPhone 13 Pro Max 128GB Xanh Sierra Bản VN/A",
            "Máy nữ dùng kỹ dán cường lực và ốp lưng từ lúc mua, pin còn 87%, chưa từng sửa chữa, tặng kèm sạc nhanh 20W.",
            13500000, "like_new", "active",
            "https://images.unsplash.com/photo-1632661674596-df8be070a5c5?auto=format&fit=crop&w=600&q=80"
        ),
        (
            seller_id, 3, "Laptop Dell XPS 13 9305 Màn hình InfinityEdge",
            "Core i5 Gen 11, RAM 16GB, SSD NVMe 512GB siêu mượt. Máy mỏng nhẹ 1.2kg thích hợp sinh viên, dân văn phòng.",
            10200000, "good", "active",
            "https://images.unsplash.com/photo-1593642632823-8f785ba67e45?auto=format&fit=crop&w=600&q=80"
        ),
        (
            seller_id, 1, "Tai nghe chống ồn Sony WH-1000XM4 Màu Đen",
            "Chống ồn đỉnh cao, pin 30 tiếng, fullbox đầy đủ cáp sạc, jack máy bay và bao da đựng tai nghe zin.",
            3800000, "like_new", "active",
            "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=600&q=80"
        ),
        (
            seller_id, 7, "Xe máy Honda Wave Alpha 2021 Chính chủ Biển TP",
            "Xe đi làm hằng ngày bảo dưỡng định kỳ thay nhớt 1500km/lần, máy êm nguyên bản, giấy tờ sang tên nhanh chóng.",
            12000000, "good", "active",
            "https://images.unsplash.com/photo-1558981806-ec527fa84c39?auto=format&fit=crop&w=600&q=80"
        ),
        (
            seller_id, 6, "Combo Giáo trình Lập trình Web & Hệ quản trị CSDL",
            "Sách phục vụ môn Công nghệ Web và CSDL trường ĐH, bìa bọc kính cẩn thận, không rách giấy.",
            120000, "good", "active",
            "https://images.unsplash.com/photo-1544716278-ca5e3f4abd8c?auto=format&fit=crop&w=600&q=80"
        ),
        (
            seller_id, 5, "Bàn học & làm việc gỗ thông gấp gọn thông minh",
            "Kích thước 100x50x75cm, khung sắt sơn tĩnh điện, chân bàn gấp gọn dễ di chuyển phòng trọ.",
            350000, "fair", "active",
            "https://images.unsplash.com/photo-1518455027359-f3f8164ba6bd?auto=format&fit=crop&w=600&q=80"
        )
    ]

    for p in products:
        cursor.execute("""
            INSERT INTO PRODUCTS (seller_id, category_id, title, description, price, condition_status, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, p[:7])
        prod_id = cursor.lastrowid
        cursor.execute("""
            INSERT INTO PRODUCT_IMAGES (product_id, image_url, sort_order)
            VALUES (%s, %s, 0)
        """, (prod_id, p[7]))

    conn.close()
    print("-> Đã nạp 6 sản phẩm mẫu chất lượng cao thành công!")

if __name__ == '__main__':
    seed_data()
