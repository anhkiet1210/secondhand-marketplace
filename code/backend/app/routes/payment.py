"""
Payment Routes: VietQR Sandbox, VNPAY & Webhook Integration
Thành viên 6: DevOps, Cloud & Extra APIs
"""

import os
import re
import json
import hmac
import hashlib
import uuid
import urllib.parse
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from flask import Blueprint, jsonify, request, current_app
from app.database import get_db_cursor
from app.auth import token_required

payment_bp = Blueprint('payment', __name__, url_prefix='/api/payment')


def get_vietqr_config() -> dict:
    """Đọc cấu hình tài khoản VietQR tại thời điểm gọi để tránh rỗng khi import trước load_dotenv()."""
    return {
        "bank_id": os.getenv('VIETQR_BANK_ID', '').strip(),
        "account_no": os.getenv('VIETQR_ACCOUNT_NO', '').strip(),
        "account_name": os.getenv('VIETQR_ACCOUNT_NAME', '').strip(),
    }


def is_simulation_enabled() -> bool:
    flag = os.getenv('ALLOW_PAYMENT_SIMULATION', '').strip().lower()
    if flag in ('true', '1', 'yes'):
        return True
    if flag in ('false', '0', 'no'):
        return False
    return os.getenv('FLASK_DEBUG', 'false').strip().lower() == 'true'


def get_json_dict() -> dict:
    """Đảm bảo payload JSON luôn là dict để tránh lỗi AttributeError khi client gửi kiểu khác."""
    parsed = request.get_json(silent=True)
    return parsed if isinstance(parsed, dict) else {}


def parse_positive_int(value):
    """Kiểm tra và chuyển đổi sang số nguyên dương (loại trừ bool, số <= 0, chuỗi không hợp lệ)."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = int(value)
        if str(parsed) != str(value).strip() and not isinstance(value, int):
            return None
        return parsed if parsed > 0 else None
    except (ValueError, TypeError):
        return None


def parse_positive_decimal(value):
    """Chuyển đổi số tiền sang Decimal hợp lệ, hữu hạn (không NaN/Infinity) và > 0."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        return None

    if not amount.is_finite() or amount <= 0:
        return None
    return amount


def normalize_vnd_amount(amount: Decimal) -> int:
    """Chuẩn hóa số tiền VND về số nguyên bằng làm tròn ROUND_HALF_UP để đồng nhất giữa tạo QR và giả lập."""
    return int(amount.quantize(Decimal('1'), rounding=ROUND_HALF_UP))


def emit_payment_success(buyer_id: int, order_id: int, order_status: str):
    """Phát sự kiện SocketIO payment_success tới người mua và ghi log cảnh báo nếu lỗi."""
    try:
        socketio_ext = current_app.extensions.get('socketio')
        if socketio_ext:
            socketio_ext.emit(
                'payment_success',
                {
                    "order_id": order_id,
                    "status": "completed",
                    "is_paid": True,
                    "order_status": order_status
                },
                room=f"user_{buyer_id}"
            )
    except Exception as exc:
        current_app.logger.warning(
            "Không thể phát sự kiện SocketIO payment_success cho đơn #%s (user_%s): %s",
            order_id, buyer_id, exc
        )


