"""Cấu hình dùng chung cho backend."""

import os


def get_jwt_secret():
    """
    Trả về khóa bí mật dùng để ký và xác thực JWT.

    Tên biến chuẩn là JWT_SECRET. JWT_SECRET_KEY vẫn được chấp nhận để các tệp
    .env cũ (tạo theo README trước đây) không bị hỏng.
    Đọc từ môi trường tại thời điểm gọi để luôn nhận giá trị mới nhất
    (sau load_dotenv() hoặc khi test đặt biến môi trường).
    """
    return os.getenv('JWT_SECRET') or os.getenv('JWT_SECRET_KEY')
