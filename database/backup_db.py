"""
Database Backup & Health Check Utility
Thành viên 6: DevOps, Cloud & Extra APIs (Nhiệm vụ Tuần 6)
Sao lưu cơ sở dữ liệu MySQL tự động và kiểm tra toàn vẹn trước buổi Demo.
"""

import os
import sys
import datetime
import pymysql
from dotenv import load_dotenv

# Tìm file .env
env_path = os.path.join(os.path.dirname(__file__), '../code/backend/.env')
load_dotenv(env_path)

DB_HOST = os.getenv('DB_HOST', '127.0.0.1')
DB_PORT = int(os.getenv('DB_PORT', 3306))
DB_USER = os.getenv('DB_USER', 'root')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')
DB_NAME = os.getenv('DB_NAME', 'secondhand_marketplace_db')

def backup_database():
    """Sao lưu toàn bộ cấu trúc và dữ liệu cơ sở dữ liệu ra tệp .sql."""
    backup_dir = os.path.join(os.path.dirname(__file__), 'backups')
    os.makedirs(backup_dir, exist_ok=True)

    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_file = os.path.join(backup_dir, f"{DB_NAME}_backup_{timestamp}.sql")

    print(f"[*] Bắt đầu sao lưu cơ sở dữ liệu: {DB_NAME} từ {DB_HOST}:{DB_PORT}...")

    try:
        conn = pymysql.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_USER,
            password=DB_PASSWORD,
            database=DB_NAME,
            charset='utf8mb4',
            cursorclass=pymysql.cursors.DictCursor
        )
        cursor = conn.cursor()

        # Lấy danh sách tất cả các bảng
        cursor.execute("SHOW TABLES")
        tables = [list(row.values())[0] for row in cursor.fetchall()]

        with open(backup_file, 'w', encoding='utf-8') as f:
            f.write(f"-- ========================================================\n")
            f.write(f"-- BACKUP DATABASE: {DB_NAME}\n")
            f.write(f"-- Thời gian sao lưu: {datetime.datetime.now().isoformat()}\n")
            f.write(f"-- Thực hiện bởi: Thành viên 6 (DevOps & Cloud)\n")
            f.write(f"-- ========================================================\n\n")
            f.write("SET FOREIGN_KEY_CHECKS = 0;\n\n")

            for table in tables:
                # 1. Trích xuất DDL CREATE TABLE
                cursor.execute(f"SHOW CREATE TABLE `{table}`")
                create_ddl = cursor.fetchone()['Create Table']
                f.write(f"-- Cấu trúc bảng `{table}`\n")
                f.write(f"DROP TABLE IF EXISTS `{table}`;\n")
                f.write(f"{create_ddl};\n\n")

                # 2. Trích xuất dữ liệu
                cursor.execute(f"SELECT * FROM `{table}`")
                rows = cursor.fetchall()
                if rows:
                    f.write(f"-- Dữ liệu bảng `{table}` ({len(rows)} bản ghi)\n")
                    cols = list(rows[0].keys())
                    cols_str = ", ".join([f"`{c}`" for c in cols])

                    for r in rows:
                        vals = []
                        for val in r.values():
                            if val is None:
                                vals.append("NULL")
                            elif isinstance(val, (int, float)):
                                vals.append(str(val))
                            elif isinstance(val, (datetime.datetime, datetime.date)):
                                vals.append(f"'{val.strftime('%Y-%m-%d %H:%M:%S')}'")
                            else:
                                escaped = str(val).replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n").replace("\r", "\\r")
                                vals.append(f"'{escaped}'")
                        f.write(f"INSERT INTO `{table}` ({cols_str}) VALUES ({', '.join(vals)});\n")
                    f.write("\n")

            f.write("SET FOREIGN_KEY_CHECKS = 1;\n")

        conn.close()
        file_size_kb = os.path.getsize(backup_file) / 1024
        print(f"[+] Sao lưu THÀNH CÔNG!")
        print(f"    -> Tệp sao lưu: {backup_file}")
        print(f"    -> Dung lượng: {file_size_kb:.2f} KB")
        return backup_file

    except Exception as e:
        print(f"[-] Lỗi trong quá trình sao lưu: {str(e)}")
        sys.exit(1)


def health_check():
    """Kiểm tra tình trạng sức khỏe của cơ sở dữ liệu trước buổi demo."""
    print(f"\n[*] Đang kiểm tra sức khỏe cơ sở dữ liệu ({DB_NAME})...")
    try:
        conn = pymysql.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_USER,
            password=DB_PASSWORD,
            database=DB_NAME,
            charset='utf8mb4'
        )
        cursor = conn.cursor()
        cursor.execute("SHOW TABLES")
        tables = [r[0] for r in cursor.fetchall()]
        print(f"    -> Tổng số bảng hiện có: {len(tables)} bảng ({', '.join(tables)})")

        for t in tables:
            cursor.execute(f"SELECT COUNT(*) FROM `{t}`")
            count = cursor.fetchone()[0]
            print(f"       + Bảng `{t}`: {count} bản ghi")

        conn.close()
        print("[+] Kết quả: Hệ thống cơ sở dữ liệu SẴN SÀNG cho Demo!")
    except Exception as e:
        print(f"[-] Lỗi kết nối kiểm tra: {str(e)}")

if __name__ == '__main__':
    backup_database()
    health_check()
