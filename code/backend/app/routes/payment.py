"""
Payment Routes: VietQR Sandbox, VNPAY & Webhook Integration
Thành viên 6: DevOps, Cloud & Extra APIs
"""

import os
import uuid
import datetime
import urllib.parse
from flask import Blueprint, jsonify, request
from app.database import get_db_cursor
from app.config import get_jwt_secret
from functools import wraps
import jwt

payment_bp = Blueprint('payment', __name__, url_prefix='/api/payment')

# Cấu hình VietQR mặc định
VIETQR_BANK_ID = os.getenv('VIETQR_BANK_ID', 'MB')          # Ngân hàng Quân Đội MBBank
VIETQR_ACCOUNT_NO = os.getenv('VIETQR_ACCOUNT_NO', '0987654321') # STK Demo
VIETQR_ACCOUNT_NAME = os.getenv('VIETQR_ACCOUNT_NAME', 'SECONDHAND MARKETPLACE')

def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get('Authorization')
        if not auth_header or not auth_header.startswith('Bearer '):
            return jsonify({"status": "error", "message": "Thiếu token xác thực!"}), 401
        token = auth_header.split(" ")[1]
        jwt_secret = get_jwt_secret()
        try:
            payload = jwt.decode(token, jwt_secret, algorithms=['HS256'])
            current_user = {'user_id': payload['user_id'], 'role': payload.get('role', 'user')}
        except Exception:
            return jsonify({"status": "error", "message": "Token không hợp lệ hoặc đã hết hạn!"}), 401
        return f(current_user, *args, **kwargs)
    return decorated


