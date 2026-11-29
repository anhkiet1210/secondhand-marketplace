"""
Kiểm thử offline cho API thanh toán VietQR (app/routes/payment.py).

Giả lập get_db_cursor nên không cần MySQL hay server đang chạy.
Luồng tích hợp với server + MySQL thật nằm ở tests/test_tv6_features.py.
Các biến môi trường VIETQR_*, PAYMENT_WEBHOOK_SECRET... được đặt sẵn trong conftest.py.
"""

import hashlib
import hmac
import json
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

import pytest

WEBHOOK_SECRET = "test-webhook-secret-key"


def _patch_db(cursor):
    """Thay get_db_cursor trong payment.py bằng context manager trả về cursor giả."""

    @contextmanager
    def fake_get_db_cursor(commit=False):
        yield cursor

    return patch("app.routes.payment.get_db_cursor", fake_get_db_cursor)


def _order(**overrides):
    # auth_headers trong conftest là user_id=1, role=user
    order = {
        "id": 7,
        "buyer_id": 1,
        "seller_id": 2,
        "total_amount": 150000,
        "status": "pending",
    }
    order.update(overrides)
    return order


def _payment_row(**overrides):
    row = {
        "id": 3,
        "order_id": 7,
        "amount": 150000,
        "status": "pending",
        "buyer_id": 1,
        "order_status": "pending",
    }
    row.update(overrides)
    return row


def _executed_sql(cursor):
    return [str(call.args[0]) for call in cursor.execute.call_args_list]


def _has_write_sql(cursor):
    """Kiểm tra có câu lệnh ghi dữ liệu (INSERT/UPDATE/DELETE) hay không, tránh khớp nhầm SELECT ... FOR UPDATE."""
    return any(
        sql.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE"))
        for sql in _executed_sql(cursor)
    )


def _sign(raw_bytes: bytes, secret: str = WEBHOOK_SECRET) -> str:
    return hmac.new(secret.encode("utf-8"), raw_bytes, hashlib.sha256).hexdigest()


def _webhook_body(**overrides) -> bytes:
    payload = {"transaction_code": "SHP7_ABC123", "amount": 150000}
    payload.update(overrides)
    return json.dumps(payload).encode("utf-8")


@pytest.fixture
def webhook_secret(monkeypatch):
    """Đặt khóa ký webhook cố định cho test và trả về chính khóa đó."""
    monkeypatch.setenv("PAYMENT_WEBHOOK_SECRET", WEBHOOK_SECRET)
    return WEBHOOK_SECRET


def _post_signed_webhook(client, raw_body: bytes):
    return client.post(
        "/api/payment/webhook",
        data=raw_body,
        content_type="application/json",
        headers={"X-Webhook-Signature": _sign(raw_body)},
    )


# ---------------------------------------------------------------------------
# POST /api/payment/create-qr
# ---------------------------------------------------------------------------

def test_create_qr_requires_token(client):
    res = client.post("/api/payment/create-qr", json={"order_id": 7})
    assert res.status_code == 401


def test_create_qr_requires_order_id(client, auth_headers):
    res = client.post("/api/payment/create-qr", headers=auth_headers, json={})
    assert res.status_code == 400


@pytest.mark.parametrize("bad_order_id", [0, -5, "abc", True])
def test_create_qr_rejects_invalid_order_id(client, auth_headers, bad_order_id):
    res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": bad_order_id})
    assert res.status_code == 400


def test_create_qr_fails_when_vietqr_account_not_configured(client, auth_headers, monkeypatch):
    monkeypatch.delenv("VIETQR_BANK_ID", raising=False)
    cursor = MagicMock()

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 500
    assert "VIETQR" in res.get_json()["message"]
    cursor.execute.assert_not_called()


def test_create_qr_order_not_found(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = None

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 999})

    assert res.status_code == 404


