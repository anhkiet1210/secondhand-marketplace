# tests/conftest.py
import datetime
import os
import jwt
import pytest

# Đảm bảo luôn có JWT_SECRET khi chạy test (kể cả khi thiếu file .env).
# Phải đặt TRƯỚC khi import main để server và token test dùng cùng một secret.
os.environ["SOCKETIO_ASYNC_MODE"] = "threading"
os.environ.setdefault("JWT_SECRET", "test-jwt-secret-key-at-least-32-bytes-long")
os.environ.setdefault("PAYMENT_WEBHOOK_SECRET", "test-webhook-secret-key-at-least-32-bytes")
os.environ.setdefault("ALLOW_PAYMENT_SIMULATION", "true")

from main import app, socketio


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client

@pytest.fixture
def auth_token():
    secret = os.getenv("JWT_SECRET") or os.getenv("JWT_SECRET_KEY") or "test-secret-key"
    payload = {
        "user_id": 1,
        "role": "user",
        "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1),
    }
    return jwt.encode(payload, secret, algorithm="HS256")

@pytest.fixture
def socket_client(auth_token):
    app.config["TESTING"] = True
    client = socketio.test_client(app, auth={"token": auth_token})
    yield client
    if client.is_connected():
        client.disconnect()

@pytest.fixture
def anon_socket_client():
    app.config["TESTING"] = True
    client = socketio.test_client(app)
    yield client
    if client.is_connected():
        client.disconnect()


@pytest.fixture
def auth_headers(auth_token):
    """Header Authorization với JWT hợp lệ cho user thường."""
    return {"Authorization": f"Bearer {auth_token}"}


@pytest.fixture
def admin_headers():
    """Header Authorization với quyền admin."""
    payload = {
        "user_id": 99,
        "role": "admin",
        "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1),
    }
    token = jwt.encode(payload, os.environ["JWT_SECRET"], algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}