@payment_bp.route('/create-qr', methods=['POST'])
@token_required
def create_vietqr_payment(current_user):
    """
    Tạo thông tin thanh toán VietQR cho một đơn hàng cụ thể.
    Sinh link ảnh QR code chuẩn NAPAS 247 tương thích với mọi app ngân hàng.
    """
    data = request.get_json() or {}
    order_id = data.get('order_id')

    if not order_id:
        return jsonify({"status": "error", "message": "Thiếu mã đơn hàng order_id!"}), 400

    try:
        with get_db_cursor(commit=True) as cursor:
            # 1. Kiểm tra đơn hàng có tồn tại và thuộc về user không
            cursor.execute("""
                SELECT id, buyer_id, seller_id, total_amount, status 
                FROM ORDERS WHERE id = %s
            """, (order_id,))
            order = cursor.fetchone()

            if not order:
                return jsonify({"status": "error", "message": "Không tìm thấy đơn hàng!"}), 404

            if order['buyer_id'] != current_user['user_id'] and current_user['role'] != 'admin':
                return jsonify({"status": "error", "message": "Bạn không có quyền thanh toán đơn hàng này!"}), 403

            if order['status'] in ['confirmed', 'completed']:
                return jsonify({"status": "error", "message": "Đơn hàng này đã được thanh toán trước đó!"}), 400

            amount = int(order['total_amount'])
            tx_code = f"SHP{order['id']}_{uuid.uuid4().hex[:6].upper()}"
            content = f"THANH TOAN DON {order_id} {tx_code}"
            encoded_content = urllib.parse.quote(content)

            # Link chuẩn VietQR QuickLink (NAPAS 247)
            qr_url = f"https://img.vietqr.io/image/{VIETQR_BANK_ID}-{VIETQR_ACCOUNT_NO}-compact2.png?amount={amount}&addInfo={encoded_content}&accountName={urllib.parse.quote(VIETQR_ACCOUNT_NAME)}"

            # Ghi nhận vào bảng PAYMENTS
            cursor.execute("""
                INSERT INTO PAYMENTS (order_id, payment_method, transaction_code, amount, status, qr_code_url)
                VALUES (%s, 'vietqr', %s, %s, 'pending', %s)
                ON DUPLICATE KEY UPDATE 
                    transaction_code = VALUES(transaction_code),
                    amount = VALUES(amount),
                    qr_code_url = VALUES(qr_code_url),
                    status = 'pending'
            """, (order_id, tx_code, amount, qr_url))

            return jsonify({
                "status": "success",
                "message": "Tạo mã VietQR thanh toán thành công!",
                "data": {
                    "order_id": order_id,
                    "transaction_code": tx_code,
                    "amount": amount,
                    "bank_id": VIETQR_BANK_ID,
                    "account_no": VIETQR_ACCOUNT_NO,
                    "account_name": VIETQR_ACCOUNT_NAME,
                    "payment_content": content,
                    "qr_url": qr_url
                }
            }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": f"Lỗi tạo giao dịch thanh toán: {str(e)}"}), 500


@payment_bp.route('/status/<int:order_id>', methods=['GET'])
def get_payment_status(order_id):
    """Kiểm tra trạng thái thanh toán của đơn hàng (Polling từ Frontend)."""
    try:
        with get_db_cursor() as cursor:
            cursor.execute("""
                SELECT p.transaction_code, p.amount, p.status, p.payment_method, p.updated_at, o.status as order_status
                FROM PAYMENTS p
                JOIN ORDERS o ON p.order_id = o.id
                WHERE p.order_id = %s
                ORDER BY p.id DESC LIMIT 1
            """, (order_id,))
            payment = cursor.fetchone()

            if not payment:
                return jsonify({"status": "pending", "message": "Chưa có thông tin thanh toán cho đơn hàng này."}), 200

            return jsonify({
                "status": "success",
                "data": payment
            }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@payment_bp.route('/webhook', methods=['POST'])
def payment_webhook():
    """
    Webhook / IPN nhận thông báo giao dịch từ Cổng thanh toán (VietQR / Ngân hàng / VNPAY).
    Tự động đối soát mã giao dịch hoặc nội dung chuyển khoản và kích hoạt trạng thái đơn hàng.
    """
    payload = request.get_json() or {}
    tx_code = payload.get('transaction_code') or payload.get('content') or payload.get('order_id')
    amount = payload.get('amount')
    secure_hash = payload.get('secure_hash') # Chữ ký xác thực

    if not tx_code:
        return jsonify({"status": "error", "message": "Thiếu thông tin nhận diện giao dịch!"}), 400

    try:
        with get_db_cursor(commit=True) as cursor:
            # Tìm giao dịch qua mã tx_code hoặc order_id
            cursor.execute("""
                SELECT id, order_id, amount, status 
                FROM PAYMENTS 
                WHERE transaction_code = %s OR order_id = %s
                LIMIT 1
            """, (str(tx_code), str(tx_code)))
            payment = cursor.fetchone()

            if not payment:
                return jsonify({"status": "error", "message": "Không tìm thấy giao dịch tương ứng!"}), 404

            if payment['status'] == 'completed':
                return jsonify({"status": "success", "message": "Giao dịch này đã được xác nhận trước đó."}), 200

            # Cập nhật trạng thái payment thành completed
            cursor.execute("""
                UPDATE PAYMENTS 
                SET status = 'completed', payment_gateway_response = %s
                WHERE id = %s
            """, (str(payload), payment['id']))

            # Cập nhật trạng thái đơn hàng thành confirmed
            cursor.execute("""
                UPDATE ORDERS 
                SET status = 'confirmed' 
                WHERE id = %s
            """, (payment['order_id'],))

            return jsonify({
                "status": "success",
                "message": f"Đã xác nhận thanh toán thành công cho đơn hàng #{payment['order_id']}!",
                "order_id": payment['order_id']
            }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": f"Lỗi xử lý Webhook: {str(e)}"}), 500


@payment_bp.route('/simulate-success', methods=['POST'])
@token_required
def simulate_payment_success(current_user):
    data = request.get_json() or {}
    order_id = data.get('order_id')

    if not order_id:
        return jsonify({"status": "error", "message": "Thiếu mã đơn hàng order_id!"}), 400

    try:
        with get_db_cursor(commit=True) as cursor:
            cursor.execute("SELECT id, buyer_id, total_amount, status FROM ORDERS WHERE id = %s", (order_id,))
            order = cursor.fetchone()
            if not order:
                return jsonify({"status": "error", "message": "Không tìm thấy đơn hàng!"}), 404

            if order['buyer_id'] != current_user['user_id'] and current_user['role'] != 'admin':
                return jsonify({"status": "error", "message": "Bạn không có quyền thao tác trên đơn hàng này!"}), 403

            if order['status'] in ['confirmed', 'completed', 'cancelled']:
                return jsonify({"status": "error", "message": "Đơn hàng không ở trạng thái chờ thanh toán!"}), 400

            cursor.execute("""
                INSERT INTO PAYMENTS (order_id, payment_method, transaction_code, amount, status)
                VALUES (%s, 'vietqr', %s, %s, 'completed')
                ON DUPLICATE KEY UPDATE status = 'completed'
            """, (order_id, f"SIMULATED_{order_id}_{int(datetime.datetime.now().timestamp())}", order['total_amount']))

            cursor.execute("UPDATE ORDERS SET status = 'confirmed' WHERE id = %s", (order_id,))

            return jsonify({
                "status": "success",
                "message": f"Giả lập thanh toán đơn hàng #{order_id} thành công! Đơn hàng đã chuyển sang trạng thái 'Đã xác nhận'.",
                "order_id": order_id
            }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500