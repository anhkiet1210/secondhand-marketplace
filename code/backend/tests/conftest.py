from contextlib import contextmanager
import datetime
import os
import jwt
import pytest

TEST_JWT_SECRET = "test-jwt-secret-key-1234567890-abcdef"
TEST_WEBHOOK_SECRET = "test-webhook-secret-key-1234567890-xyz"

os.environ.setdefault("FLASK_TESTING", "true")
os.environ.setdefault("SOCKETIO_ASYNC_MODE", "threading")
os.environ.setdefault("JWT_SECRET", "test-jwt-secret-key-123456")
os.environ.setdefault("PAYMENT_WEBHOOK_SECRET", "test-webhook-secret-key")
os.environ.setdefault("ALLOW_PAYMENT_SIMULATION", "true")
os.environ.setdefault("VIETQR_BANK_ID", "MB")
os.environ.setdefault("VIETQR_ACCOUNT_NO", "0123456789")
os.environ.setdefault("VIETQR_ACCOUNT_NAME", "TEST ACCOUNT")
os.environ.setdefault("JWT_SECRET", TEST_JWT_SECRET)
os.environ.setdefault("PAYMENT_WEBHOOK_SECRET", TEST_WEBHOOK_SECRET)


from main import app, limiter, socketio

class _FakeAuthCursor:
    """Giả lập truy vấn USERS trong app.auth.token_required mà không gọi MySQL thật."""

    def __init__(self):
        self._user_id = 1

    def execute(self, sql, params=None):
        if params:
            self._user_id = params[0]

    def fetchone(self):
        if self._user_id == 99:
            return {"id": 99, "role": "admin", "is_active": 1}
        return {"id": self._user_id, "role": "user", "is_active": 1}

@pytest.fixture(autouse=True)
def mock_auth_db_user(monkeypatch):
    @contextmanager
    def _fake_db_cursor():
        yield _FakeAuthCursor()

    monkeypatch.setattr("app.auth.get_db_cursor", _fake_db_cursor)


@pytest.fixture(autouse=True)
def mock_payment_and_auth_env(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", TEST_JWT_SECRET)
    monkeypatch.setenv("PAYMENT_WEBHOOK_SECRET", TEST_WEBHOOK_SECRET)
    monkeypatch.setenv("VIETQR_BANK_ID", "MB")
    monkeypatch.setenv("VIETQR_ACCOUNT_NO", "0123456789")
    monkeypatch.setenv("VIETQR_ACCOUNT_NAME", "TEST ACCOUNT")
    monkeypatch.setenv("ALLOW_PAYMENT_SIMULATION", "true")
    limiter.enabled = False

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