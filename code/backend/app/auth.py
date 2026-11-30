"""Xác thực JWT dùng chung cho các route REST (decorator `token_required`)."""

from functools import wraps
import jwt
from flask import current_app, g, jsonify, request

from app.config import get_jwt_secret
from app.database import get_db_cursor

def decode_token(token: str) -> dict:
    """Giải mã JWT. Ném RuntimeError nếu thiếu cấu hình secret, jwt.InvalidTokenError nếu token lỗi."""
    secret = get_jwt_secret()
    if not secret:
        raise RuntimeError("Thiếu cấu hình JWT_SECRET hoặc JWT_SECRET_KEY")
    return jwt.decode(token, secret, algorithms=["HS256"])


def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return jsonify({"message": "Thiếu token xác thực!"}), 401

        token = auth_header.split(" ", 1)[1].strip()
        if not token:
            return jsonify({"message": "Token xác thực không hợp lệ!"}), 401

        jwt_secret = get_jwt_secret()
        if not jwt_secret:
            return jsonify({"message": "Thiếu cấu hình JWT_SECRET trên máy chủ!"}), 500

        try:
            payload = jwt.decode(token, jwt_secret, algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            return jsonify({"message": "Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại!"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"message": "Token không hợp lệ!"}), 401

        user_id = payload.get("user_id")
        if not user_id:
            return jsonify({"message": "Token thiếu thông tin người dùng!"}), 401

        try:
            with get_db_cursor() as cursor:
                cursor.execute(
                    "SELECT id, role, is_active FROM USERS WHERE id = %s",
                    (user_id,),
                )
                db_user = cursor.fetchone()
        except Exception as exc:
            current_app.logger.exception("token_required DB lookup failed: %s", exc)
            return jsonify({"message": "Lỗi xác thực tài khoản!"}), 500

        if not db_user or not db_user.get("is_active"):
            return jsonify({
                "message": "Tài khoản không tồn tại hoặc đã bị vô hiệu hóa!"
            }), 401

        current_user = {
            "user_id": db_user["id"],
            "id": db_user["id"],
            "role": db_user["role"],
            "is_active": bool(db_user["is_active"]),
        }
        g.current_user = current_user
        request.user = current_user

        return f(current_user, *args, **kwargs)

    return decorated