"""
Payment Routes: VietQR Sandbox, VNPAY & Webhook Integration
Thành viên 6: DevOps, Cloud & Extra APIs
"""

import os
import re
import hmac
import hashlib
import uuid
import datetime
import urllib.parse
from functools import wraps
import jwt
from flask import Blueprint, jsonify, request
from app.database import get_db_cursor
from app.config import get_jwt_secret

payment_bp = Blueprint('payment', __name__, url_prefix='/api/payment')

VIETQR_BANK_ID = os.getenv('VIETQR_BANK_ID', 'MB')
VIETQR_ACCOUNT_NO = os.getenv('VIETQR_ACCOUNT_NO', '0987654321')
VIETQR_ACCOUNT_NAME = os.getenv('VIETQR_ACCOUNT_NAME', 'SECONDHAND MARKETPLACE')


def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get('Authorization', '')
        if not auth_header.startswith('Bearer '):
            return jsonify({"status": "error", "message": "Thiếu token xác thực!"}), 401

        token = auth_header.split(" ", 1)[1].strip()
        jwt_secret = get_jwt_secret()
        if not jwt_secret:
            return jsonify({"status": "error", "message": "Thiếu cấu hình JWT_SECRET trên máy chủ!"}), 500

        try:
            payload = jwt.decode(token, jwt_secret, algorithms=['HS256'])
            current_user = {'user_id': payload['user_id'], 'role': payload.get('role', 'user')}
        except jwt.ExpiredSignatureError:
            return jsonify({"status": "error", "message": "Phiên đăng nhập đã hết hạn!"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"status": "error", "message": "Token không hợp lệ!"}), 401

        return f(current_user, *args, **kwargs)

    return decorated


def is_simulation_enabled() -> bool:
    flag = os.getenv('ALLOW_PAYMENT_SIMULATION', '').strip().lower()
    if flag in ('true', '1', 'yes'):
        return True
    if flag in ('false', '0', 'no'):
        return False
    return os.getenv('FLASK_DEBUG', 'false').strip().lower() == 'true'


