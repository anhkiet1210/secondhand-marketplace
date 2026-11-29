"""
Chat Routes & WebSockets (Socket.IO)
Thành viên 6: DevOps, Cloud & Extra APIs
Cung cấp tính năng Chat thời gian thực giữa Người mua và Người bán
"""

import os
import datetime
from flask import Blueprint, jsonify, request
from flask_socketio import emit, join_room, leave_room
from app.database import get_db_cursor
from app.config import get_jwt_secret
from functools import wraps
import jwt

chat_bp = Blueprint('chat', __name__, url_prefix='/api/chat')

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
    except Exception as e:
        print(f"Cảnh báo: không thể đẩy tin nhắn realtime: {e}")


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
            # Truy vấn danh sách đối tác chat và tin nhắn cuối cùng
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
                ORDER BY last_msg.created_at DESC
            """, (my_id, my_id, my_id, my_id))
            conversations = cursor.fetchall()

            for conv in conversations:
                if conv.get('last_time'):
                    conv['last_time'] = conv['last_time'].strftime('%Y-%m-%d %H:%M:%S')

            return jsonify({
                "status": "success",
                "conversations": conversations
            }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@chat_bp.route('/history/<int:partner_id>', methods=['GET'])
@token_required
def get_chat_history(current_user, partner_id):
    """Lấy toàn bộ lịch sử tin nhắn giữa người dùng hiện tại và đối tác."""
    my_id = current_user['user_id']
    try:
        with get_db_cursor(commit=True) as cursor:
            # 1. Đánh dấu các tin nhắn gửi tới mình là đã đọc
            cursor.execute("""
                UPDATE MESSAGES 
                SET is_read = TRUE 
                WHERE sender_id = %s AND receiver_id = %s AND is_read = FALSE
            """, (partner_id, my_id))

            # 2. Lấy thông tin đối tác
            cursor.execute("SELECT id, full_name, email, role FROM USERS WHERE id = %s", (partner_id,))
            partner = cursor.fetchone()
            if not partner:
                return jsonify({"status": "error", "message": "Không tìm thấy người dùng đối tác!"}), 404

            # 3. Lấy lịch sử tin nhắn
            cursor.execute("""
                SELECT 
                    m.id, m.sender_id, m.receiver_id, m.content, m.is_read, m.created_at,
                    m.product_id, p.title as product_title, p.price as product_price
                FROM MESSAGES m
                LEFT JOIN PRODUCTS p ON m.product_id = p.id
                WHERE (m.sender_id = %s AND m.receiver_id = %s)
                   OR (m.sender_id = %s AND m.receiver_id = %s)
                ORDER BY m.created_at ASC
            """, (my_id, partner_id, partner_id, my_id))
            messages = cursor.fetchall()

            for msg in messages:
                if msg.get('created_at'):
                    msg['created_at'] = msg['created_at'].strftime('%Y-%m-%d %H:%M:%S')

            return jsonify({
                "status": "success",
                "partner": partner,
                "messages": messages
            }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

@chat_bp.route('/send', methods=['POST'])
@token_required
def send_message_api(current_user):
    """API gửi tin nhắn (dành cho HTTP REST hoặc client fallback)."""
    data = request.get_json() or {}
    receiver_id = data.get('receiver_id')
    content = (data.get('content') or '').strip()
    product_id = data.get('product_id')

    if not receiver_id or not content:
        return jsonify({"status": "error", "message": "Vui lòng nhập người nhận và nội dung tin nhắn!"}), 400

    if int(receiver_id) == current_user['user_id']:
        return jsonify({"status": "error", "message": "Không thể gửi tin nhắn cho chính mình!"}), 400

    try:
        with get_db_cursor(commit=True) as cursor:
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
            if new_msg.get('created_at'):
                new_msg['created_at'] = new_msg['created_at'].strftime('%Y-%m-%d %H:%M:%S')

        # Đẩy realtime tới người nhận sau khi DB đã commit thành công
        push_new_message(new_msg)

        return jsonify({
            "status": "success",
            "message": "Đã gửi tin nhắn thành công!",
            "data": new_msg
        }), 201
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500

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
            token = token.split(' ')[1]

        jwt_secret = get_jwt_secret()
        try:
            payload = jwt.decode(token, jwt_secret, algorithms=['HS256'])
            user_id = payload.get('user_id')
            if not user_id:
                return False

            connected_users[request.sid] = int(user_id)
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
        user2 = data.get('partner_id') if isinstance(data, dict) else None
        if user1 and user2:
            room = get_room_id(user1, user2)
            join_room(room)
            emit('chat_ready', {"room": room, "status": "connected"}, room=room)

    @socketio.on('send_realtime_message')
    def handle_send_realtime_message(data):
        sender_id = connected_users.get(request.sid)
        if not sender_id or not isinstance(data, dict):
            return

        receiver_id = data.get('receiver_id')
        content = (data.get('content') or '').strip()
        product_id = data.get('product_id')

        if not receiver_id or not content:
            emit('error_message', {"message": "Dữ liệu tin nhắn không hợp lệ!"})
            return

        if int(receiver_id) == sender_id:
            emit('error_message', {"message": "Không thể gửi tin nhắn cho chính mình!"})
            return

        try:
            with get_db_cursor(commit=True) as cursor:
                cursor.execute("""
                    INSERT INTO MESSAGES (sender_id, receiver_id, product_id, content)
                    VALUES (%s, %s, %s, %s)
                """, (sender_id, receiver_id, product_id, content))
                msg_id = cursor.lastrowid

                msg_data = {
                    "id": msg_id,
                    "sender_id": sender_id,
                    "receiver_id": int(receiver_id),
                    "content": content,
                    "product_id": product_id,
                    "created_at": datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                }

                room = get_room_id(sender_id, receiver_id)
                emit('receive_message', msg_data, room=room)
                emit('new_message_notification', msg_data, room=f"user_{receiver_id}")

        except Exception as e:
            emit('error_message', {"message": f"Lỗi gửi tin nhắn: {str(e)}"})