import os
import datetime
import jwt
import pytest

# Đảm bảo luôn có JWT_SECRET khi chạy test (kể cả khi thiếu file .env)
os.environ.setdefault("JWT_SECRET", "test-secret-key")

from main import app, socketio


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


@pytest.fixture
def socket_client():
    app.config["TESTING"] = True
    client = socketio.test_client(app)
    yield client
    if client.is_connected():
        client.disconnect()


@pytest.fixture
def auth_headers():
    """Tạo header Authorization với JWT hợp lệ cho user thường."""
    payload = {
        "user_id": 1,
        "role": "user",
        "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1),
    }
    token = jwt.encode(payload, os.environ["JWT_SECRET"], algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers():
    """Tạo header Authorization với quyền admin."""
    payload = {
        "user_id": 99,
        "role": "admin",
        "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1),
    }
    token = jwt.encode(payload, os.environ["JWT_SECRET"], algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}