def verify_webhook_signature(raw_body: bytes, payload: dict) -> bool:
    secret = os.getenv('PAYMENT_WEBHOOK_SECRET', '').strip()
    if not secret:
        return False

    provided_sig = (
        request.headers.get('X-Webhook-Signature')
        or request.headers.get('X-Signature')
        or str(payload.get('secure_hash') or '')
    ).strip()

    if not provided_sig:
        return False

    if provided_sig.lower().startswith('sha256='):
        provided_sig = provided_sig.split('=', 1)[1].strip()

    expected_sig = hmac.new(
        secret.encode('utf-8'),
        raw_body,
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(expected_sig.lower(), provided_sig.lower())


@payment_bp.route('/create-qr', methods=['POST'])
@token_required
def create_vietqr_payment(current_user):
    """Tạo thông tin thanh toán VietQR cho một đơn hàng cụ thể."""
    data = request.get_json() or {}
    order_id = data.get('order_id')

    if not order_id:
        return jsonify({"status": "error", "message": "Thiếu mã đơn hàng order_id!"}), 400

    try:
        with get_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT id, buyer_id, seller_id, total_amount, status
                FROM ORDERS WHERE id = %s
            """, (order_id,))
            order = cursor.fetchone()

            if not order:
                return jsonify({"status": "error", "message": "Không tìm thấy đơn hàng!"}), 404

            if order['buyer_id'] != current_user['user_id'] and current_user['role'] != 'admin':
                return jsonify({"status": "error", "message": "Bạn không có quyền thanh toán đơn hàng này!"}), 403

            if order['status'] == 'cancelled':
                return jsonify({"status": "error", "message": "Đơn hàng đã bị hủy, không thể thanh toán!"}), 400

            if order['status'] in ['confirmed', 'completed']:
                return jsonify({
                    "status": "success",
                    "already_paid": True,
                    "message": "Đơn hàng này đã được thanh toán trước đó!"
                }), 200

            amount = int(round(float(order['total_amount'])))
            tx_code = f"SHP{order['id']}_{uuid.uuid4().hex[:6].upper()}"
            content = f"THANH TOAN DON {order_id} {tx_code}"
            encoded_content = urllib.parse.quote(content)

            qr_url = (
                f"https://img.vietqr.io/image/{VIETQR_BANK_ID}-{VIETQR_ACCOUNT_NO}-compact2.png"
                f"?amount={amount}&addInfo={encoded_content}&accountName={urllib.parse.quote(VIETQR_ACCOUNT_NAME)}"
            )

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
                "simulation_enabled": is_simulation_enabled(),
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
@token_required
def get_payment_status(current_user, order_id):
    """Kiểm tra trạng thái thanh toán của đơn hàng (chỉ chủ đơn / người bán / admin)."""
    user_id = current_user['user_id']
    try:
        with get_db_cursor() as cursor:
            cursor.execute("""
                SELECT
                    o.id AS order_id,
                    o.buyer_id,
                    o.seller_id,
                    o.status AS order_status,
                    p.transaction_code,
                    p.amount,
                    p.status,
                    p.payment_method,
                    p.updated_at
                FROM ORDERS o
                LEFT JOIN PAYMENTS p ON p.order_id = o.id
                WHERE o.id = %s
                ORDER BY p.id DESC LIMIT 1
            """, (order_id,))
            row = cursor.fetchone()

            if not row:
                return jsonify({"status": "error", "message": "Không tìm thấy đơn hàng!"}), 404

            is_participant = row['buyer_id'] == user_id or row['seller_id'] == user_id
            if not is_participant and current_user['role'] != 'admin':
                return jsonify({"status": "error", "message": "Bạn không có quyền xem đơn hàng này!"}), 403

            payment_status = row['status'] or (
                'completed' if row['order_status'] in ('confirmed', 'completed') else 'pending'
            )

            return jsonify({
                "status": "success",
                "data": {
                    "order_id": row['order_id'],
                    "transaction_code": row['transaction_code'],
                    "amount": float(row['amount']) if row['amount'] is not None else None,
                    "status": payment_status,
                    "payment_method": row['payment_method'] or 'vietqr',
                    "order_status": row['order_status'],
                    "updated_at": row['updated_at'].isoformat() if row['updated_at'] else None
                }
            }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@payment_bp.route('/webhook', methods=['POST'])
def payment_webhook():
    """Webhook nhận thông báo giao dịch (bắt buộc chữ ký HMAC-SHA256 & đối chiếu số tiền)."""
    raw_body = request.get_data()
    payload = request.get_json(silent=True) or {}

    if not verify_webhook_signature(raw_body, payload):
        return jsonify({"status": "error", "message": "Chữ ký xác thực webhook không hợp lệ!"}), 401

    raw_text = str(
        payload.get('transaction_code')
        or payload.get('content')
        or payload.get('description')
        or payload.get('addInfo')
        or ''
    ).strip()

    # Trích xuất mã giao dịch SHP<order_id>_<hex> hoặc order_id từ nội dung chuyển khoản
    tx_match = re.search(r'\bSHP\d+_[A-Z0-9]{6}\b', raw_text, re.IGNORECASE)
    extracted_tx_code = tx_match.group(0).upper() if tx_match else None

    order_id = payload.get('order_id')
    if not order_id:
        don_match = re.search(r'\b(?:DON|RM)\s*(\d+)\b', raw_text, re.IGNORECASE)
        if don_match:
            order_id = int(don_match.group(1))

    if not extracted_tx_code and not order_id:
        return jsonify({"status": "error", "message": "Thiếu thông tin nhận diện giao dịch!"}), 400

    raw_amount = payload.get('amount') if payload.get('amount') is not None else payload.get('transferAmount')
    if raw_amount is None:
        return jsonify({"status": "error", "message": "Thiếu số tiền giao dịch (amount)!"}), 400

    try:
        paid_amount = float(raw_amount)
    except (ValueError, TypeError):
        return jsonify({"status": "error", "message": "Số tiền giao dịch không hợp lệ!"}), 400

    try:
        with get_db_cursor(commit=True) as cursor:
            if extracted_tx_code:
                cursor.execute("""
                    SELECT p.id, p.order_id, p.amount, p.status, o.buyer_id, o.status AS order_status
                    FROM PAYMENTS p
                    JOIN ORDERS o ON p.order_id = o.id
                    WHERE p.transaction_code = %s
                    FOR UPDATE
                """, (extracted_tx_code,))
            else:
                cursor.execute("""
                    SELECT p.id, p.order_id, p.amount, p.status, o.buyer_id, o.status AS order_status
                    FROM PAYMENTS p
                    JOIN ORDERS o ON p.order_id = o.id
                    WHERE p.order_id = %s
                    FOR UPDATE
                """, (order_id,))

            payment = cursor.fetchone()
            if not payment:
                return jsonify({"status": "error", "message": "Không tìm thấy giao dịch tương ứng!"}), 404

            if payment['status'] == 'completed':
                return jsonify({"status": "success", "message": "Giao dịch này đã được xác nhận trước đó."}), 200

            if payment['order_status'] == 'cancelled':
                return jsonify({"status": "error", "message": "Đơn hàng đã bị hủy!"}), 400

            expected_amount = float(payment['amount'])
            if paid_amount < expected_amount:
                return jsonify({
                    "status": "error",
                    "message": f"Số tiền thanh toán ({paid_amount}) nhỏ hơn giá trị đơn hàng ({expected_amount})!"
                }), 400

            cursor.execute("""
                UPDATE PAYMENTS
                SET status = 'completed', payment_gateway_response = %s
                WHERE id = %s
            """, (raw_body.decode('utf-8', errors='replace'), payment['id']))

            cursor.execute("""
                UPDATE ORDERS
                SET status = 'confirmed'
                WHERE id = %s AND status = 'pending'
            """, (payment['order_id'],))

        try:
            from main import socketio
            socketio.emit(
                'payment_success',
                {"order_id": payment['order_id'], "status": "completed", "order_status": "confirmed"},
                room=f"user_{payment['buyer_id']}"
            )
        except Exception:
            pass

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
    """Chỉ bật trong môi trường Sandbox/Demo để test luồng thanh toán."""
    if not is_simulation_enabled() and current_user.get('role') != 'admin':
        return jsonify({"status": "error", "message": "Tính năng giả lập thanh toán đã tắt trên môi trường này!"}), 403

    data = request.get_json() or {}
    order_id = data.get('order_id')

    if not order_id:
        return jsonify({"status": "error", "message": "Thiếu mã đơn hàng order_id!"}), 400

    try:
        with get_db_cursor(commit=True) as cursor:
            cursor.execute("SELECT id, buyer_id, total_amount, status FROM ORDERS WHERE id = %s FOR UPDATE", (order_id,))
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