def log_manual_refund_alert(
    reason: str,
    payment: dict,
    paid_amount: Decimal,
    raw_body: bytes,
    extracted_tx_code: str = None,
    expected_amount: Decimal = None,
    extra: dict = None,
):
    """
    Ghi log cảnh báo chuẩn hóa (JSON) khi tiền đã về qua Webhook nhưng cần Admin
    đối soát và hoàn tiền thủ công (đơn đã hủy/đã hoàn tiền, chuyển thiếu hoặc chuyển dư).
    """
    raw_preview = raw_body.decode('utf-8', errors='replace')[:2000]
    alert_data = {
        "event": "MANUAL_REFUND_REQUIRED",
        "reason": reason,
        "order_id": payment.get('order_id'),
        "payment_id": payment.get('id'),
        "buyer_id": payment.get('buyer_id'),
        "transaction_code": payment.get('transaction_code') or extracted_tx_code,
        "order_status": payment.get('order_status'),
        "payment_status": payment.get('status'),
        "paid_amount": str(paid_amount),
        "expected_amount": str(expected_amount) if expected_amount is not None else str(payment.get('amount')),
        "raw_payload": raw_preview,
    }
    if extra:
        alert_data.update(extra)

    current_app.logger.error(
        "[MANUAL_REFUND_REQUIRED] %s",
        json.dumps(alert_data, ensure_ascii=False)
    )

    try:
        with get_db_cursor(commit=True) as audit_cursor:
            audit_cursor.execute(
                """
                INSERT INTO PAYMENT_LOGS (
                    order_id, payment_id, event_type, reason,
                    paid_amount, expected_amount, raw_payload
                )
                VALUES (%s, %s, 'MANUAL_REFUND_REQUIRED', %s, %s, %s, %s)
                """,
                (
                    payment.get('order_id'),
                    payment.get('id'),
                    reason,
                    paid_amount,
                    expected_amount if expected_amount is not None else payment.get('amount'),
                    raw_preview,
                ),
            )
    except Exception as audit_exc:
        current_app.logger.warning("Không thể ghi PAYMENT_LOGS cho đơn #%s: %s", payment.get('order_id'), audit_exc)


