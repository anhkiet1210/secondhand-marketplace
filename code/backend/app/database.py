"""
Database Connection Pooling & Lifecycle Management
Thành viên 6: DevOps, Cloud & Extra APIs
Sử dụng DBUtils.PooledDB để tối ưu kết nối đồng thời (High Concurrency),
ngăn ngừa lỗi 'Too many connections', timeout và đơ web khi nhiều người truy cập.
"""

import os
from contextlib import contextmanager
from dotenv import load_dotenv
import pymysql
import pymysql.cursors
from dbutils.pooled_db import PooledDB

# Tải cấu hình môi trường từ tệp .env gần nhất
env_file = os.path.join(os.path.dirname(__file__), '../.env')
if os.path.exists(env_file):
    load_dotenv(env_file)
else:
    load_dotenv()

# Cấu hình Pool từ biến môi trường
DB_HOST = os.getenv('DB_HOST', '127.0.0.1')
DB_PORT = int(os.getenv('DB_PORT', 3306))
DB_USER = os.getenv('DB_USER', 'root')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')
DB_NAME = os.getenv('DB_NAME', 'secondhand_marketplace_db')

_pool = None


def get_db_pool():
    """Khởi tạo Lazy Connection Pool để đảm bảo biến môi trường đã nạp đầy đủ."""
    global _pool
    if _pool is None:
        _pool = PooledDB(
            creator=pymysql,
            mincached=int(os.getenv('DB_POOL_MIN', 2)),
            maxcached=int(os.getenv('DB_POOL_MAX_CACHED', 10)),
            maxconnections=int(os.getenv('DB_POOL_MAX_CONN', 30)),
            blocking=True,
            maxusage=None,
            setsession=['SET AUTOCOMMIT = 1'],
            ping=7,  # Kiểm tra ping trước khi cấp connection, tự reconnect nếu đứt
            host=os.getenv('DB_HOST', '127.0.0.1'),
            port=int(os.getenv('DB_PORT', 3306)),
            user=os.getenv('DB_USER', 'root'),
            password=os.getenv('DB_PASSWORD', ''),
            database=os.getenv('DB_NAME', 'secondhand_marketplace_db'),
            charset='utf8mb4',
            cursorclass=pymysql.cursors.DictCursor
        )
    return _pool


def get_db_connection():
    """Lấy 1 kết nối tái sử dụng từ Connection Pool (mặc định AUTOCOMMIT = 1)."""
    return get_db_pool().connection()


@contextmanager
def get_db_transaction():
    """
    Mở transaction tường minh (BEGIN ... COMMIT/ROLLBACK) cho các luồng ghi nhiều bước
    hoặc sử dụng SELECT ... FOR UPDATE. Luôn khôi phục AUTOCOMMIT = 1 trước khi trả về Pool.
    """
    conn = get_db_connection()
    try:
        conn.begin()
        with conn.cursor() as cursor:
            yield conn, cursor
        conn.commit()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
        raise
    finally:
        try:
            conn.autocommit(True)
        except Exception:
            pass
        conn.close()


@contextmanager
def get_db_cursor(commit=False):
    """
    Context manager an toàn: Tự động mở transaction khi commit=True,
    trả kết nối về Pool và rollback nếu có exception.
    """
    conn = get_db_connection()
    try:
        if commit:
            conn.begin()
        with conn.cursor() as cursor:
            yield cursor
        if commit:
            conn.commit()
    except Exception:
        if commit:
            try:
                conn.rollback()
            except Exception:
                pass
        raise
    finally:
        if commit:
            try:
                conn.autocommit(True)
            except Exception:
                pass
        conn.close()