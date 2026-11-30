"""
Chat Routes & WebSockets (Socket.IO)
Thành viên 6: DevOps, Cloud & Extra APIs
Cung cấp tính năng Chat thời gian thực giữa Người mua và Người bán
"""

import datetime
import logging
from flask import Blueprint, current_app, jsonify, request
from flask_socketio import emit, join_room

from app.auth import decode_token, token_required
from app.database import get_db_cursor

chat_bp = Blueprint('chat', __name__, url_prefix='/api/chat')
logger = logging.getLogger(__name__)


def parse_positive_int(value):
    """Kiểm tra và chuyển đổi sang số nguyên dương (loại trừ bool, số <= 0, float, chuỗi lỗi)."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = int(value)
        if str(parsed) != str(value).strip() and not isinstance(value, int):
            return None
        return parsed if parsed > 0 else None
    except (ValueError, TypeError):
        return None


def get_room_id(user1_id, user2_id):
    """Tạo Room ID duy nhất và đối xứng giữa 2 người dùng."""
    u1, u2 = sorted([int(user1_id), int(user2_id)])
    return f"chat_{u1}_{u2}"


# Được gán trong register_socket_events() để route REST có thể đẩy sự kiện realtime.
_socketio = None


def push_new_message(msg_data):
    """
    Đẩy tin nhắn mới tới người nhận theo thời gian thực qua phòng riêng user_<receiver_id>.
    Lỗi realtime không được làm hỏng việc gửi tin (tin đã lưu vào DB).
    """
    if _socketio is None:
        return
    try:
        _socketio.emit('new_message_notification', msg_data, to=f"user_{msg_data['receiver_id']}")
    except Exception as exc:
        logger.warning("Không thể đẩy tin nhắn realtime tới user_%s: %s", msg_data.get('receiver_id'), exc)


@chat_bp.route('/conversations', methods=['GET'])
@token_required
def get_conversations(current_user):
    """
    Lấy danh sách các cuộc hội thoại gần đây của người dùng hiện tại,
    kèm theo tin nhắn mới nhất và số tin nhắn chưa đọc.
    """
    my_id = current_user['user_id']
    try:
        with get_db_cursor() as cursor:
            cursor.execute("""
                SELECT
                    partner.id AS partner_id,
                    partner.full_name AS partner_name,
                    partner.email AS partner_email,
                    last_msg.content AS last_message,
                    last_msg.created_at AS last_time,
                    COALESCE(unread.count, 0) AS unread_count
                FROM USERS partner
                JOIN (
                    SELECT
                        CASE WHEN sender_id = %s THEN receiver_id ELSE sender_id END AS other_user_id,
                        MAX(id) AS max_id
                    FROM MESSAGES
                    WHERE sender_id = %s OR receiver_id = %s
                    GROUP BY other_user_id
                ) recent ON partner.id = recent.other_user_id
                JOIN MESSAGES last_msg ON last_msg.id = recent.max_id
                LEFT JOIN (
                    SELECT sender_id, COUNT(*) AS count
                    FROM MESSAGES
                    WHERE receiver_id = %s AND is_read = FALSE
                    GROUP BY sender_id
                ) unread ON unread.sender_id = partner.id
                ORDER BY last_msg.created_at DESC, last_msg.id DESC
            """, (my_id, my_id, my_id, my_id))
            conversations = cursor.fetchall()

            for conv in conversations:
                ts = conv.get('last_time')
                if ts:
                    formatted = ts.strftime('%Y-%m-%d %H:%M:%S')
                    conv['last_time'] = formatted
                    conv['last_message_time'] = formatted
                else:
                    conv['last_message_time'] = None

            return jsonify({
                "status": "success",
                "conversations": conversations
            }), 200
    except Exception as exc:
        current_app.logger.exception("get_conversations error: %s", exc)
        return jsonify({"status": "error", "message": "Lỗi hệ thống"}), 500


@chat_bp.route('/history/<partner_id>', methods=['GET'])
@token_required
def get_chat_history(current_user, partner_id):
    """Lấy toàn bộ lịch sử tin nhắn giữa người dùng hiện tại và đối tác."""
    my_id = current_user['user_id']
    parsed_partner_id = parse_positive_int(partner_id)
    if not parsed_partner_id:
        return jsonify({"status": "error", "message": "partner_id phải là số nguyên dương hợp lệ!"}), 400

    try:
        with get_db_cursor(commit=True) as cursor:
            cursor.execute("SELECT id, full_name, email, role FROM USERS WHERE id = %s", (parsed_partner_id,))
            partner = cursor.fetchone()
            if not partner:
                return jsonify({"status": "error", "message": "Không tìm thấy người dùng đối tác!"}), 404

            cursor.execute("""
                UPDATE MESSAGES
                SET is_read = TRUE
                WHERE sender_id = %s AND receiver_id = %s AND is_read = FALSE
            """, (parsed_partner_id, my_id))

            cursor.execute("""
                SELECT
                    m.id, m.sender_id, m.receiver_id, m.content, m.is_read, m.created_at,
                    m.product_id, p.title AS product_title, p.price AS product_price
                FROM MESSAGES m
                LEFT JOIN PRODUCTS p ON m.product_id = p.id
                WHERE (m.sender_id = %s AND m.receiver_id = %s)
                   OR (m.sender_id = %s AND m.receiver_id = %s)
                ORDER BY m.created_at ASC, m.id ASC
            """, (my_id, parsed_partner_id, parsed_partner_id, my_id))
            messages = cursor.fetchall()

            for msg in messages:
                if msg.get('created_at'):
                    msg['created_at'] = msg['created_at'].strftime('%Y-%m-%d %H:%M:%S')
                if msg.get('product_price') is not None:
                    msg['product_price'] = float(msg['product_price'])

            return jsonify({
                "status": "success",
                "partner": partner,
                "messages": messages
            }), 200
    except Exception as exc:
        current_app.logger.exception("get_chat_history error: %s", exc)
        return jsonify({"status": "error", "message": "Lỗi hệ thống"}), 500


@chat_bp.route('/read/<partner_id>', methods=['PATCH', 'POST'])
@token_required
def mark_messages_as_read(current_user, partner_id):
    """Đánh dấu toàn bộ tin nhắn từ đối tác gửi tới người dùng hiện tại là đã đọc."""
    my_id = current_user['user_id']
    parsed_partner_id = parse_positive_int(partner_id)
    if not parsed_partner_id:
        return jsonify({"status": "error", "message": "partner_id phải là số nguyên dương hợp lệ!"}), 400

    try:
        with get_db_cursor(commit=True) as cursor:
            cursor.execute("SELECT id FROM USERS WHERE id = %s", (parsed_partner_id,))
            if not cursor.fetchone():
                return jsonify({"status": "error", "message": "Không tìm thấy người dùng đối tác!"}), 404

            cursor.execute("""
                UPDATE MESSAGES
                SET is_read = TRUE
                WHERE sender_id = %s AND receiver_id = %s AND is_read = FALSE
            """, (parsed_partner_id, my_id))
            marked_count = cursor.rowcount

            cursor.execute("""
                SELECT COUNT(*) AS total_unread
                FROM MESSAGES
                WHERE receiver_id = %s AND is_read = FALSE
            """, (my_id,))
            row = cursor.fetchone() or {}

        return jsonify({
            "status": "success",
            "marked_count": marked_count,
            "total_unread": int(row.get('total_unread', 0))
        }), 200
    except Exception as exc:
        current_app.logger.exception("mark_messages_as_read error: %s", exc)
        return jsonify({"status": "error", "message": "Lỗi hệ thống"}), 500


@chat_bp.route('/send', methods=['POST'])
@token_required
def send_message_api(current_user):
    """API gửi tin nhắn (dành cho HTTP REST hoặc client fallback)."""
    raw_json = request.get_json(silent=True)
    data = raw_json if isinstance(raw_json, dict) else {}

    receiver_id = parse_positive_int(data.get('receiver_id'))
    content = (str(data.get('content') or '')).strip()
    raw_product_id = data.get('product_id')

    if not receiver_id:
        return jsonify({"status": "error", "message": "receiver_id phải là số nguyên dương hợp lệ!"}), 400

    if not content:
        return jsonify({"status": "error", "message": "Vui lòng nhập nội dung tin nhắn!"}), 400

    product_id = None
    if raw_product_id is not None and str(raw_product_id).strip() != '':
        product_id = parse_positive_int(raw_product_id)
        if not product_id:
            return jsonify({"status": "error", "message": "product_id phải là số nguyên dương hợp lệ!"}), 400

    if receiver_id == current_user['user_id']:
        return jsonify({"status": "error", "message": "Không thể gửi tin nhắn cho chính mình!"}), 400

    try:
        with get_db_cursor(commit=True) as cursor:
            cursor.execute("SELECT id FROM USERS WHERE id = %s", (receiver_id,))
            if not cursor.fetchone():
                return jsonify({"status": "error", "message": "Không tìm thấy người nhận!"}), 404

            if product_id is not None:
                cursor.execute("SELECT id FROM PRODUCTS WHERE id = %s", (product_id,))
                if not cursor.fetchone():
                    return jsonify({"status": "error", "message": "Không tìm thấy sản phẩm đính kèm!"}), 404

            cursor.execute("""
                INSERT INTO MESSAGES (sender_id, receiver_id, product_id, content)
                VALUES (%s, %s, %s, %s)
            """, (current_user['user_id'], receiver_id, product_id, content))
            msg_id = cursor.lastrowid

            cursor.execute("""
                SELECT m.id, m.sender_id, m.receiver_id, m.content, m.created_at, m.product_id,
                       u.full_name AS sender_name
                FROM MESSAGES m
                JOIN USERS u ON u.id = m.sender_id
                WHERE m.id = %s
            """, (msg_id,))
            new_msg = cursor.fetchone()
            if new_msg and new_msg.get('created_at'):
                new_msg['created_at'] = new_msg['created_at'].strftime('%Y-%m-%d %H:%M:%S')

        push_new_message(new_msg)

        return jsonify({
            "status": "success",
            "message": "Đã gửi tin nhắn thành công!",
            "data": new_msg
        }), 201
    except Exception as exc:
        current_app.logger.exception("send_message_api error: %s", exc)
        return jsonify({"status": "error", "message": "Lỗi hệ thống"}), 500


def register_socket_events(socketio):
    """Đăng ký các sự kiện WebSocket Socket.IO đã xác thực JWT."""
    global _socketio
    _socketio = socketio
    connected_users = {}

    @socketio.on('connect')
    def handle_connect(auth=None):
        token = None
        if isinstance(auth, dict) and auth.get('token'):
            token = auth.get('token')
        elif request.args.get('token'):
            token = request.args.get('token')

        if not token:
            return False

        if token.startswith('Bearer '):
            token = token.split(' ', 1)[1].strip()

        try:
            payload = decode_token(token)
            user_id = parse_positive_int(payload.get('user_id'))
            if not user_id:
                return False

            connected_users[request.sid] = user_id
            join_room(f"user_{user_id}")
        except Exception:
            return False

    @socketio.on('disconnect')
    def handle_disconnect():
        connected_users.pop(request.sid, None)

    @socketio.on('join_user_room')
    def handle_join_user_room(data=None):
        user_id = connected_users.get(request.sid)
        if user_id:
            room = f"user_{user_id}"
            join_room(room)
            emit('room_joined', {"room": room, "status": "success"})

    @socketio.on('join_chat')
    def handle_join_chat(data):
        user1 = connected_users.get(request.sid)
        user2 = parse_positive_int(data.get('partner_id')) if isinstance(data, dict) else None
        if user1 and user2:
            room = get_room_id(user1, user2)
            join_room(room)
            emit('chat_ready', {"room": room, "status": "connected"}, room=room)

    @socketio.on('send_realtime_message')
    def handle_send_realtime_message(data):
        sender_id = connected_users.get(request.sid)
        if not sender_id or not isinstance(data, dict):
            return

        receiver_id = parse_positive_int(data.get('receiver_id'))
        content = (str(data.get('content') or '')).strip()
        raw_product_id = data.get('product_id')

        if not receiver_id or not content:
            emit('error_message', {"message": "Dữ liệu tin nhắn không hợp lệ!"})
            return

        product_id = None
        if raw_product_id is not None and str(raw_product_id).strip() != '':
            product_id = parse_positive_int(raw_product_id)
            if not product_id:
                emit('error_message', {"message": "product_id không hợp lệ!"})
                return

        if receiver_id == sender_id:
            emit('error_message', {"message": "Không thể gửi tin nhắn cho chính mình!"})
            return

        try:
            with get_db_cursor(commit=True) as cursor:
                cursor.execute("SELECT id FROM USERS WHERE id = %s", (receiver_id,))
                if not cursor.fetchone():
                    emit('error_message', {"message": "Không tìm thấy người nhận!"})
                    return

                if product_id is not None:
                    cursor.execute("SELECT id FROM PRODUCTS WHERE id = %s", (product_id,))
                    if not cursor.fetchone():
                        emit('error_message', {"message": "Không tìm thấy sản phẩm đính kèm!"})
                        return

                cursor.execute("""
                    INSERT INTO MESSAGES (sender_id, receiver_id, product_id, content)
                    VALUES (%s, %s, %s, %s)
                """, (sender_id, receiver_id, product_id, content))
                msg_id = cursor.lastrowid

                msg_data = {
                    "id": msg_id,
                    "sender_id": sender_id,
                    "receiver_id": receiver_id,
                    "content": content,
                    "product_id": product_id,
                    "created_at": datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                }

            room = get_room_id(sender_id, receiver_id)
            emit('receive_message', msg_data, room=room)
            emit('new_message_notification', msg_data, room=f"user_{receiver_id}")
        except Exception as exc:
            current_app.logger.exception("handle_send_realtime_message error: %s", exc)
            emit('error_message', {"message": "Lỗi hệ thống khi gửi tin nhắn!"})