def test_create_qr_forbidden_for_other_buyer(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = _order(buyer_id=2)

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 403
    assert not _has_write_sql(cursor)


def test_create_qr_allows_admin_for_any_order(client, admin_headers):
    cursor = MagicMock()
    cursor.fetchone.side_effect = [_order(buyer_id=2), None]

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=admin_headers, json={"order_id": 7})

    assert res.status_code == 200


def test_create_qr_rejects_cancelled_order(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = _order(status="cancelled")

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 400


def test_create_qr_already_paid_returns_flag_without_writing(client, auth_headers):
    cursor = MagicMock()
    # Lần 1: ORDERS; Lần 2: PAYMENTS đã có bản ghi completed
    cursor.fetchone.side_effect = [
        _order(status="confirmed"),
        {"id": 12, "status": "completed"},
    ]

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 200
    body = res.get_json()
    assert body["already_paid"] is True
    assert "data" not in body
    assert not _has_write_sql(cursor)


def test_create_qr_rejects_completed_order_without_payment(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.side_effect = [_order(status="completed"), None]

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 400


def test_create_qr_success_inserts_payment_and_returns_vietqr_link(client, auth_headers):
    cursor = MagicMock()
    # Lần 1: ORDERS; Lần 2: chưa có bản ghi PAYMENTS nào
    cursor.fetchone.side_effect = [_order(), None]

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 200
    body = res.get_json()
    assert body["simulation_enabled"] is True  # conftest đặt ALLOW_PAYMENT_SIMULATION=true
    data = body["data"]
    assert data["order_id"] == 7
    assert data["amount"] == 150000
    assert data["bank_id"] == "MB"
    assert data["account_no"] == "0123456789"
    assert data["transaction_code"].startswith("SHP7_")
    assert data["transaction_code"] in data["payment_content"]
    assert data["qr_url"].startswith("https://img.vietqr.io/image/MB-0123456789-")
    assert "amount=150000" in data["qr_url"]
    sql_list = _executed_sql(cursor)
    assert any("INSERT INTO PAYMENTS" in sql for sql in sql_list)
    assert not any("UPDATE PAYMENTS" in sql for sql in sql_list)


def test_create_qr_reuses_existing_pending_payment_row(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.side_effect = [_order(), {"id": 9, "status": "pending"}]

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 200
    sql_list = _executed_sql(cursor)
    assert any("UPDATE PAYMENTS" in sql for sql in sql_list)
    assert not any("INSERT INTO PAYMENTS" in sql for sql in sql_list)


# ---------------------------------------------------------------------------
# GET /api/payment/status/<order_id>
# ---------------------------------------------------------------------------

def _status_row(**overrides):
    row = {
        "order_id": 7,
        "buyer_id": 1,
        "seller_id": 2,
        "order_status": "pending",
        "transaction_code": None,
        "amount": None,
        "status": None,
        "payment_method": None,
        "updated_at": None,
    }
    row.update(overrides)
    return row


def test_payment_status_requires_token(client):
    res = client.get("/api/payment/status/7")
    assert res.status_code == 401


def test_payment_status_order_not_found(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = None

    with _patch_db(cursor):
        res = client.get("/api/payment/status/999", headers=auth_headers)

    assert res.status_code == 404


def test_payment_status_forbidden_for_stranger(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = _status_row(buyer_id=5, seller_id=6)

    with _patch_db(cursor):
        res = client.get("/api/payment/status/7", headers=auth_headers)

    assert res.status_code == 403


def test_payment_status_without_payment_returns_pending(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = _status_row()

    with _patch_db(cursor):
        res = client.get("/api/payment/status/7", headers=auth_headers)

    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["status"] == "pending"
    assert data["is_paid"] is False


def test_payment_status_completed_is_paid(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = _status_row(
        status="completed",
        order_status="confirmed",
        transaction_code="SHP7_ABC123",
        amount=150000,
    )

    with _patch_db(cursor):
        res = client.get("/api/payment/status/7", headers=auth_headers)

    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["status"] == "completed"
    assert data["is_paid"] is True
    assert data["amount"] == 150000


# ---------------------------------------------------------------------------
# POST /api/payment/webhook
# ---------------------------------------------------------------------------

def test_webhook_rejects_missing_or_invalid_signature(client, webhook_secret):
    payload = _webhook_body()

    res_missing = client.post("/api/payment/webhook", data=payload, content_type="application/json")
    assert res_missing.status_code == 401

    res_invalid = client.post(
        "/api/payment/webhook",
        data=payload,
        content_type="application/json",
        headers={"X-Webhook-Signature": "0" * 64},
    )
    assert res_invalid.status_code == 401


def test_webhook_rejects_when_secret_not_configured(client, monkeypatch):
    monkeypatch.delenv("PAYMENT_WEBHOOK_SECRET", raising=False)
    raw_body = _webhook_body()

    res = client.post(
        "/api/payment/webhook",
        data=raw_body,
        content_type="application/json",
        headers={"X-Webhook-Signature": _sign(raw_body)},
    )

    assert res.status_code == 401


def test_webhook_requires_amount(client, webhook_secret):
    raw_body = json.dumps({"transaction_code": "SHP7_ABC123"}).encode("utf-8")
    cursor = MagicMock()

    with _patch_db(cursor):
        res = _post_signed_webhook(client, raw_body)

    assert res.status_code == 400
    cursor.execute.assert_not_called()


def test_webhook_unknown_transaction_returns_404(client, webhook_secret):
    cursor = MagicMock()
    cursor.fetchone.return_value = None

    with _patch_db(cursor):
        res = _post_signed_webhook(client, _webhook_body())

    assert res.status_code == 404


def test_webhook_rejects_underpaid_amount(client, webhook_secret):
    cursor = MagicMock()
    cursor.fetchone.return_value = _payment_row()

    with _patch_db(cursor):
        res = _post_signed_webhook(client, _webhook_body(amount=50000))

    assert res.status_code == 400
    assert not any("UPDATE ORDERS" in sql for sql in _executed_sql(cursor))


def test_webhook_rejects_cancelled_order(client, webhook_secret):
    cursor = MagicMock()
    cursor.fetchone.return_value = _payment_row(order_status="cancelled")

    with _patch_db(cursor):
        res = _post_signed_webhook(client, _webhook_body())

    assert res.status_code == 400
    assert not _has_write_sql(cursor)


def test_webhook_is_idempotent_for_completed_payment(client, webhook_secret):
    cursor = MagicMock()
    cursor.fetchone.return_value = _payment_row(status="completed", order_status="confirmed")

    with _patch_db(cursor):
        res = _post_signed_webhook(client, _webhook_body())

    assert res.status_code == 200
    assert not _has_write_sql(cursor)


def test_webhook_accepts_valid_hmac_header_signature(client, webhook_secret):
    cursor = MagicMock()
    cursor.fetchone.return_value = _payment_row()

    with _patch_db(cursor):
        res = _post_signed_webhook(client, _webhook_body())

    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["order_id"] == 7
    assert data["status"] == "completed"
    assert data["order_status"] == "confirmed"
    sql_list = _executed_sql(cursor)
    assert any("UPDATE PAYMENTS" in sql for sql in sql_list)
    assert any("UPDATE ORDERS" in sql for sql in sql_list)


def test_webhook_accepts_signature_inside_json_body(client, webhook_secret):
    payload = {"transaction_code": "SHP7_ABC123", "amount": 150000}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    body_with_hash = {**payload, "secure_hash": _sign(canonical)}
    cursor = MagicMock()
    cursor.fetchone.return_value = _payment_row()

    with _patch_db(cursor):
        res = client.post("/api/payment/webhook", json=body_with_hash)

    assert res.status_code == 200
    assert res.get_json()["data"]["order_id"] == 7