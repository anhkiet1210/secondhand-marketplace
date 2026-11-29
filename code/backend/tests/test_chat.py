"""
Kiểm thử offline cho việc đẩy tin nhắn realtime khi gửi qua REST (/api/chat/send).

Giả lập get_db_cursor nên không cần MySQL hay server đang chạy. Hai client Socket.IO
giả lập đóng vai người nhận (user 2) và một người không liên quan (user 3).
"""

import datetime
import os
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

import jwt

from main import app, socketio


def _token(user_id):
    payload = {
        "user_id": user_id,
        "role": "user",
        "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1),
    }
    return jwt.encode(payload, os.environ["JWT_SECRET"], algorithm="HS256")


def _patch_db(cursor):
    """Thay get_db_cursor trong chat.py bằng context manager trả về cursor giả."""

    @contextmanager
    def fake_get_db_cursor(commit=False):
        yield cursor

    return patch("app.routes.chat.get_db_cursor", fake_get_db_cursor)


def _notifications(socket_client):
    return [e for e in socket_client.get_received() if e["name"] == "new_message_notification"]


def test_send_message_pushes_notification_to_receiver_only(client, auth_headers):
    # auth_headers trong conftest là user_id=1 (người gửi)
    receiver_ws = socketio.test_client(app, auth={"token": _token(2)})
    stranger_ws = socketio.test_client(app, auth={"token": _token(3)})
    try:
        assert receiver_ws.is_connected() and stranger_ws.is_connected()
        receiver_ws.get_received()  # bỏ các sự kiện phát sinh lúc kết nối
        stranger_ws.get_received()

        cursor = MagicMock()
        cursor.lastrowid = 5
        cursor.fetchone.return_value = {
            "id": 5,
            "sender_id": 1,
            "receiver_id": 2,
            "content": "Xin chào",
            "created_at": datetime.datetime(2026, 11, 28, 10, 0, 0),
            "product_id": None,
            "sender_name": "Nguyễn Văn A",
        }

        with _patch_db(cursor):
            res = client.post(
                "/api/chat/send",
                headers=auth_headers,
                json={"receiver_id": 2, "content": "Xin chào"},
            )

        assert res.status_code == 201

        received = _notifications(receiver_ws)
        assert len(received) == 1
        payload = received[0]["args"][0]
        assert payload["id"] == 5
        assert payload["sender_id"] == 1
        assert payload["receiver_id"] == 2
        assert payload["content"] == "Xin chào"
        assert payload["sender_name"] == "Nguyễn Văn A"

        assert _notifications(stranger_ws) == []
    finally:
        receiver_ws.disconnect()
        stranger_ws.disconnect()


def test_send_message_to_self_does_not_push(client, auth_headers):
    sender_ws = socketio.test_client(app, auth={"token": _token(1)})
    try:
        sender_ws.get_received()
        res = client.post(
            "/api/chat/send",
            headers=auth_headers,
            json={"receiver_id": 1, "content": "Tự nhắn"},
        )
        assert res.status_code == 400
        assert _notifications(sender_ws) == []
    finally:
        sender_ws.disconnect()