def verify_webhook_signature(raw_body: bytes, payload: dict) -> bool:
    """
    Xác thực chữ ký HMAC-SHA256:
    - Ưu tiên HTTP Header (X-Webhook-Signature / X-Signature): tính HMAC trên raw_body.
    - Nếu không có Header mà có secure_hash trong JSON body: loại bỏ secure_hash và chuẩn hóa JSON trước khi băm.
    """
    secret = os.getenv('PAYMENT_WEBHOOK_SECRET', '').strip()
    if not secret:
        return False

    header_sig = (
        request.headers.get('X-Webhook-Signature')
        or request.headers.get('X-Signature')
        or ''
    ).strip()

    if header_sig:
        provided_sig = header_sig
        if provided_sig.lower().startswith('sha256='):
            provided_sig = provided_sig.split('=', 1)[1].strip()
        message_bytes = raw_body
    else:
        body_sig = str(payload.get('secure_hash') or '').strip() if isinstance(payload, dict) else ''
        if not body_sig:
            return False
        provided_sig = body_sig
        if provided_sig.lower().startswith('sha256='):
            provided_sig = provided_sig.split('=', 1)[1].strip()
        canonical_payload = {k: v for k, v in payload.items() if k != 'secure_hash'}
        message_bytes = json.dumps(
            canonical_payload,
            sort_keys=True,
            separators=(',', ':'),
            ensure_ascii=False
        ).encode('utf-8')

    expected_sig = hmac.new(
        secret.encode('utf-8'),
        message_bytes,
        hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(expected_sig.lower(), provided_sig.lower())


@payment_bp.route('/create-qr', methods=['POST'])
@token_required
def create_vietqr_payment(current_user):
    """Tạo thông tin thanh toán VietQR cho một đơn hàng cụ thể."""
    data = get_json_dict()
    order_id = parse_positive_int(data.get('order_id'))

    if not order_id:
        return jsonify({"status": "error", "message": "Mã đơn hàng order_id phải là số nguyên dương!"}), 400

    vietqr = get_vietqr_config()
    if not vietqr["bank_id"] or not vietqr["account_no"]:
        return jsonify({
            "status": "error",
            "message": "Máy chủ chưa cấu hình tài khoản ngân hàng nhận thanh toán (VIETQR_BANK_ID / VIETQR_ACCOUNT_NO)!"
        }), 500

    try:
        with get_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT id, buyer_id, seller_id, total_amount, status
                FROM ORDERS
                WHERE id = %s
                FOR UPDATE
            """, (order_id,))
            order = cursor.fetchone()

            if not order:
                return jsonify({"status": "error", "message": "Không tìm thấy đơn hàng!"}), 404

            if order['buyer_id'] != current_user['user_id'] and current_user['role'] != 'admin':
                return jsonify({"status": "error", "message": "Bạn không có quyền thanh toán đơn hàng này!"}), 403

            if order['status'] == 'cancelled':
                return jsonify({"status": "error", "message": "Đơn hàng đã bị hủy, không thể thanh toán!"}), 400

            cursor.execute("""
                SELECT id, status
                FROM PAYMENTS
                WHERE order_id = %s
                ORDER BY id DESC LIMIT 1
                FOR UPDATE
            """, (order_id,))
            existing_payment = cursor.fetchone()

            if existing_payment and existing_payment['status'] == 'completed':
                return jsonify({
                    "status": "success",
                    "already_paid": True,
                    "message": "Đơn hàng này đã được thanh toán trước đó!"
                }), 200

            if order['status'] == 'completed':
                return jsonify({
                    "status": "error",
                    "message": "Đơn hàng đã hoàn tất, không thể tạo mã thanh toán!"
                }), 400

            order_amount = parse_positive_decimal(order['total_amount'])
            if order_amount is None:
                return jsonify({
                    "status": "error",
                    "message": "Giá trị đơn hàng không hợp lệ (phải lớn hơn 0)!"
                }), 400

            amount = normalize_vnd_amount(order_amount)
            if amount <= 0:
                return jsonify({
                    "status": "error",
                    "message": "Số tiền thanh toán phải lớn hơn 0!"
                }), 400

            tx_code = f"SHP{order['id']}_{uuid.uuid4().hex[:6].upper()}"
            content = f"THANH TOAN DON {order_id} {tx_code}"
            encoded_content = urllib.parse.quote(content)

            qr_url = (
                f"https://img.vietqr.io/image/{vietqr['bank_id']}-{vietqr['account_no']}-compact2.png"
                f"?amount={amount}&addInfo={encoded_content}&accountName={urllib.parse.quote(vietqr['account_name'])}"
            )

            # Cập nhật trực tiếp theo existing_payment['id'] để không sinh dòng trùng kể cả khi thiếu UNIQUE(order_id)
            if existing_payment:
                cursor.execute("""
                    UPDATE PAYMENTS
                    SET payment_method = 'vietqr',
                        transaction_code = %s,
                        amount = %s,
                        status = 'pending',
                        qr_code_url = %s
                    WHERE id = %s
                """, (tx_code, amount, qr_url, existing_payment['id']))
            else:
                cursor.execute("""
                    INSERT INTO PAYMENTS (order_id, payment_method, transaction_code, amount, status, qr_code_url)
                    VALUES (%s, 'vietqr', %s, %s, 'pending', %s)
                """, (order_id, tx_code, amount, qr_url))

            can_simulate = is_simulation_enabled() or (current_user.get('role') == 'admin')

            return jsonify({
                "status": "success",
                "message": "Tạo mã VietQR thanh toán thành công!",
                "simulation_enabled": can_simulate,
                "data": {
                    "order_id": order_id,
                    "transaction_code": tx_code,
                    "amount": amount,
                    "bank_id": vietqr["bank_id"],
                    "account_no": vietqr["account_no"],
                    "account_name": vietqr["account_name"],
                    "payment_content": content,
                    "qr_url": qr_url
                }
            }), 200
    except Exception as e:
        current_app.logger.exception("create_vietqr_payment error: %s", e)
        msg = f"Lỗi tạo giao dịch thanh toán: {e}" if current_app.debug else "Lỗi hệ thống khi tạo giao dịch thanh toán!"
        return jsonify({"status": "error", "message": msg}), 500


@payment_bp.route('/status/<int:order_id>', methods=['GET'])
@token_required
def get_payment_status(current_user, order_id):
    """Kiểm tra trạng thái thanh toán của đơn hàng (chỉ chủ đơn / người bán / admin)."""
    if order_id <= 0:
        return jsonify({"status": "error", "message": "Mã đơn hàng không hợp lệ!"}), 400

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

            payment_status = row['status'] or 'pending'

            return jsonify({
                "status": "success",
                "data": {
                    "order_id": row['order_id'],
                    "transaction_code": row['transaction_code'],
                    "amount": float(row['amount']) if row['amount'] is not None else None,
                    "status": payment_status,
                    "is_paid": payment_status == 'completed',
                    "payment_method": row['payment_method'] or 'vietqr',
                    "order_status": row['order_status'],
                    "updated_at": row['updated_at'].isoformat() if row['updated_at'] else None
                }
            }), 200
    except Exception as e:
        current_app.logger.exception("get_payment_status error: %s", e)
        msg = str(e) if current_app.debug else "Lỗi hệ thống khi kiểm tra trạng thái thanh toán!"
        return jsonify({"status": "error", "message": msg}), 500


@payment_bp.route('/webhook', methods=['POST'])
def payment_webhook():
    """Webhook nhận thông báo giao dịch (bắt buộc chữ ký HMAC-SHA256 & đối chiếu số tiền bằng Decimal)."""
    raw_body = request.get_data()
    payload = get_json_dict()

    if not verify_webhook_signature(raw_body, payload):
        return jsonify({"status": "error", "message": "Chữ ký xác thực webhook không hợp lệ!"}), 401

    raw_text = str(
        payload.get('transaction_code')
        or payload.get('content')
        or payload.get('description')
        or payload.get('addInfo')
        or ''
    ).strip()

    tx_match = re.search(r'\bSHP\d+_[A-Z0-9]{6}\b', raw_text, re.IGNORECASE)
    extracted_tx_code = tx_match.group(0).upper() if tx_match else None

    raw_order_id = payload.get('order_id')
    order_id = None
    explicit_order_id = False
    if raw_order_id is not None:
        order_id = parse_positive_int(raw_order_id)
        if not order_id:
            return jsonify({"status": "error", "message": "order_id trong webhook phải là số nguyên dương!"}), 400
        explicit_order_id = True
    else:
        don_match = re.search(r'\b(?:DON|RM)\s*(\d+)\b', raw_text, re.IGNORECASE)
        if don_match:
            order_id = parse_positive_int(don_match.group(1))

    if not extracted_tx_code and not order_id:
        return jsonify({"status": "error", "message": "Thiếu thông tin nhận diện giao dịch!"}), 400

    raw_amount = payload.get('amount') if payload.get('amount') is not None else payload.get('transferAmount')
    if raw_amount is None:
        return jsonify({"status": "error", "message": "Thiếu số tiền giao dịch (amount)!"}), 400

    paid_amount = parse_positive_decimal(raw_amount)
    if paid_amount is None:
        return jsonify({"status": "error", "message": "Số tiền giao dịch không hợp lệ (phải là số hữu hạn lớn hơn 0)!"}), 400

    alert_kwargs = None
    response_body = None
    status_code = 200
    emit_payload = None

    try:
        with get_db_cursor(commit=True) as cursor:
            if extracted_tx_code:
                cursor.execute("""
                    SELECT p.id, p.order_id, p.transaction_code, p.amount, p.status,
                           o.buyer_id, o.status AS order_status
                    FROM PAYMENTS p
                    JOIN ORDERS o ON p.order_id = o.id
                    WHERE p.transaction_code = %s
                    FOR UPDATE
                """, (extracted_tx_code,))
            else:
                cursor.execute("""
                    SELECT p.id, p.order_id, p.transaction_code, p.amount, p.status,
                           o.buyer_id, o.status AS order_status
                    FROM PAYMENTS p
                    JOIN ORDERS o ON p.order_id = o.id
                    WHERE p.order_id = %s
                    ORDER BY p.id DESC LIMIT 1
                    FOR UPDATE
                """, (order_id,))

            payment = cursor.fetchone()
            if not payment:
                return jsonify({"status": "error", "message": "Không tìm thấy giao dịch tương ứng!"}), 404

            if explicit_order_id and payment['order_id'] != order_id:
                return jsonify({
                    "status": "error",
                    "message": "order_id và transaction_code trong webhook không khớp cùng một đơn hàng!"
                }), 400

            if payment['status'] == 'completed':
                return jsonify({"status": "success", "message": "Giao dịch này đã được xác nhận trước đó."}), 200

            if payment['order_status'] == 'cancelled' or payment['status'] == 'refunded':
                alert_kwargs = {
                    "reason": "webhook_received_for_cancelled_or_refunded_order",
                    "payment": payment,
                    "paid_amount": paid_amount,
                    "raw_body": raw_body,
                    "extracted_tx_code": extracted_tx_code,
                }
                response_body = {
                    "status": "error",
                    "manual_refund_required": True,
                    "message": "Đơn hàng đã bị hủy hoặc đã hoàn tiền! Hệ thống đã ghi log cảnh báo để quản trị viên xử lý hoàn tiền thủ công."
                }
                status_code = 400
            else:
                expected_amount = parse_positive_decimal(payment['amount'])
                if expected_amount is None:
                    return jsonify({"status": "error", "message": "Số tiền yêu cầu của giao dịch không hợp lệ!"}), 400

                if paid_amount < expected_amount:
                    alert_kwargs = {
                        "reason": "underpaid_webhook_amount",
                        "payment": payment,
                        "paid_amount": paid_amount,
                        "raw_body": raw_body,
                        "extracted_tx_code": extracted_tx_code,
                        "expected_amount": expected_amount,
                        "extra": {"shortfall_amount": str(expected_amount - paid_amount)},
                    }
                    response_body = {
                        "status": "error",
                        "manual_refund_required": True,
                        "message": f"Số tiền thanh toán ({paid_amount}) nhỏ hơn giá trị đơn hàng ({expected_amount})! Hệ thống đã ghi log đối soát."
                    }
                    status_code = 400
                else:
                    if paid_amount > expected_amount:
                        alert_kwargs = {
                            "reason": "overpaid_webhook_amount",
                            "payment": payment,
                            "paid_amount": paid_amount,
                            "raw_body": raw_body,
                            "extracted_tx_code": extracted_tx_code,
                            "expected_amount": expected_amount,
                            "extra": {"overpaid_amount": str(paid_amount - expected_amount)},
                        }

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

                    new_order_status = 'confirmed' if payment['order_status'] == 'pending' else payment['order_status']
                    emit_payload = (payment['buyer_id'], payment['order_id'], new_order_status)
                    response_body = {
                        "status": "success",
                        "message": f"Đã xác nhận thanh toán thành công cho đơn hàng #{payment['order_id']}!",
                        "data": {
                            "order_id": payment['order_id'],
                            "status": "completed",
                            "order_status": new_order_status
                        }
                    }
                    status_code = 200

        # --- Đã thoát transaction và nhả khóa FOR UPDATE ---
        if alert_kwargs:
            log_manual_refund_alert(**alert_kwargs)

        if emit_payload:
            emit_payment_success(*emit_payload)

        return jsonify(response_body), status_code
    except Exception as e:
        current_app.logger.exception("payment_webhook error: %s", e)
        msg = f"Lỗi xử lý webhook thanh toán: {e}" if current_app.debug else "Lỗi hệ thống khi xử lý webhook thanh toán!"
        return jsonify({"status": "error", "message": msg}), 500

@payment_bp.route('/simulate-success', methods=['POST'])
@token_required
def simulate_payment_success(current_user):
    """Giả lập thanh toán VietQR thành công (dành cho môi trường sandbox/debug hoặc Admin)."""
    is_admin = (current_user.get('role') == 'admin')
    if not is_simulation_enabled() and not is_admin:
        return jsonify({
            "status": "error",
            "message": "Tính năng giả lập thanh toán đang bị tắt trên máy chủ!"
        }), 403

    data = get_json_dict()
    order_id = parse_positive_int(data.get('order_id'))
    if not order_id:
        return jsonify({"status": "error", "message": "Mã đơn hàng order_id phải là số nguyên dương!"}), 400

    try:
        with get_db_cursor(commit=True) as cursor:
            cursor.execute("""
                SELECT id, buyer_id, seller_id, total_amount, status
                FROM ORDERS
                WHERE id = %s
                FOR UPDATE
            """, (order_id,))
            order = cursor.fetchone()

            if not order:
                return jsonify({"status": "error", "message": "Không tìm thấy đơn hàng!"}), 404

            if order['buyer_id'] != current_user['user_id'] and not is_admin:
                return jsonify({"status": "error", "message": "Bạn không có quyền thao tác đơn hàng này!"}), 403

            if order['status'] == 'cancelled':
                return jsonify({"status": "error", "message": "Đơn hàng đã bị hủy, không thể thanh toán!"}), 400

            order_amount = parse_positive_decimal(order['total_amount'])
            if order_amount is None:
                return jsonify({"status": "error", "message": "Giá trị đơn hàng không hợp lệ (phải lớn hơn 0)!"}), 400

            amount = normalize_vnd_amount(order_amount)
            if amount <= 0:
                return jsonify({"status": "error", "message": "Số tiền thanh toán phải lớn hơn 0!"}), 400

            cursor.execute("""
                SELECT id, status, transaction_code
                FROM PAYMENTS
                WHERE order_id = %s
                ORDER BY id DESC LIMIT 1
                FOR UPDATE
            """, (order_id,))
            existing_payment = cursor.fetchone()

            if existing_payment and existing_payment['status'] == 'completed':
                return jsonify({
                    "status": "success",
                    "already_paid": True,
                    "message": "Đơn hàng này đã được thanh toán trước đó!"
                }), 200

            if existing_payment and existing_payment['status'] == 'refunded':
                return jsonify({
                    "status": "error",
                    "message": "Giao dịch này đã được hoàn tiền, không thể giả lập thanh toán lại!"
                }), 400

            if order['status'] == 'completed':
                return jsonify({"status": "error", "message": "Đơn hàng đã hoàn tất!"}), 400

            sim_note = json.dumps({"simulated": True, "by_user_id": current_user['user_id']})
            if existing_payment:
                tx_code = existing_payment['transaction_code']
                cursor.execute("""
                    UPDATE PAYMENTS
                    SET status = 'completed',
                        amount = %s,
                        payment_gateway_response = %s
                    WHERE id = %s
                """, (amount, sim_note, existing_payment['id']))
            else:
                tx_code = f"SHP{order['id']}_SIM{uuid.uuid4().hex[:3].upper()}"
                cursor.execute("""
                    INSERT INTO PAYMENTS (
                        order_id, payment_method, transaction_code, amount, status, payment_gateway_response
                    )
                    VALUES (%s, 'vietqr', %s, %s, 'completed', %s)
                """, (order_id, tx_code, amount, sim_note))

            cursor.execute("""
                UPDATE ORDERS
                SET status = 'confirmed'
                WHERE id = %s AND status = 'pending'
            """, (order_id,))

            new_order_status = 'confirmed' if order['status'] == 'pending' else order['status']

        emit_payment_success(order['buyer_id'], order_id, new_order_status)

        return jsonify({
            "status": "success",
            "message": f"Giả lập thanh toán thành công cho đơn hàng #{order_id}!",
            "data": {
                "order_id": order_id,
                "transaction_code": tx_code,
                "status": "completed",
                "is_paid": True,
                "order_status": new_order_status
            }
        }), 200
    except Exception as e:
        current_app.logger.exception("simulate_payment_success error: %s", e)
        msg = f"Lỗi giả lập thanh toán: {e}" if current_app.debug else "Lỗi hệ thống khi giả lập thanh toán!"
        return jsonify({"status": "error", "message": msg}), 500