"""
CLI tạo mới hoặc nâng quyền tài khoản Quản trị viên (Admin).

Cách chạy từ thư mục code/backend (đã kích hoạt venv):
    python ../../scripts/create_admin.py

Hoặc truyền qua biến môi trường (không cần nhập tay):
    ADMIN_EMAIL=admin@example.com ADMIN_PASSWORD=MatKhauManh123 python ../../scripts/create_admin.py
"""

import getpass
import os
import re
import sys
from pathlib import Path

import bcrypt
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "code" / "backend"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env")

from app.database import get_db_transaction  # noqa: E402

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def prompt_credentials():
    email = (os.getenv("ADMIN_EMAIL") or input("Email Admin: ")).strip().lower()
    if not email or not EMAIL_REGEX.match(email):
        raise ValueError("Email không hợp lệ!")

    password = os.getenv("ADMIN_PASSWORD")
    if not password:
        password = getpass.getpass("Mật khẩu Admin (tối thiểu 6 ký tự): ")
        confirm = getpass.getpass("Nhập lại mật khẩu Admin: ")
        if password != confirm:
            raise ValueError("Mật khẩu xác nhận không khớp!")

    if len(password) < 6:
        raise ValueError("Mật khẩu phải có ít nhất 6 ký tự!")

    default_name = os.getenv("ADMIN_FULL_NAME", "").strip()
    if not default_name and not os.getenv("ADMIN_EMAIL"):
        default_name = input("Họ tên hiển thị [Quản trị viên]: ").strip()
    full_name = default_name or "Quản trị viên"

    phone = os.getenv("ADMIN_PHONE", "").strip() or None
    return email, password, full_name, phone


def upsert_admin(email: str, password: str, full_name: str, phone: str | None):
    hashed_pw = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    with get_db_transaction() as (_conn, cursor):
        cursor.execute(
            "SELECT id, role, is_active FROM USERS WHERE email = %s FOR UPDATE",
            (email,),
        )
        existing = cursor.fetchone()

        if existing:
            cursor.execute(
                """
                UPDATE USERS
                SET password_hash = %s,
                    full_name = %s,
                    phone = COALESCE(%s, phone),
                    role = 'admin',
                    is_active = 1
                WHERE id = %s
                """,
                (hashed_pw, full_name, phone, existing["id"]),
            )
            return existing["id"], "updated"

        cursor.execute(
            """
            INSERT INTO USERS (email, password_hash, full_name, phone, role, is_active)
            VALUES (%s, %s, %s, %s, 'admin', 1)
            """,
            (email, hashed_pw, full_name, phone),
        )
        return cursor.lastrowid, "created"


def main():
    try:
        email, password, full_name, phone = prompt_credentials()
        user_id, action = upsert_admin(email, password, full_name, phone)
        verb = "Đã tạo tài khoản Admin mới" if action == "created" else "Đã cập nhật & nâng quyền Admin"
        print(f"[OK] {verb}: id={user_id}, email={email}, role=admin, is_active=1")
    except ValueError as exc:
        print(f"[LỖI DỮ LIỆU] {exc}", file=sys.stderr)
        sys.exit(1)
    except Exception as exc:
        print(f"[LỖI HỆ THỐNG] Không thể tạo tài khoản Admin: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()