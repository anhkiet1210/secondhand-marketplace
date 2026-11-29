"""Xác thực JWT dùng chung cho các route REST (decorator `token_required`)."""

from functools import wraps
import jwt
from flask import jsonify, request
from app.config import get_jwt_secret


def decode_token(token: str) -> dict:
    """Giải mã JWT. Ném RuntimeError nếu thiếu cấu hình secret, jwt.InvalidTokenError nếu token lỗi."""
    secret = get_jwt_secret()
    if not secret:
        raise RuntimeError("Thiếu cấu hình JWT_SECRET hoặc JWT_SECRET_KEY")
    return jwt.decode(token, secret, algorithms=["HS256"])


def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get('Authorization', '')
        if not auth_header or not auth_header.startswith('Bearer '):
            return jsonify({
                "status": "error",
                "message": "Thiếu token xác thực hoặc sai định dạng Bearer!"
            }), 401

        token = auth_header.split(" ", 1)[1].strip()
        if not token:
            return jsonify({
                "status": "error",
                "message": "Token xác thực không được để trống!"
            }), 401

        jwt_secret = get_jwt_secret()
        if not jwt_secret:
            return jsonify({
                "status": "error",
                "message": "Thiếu cấu hình JWT_SECRET trên máy chủ!"
            }), 500

        try:
            payload = jwt.decode(token, jwt_secret, algorithms=['HS256'])
            user_id = payload.get('user_id')
            if user_id is None:
                return jsonify({
                    "status": "error",
                    "message": "Token không hợp lệ (thiếu thông tin người dùng)!"
                }), 401

            current_user = {
                'user_id': user_id,
                'role': payload.get('role') or 'user'
            }
        except jwt.ExpiredSignatureError:
            return jsonify({
                "status": "error",
                "message": "Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại!"
            }), 401
        except (jwt.InvalidTokenError, KeyError, TypeError):
            return jsonify({
                "status": "error",
                "message": "Token không hợp lệ!"
            }), 401

        return f(current_user, *args, **kwargs)

    return decorated