# tests/conftest.py
import datetime
import os
import jwt
import pytest

os.environ.setdefault("SOCKETIO_ASYNC_MODE", "threading")
os.environ.setdefault("JWT_SECRET", "test-jwt-secret-key-123456")
os.environ.setdefault("PAYMENT_WEBHOOK_SECRET", "test-webhook-secret-key")
os.environ.setdefault("ALLOW_PAYMENT_SIMULATION", "true")
os.environ.setdefault("VIETQR_BANK_ID", "MB")
os.environ.setdefault("VIETQR_ACCOUNT_NO", "0123456789")
os.environ.setdefault("VIETQR_ACCOUNT_NAME", "TEST ACCOUNT")

from main import app, socketio

@pytest.fixture(autouse=True)
def mock_payment_and_auth_env(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret-key-123456")
    monkeypatch.setenv("PAYMENT_WEBHOOK_SECRET", "test-webhook-secret-key")
    monkeypatch.setenv("VIETQR_BANK_ID", "MB")
    monkeypatch.setenv("VIETQR_ACCOUNT_NO", "0123456789")
    monkeypatch.setenv("VIETQR_ACCOUNT_NAME", "TEST ACCOUNT")
    monkeypatch.setenv("ALLOW_PAYMENT_SIMULATION", "true")

@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client

@pytest.fixture
def auth_token():
    payload = {
        "user_id": 1,
        "role": "user",
        "exp": datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1),
    }
    return jwt.encode(payload, os.environ["JWT_SECRET"], algorithm="HS256")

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