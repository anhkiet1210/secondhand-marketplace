"""
Kiểm thử offline cho API thanh toán VietQR (app/routes/payment.py).

Giả lập get_db_cursor nên không cần MySQL hay server đang chạy.
Luồng tích hợp với server + MySQL thật nằm ở tests/test_tv6_features.py.
"""

import os
import hmac
import hashlib
import json
from contextlib import contextmanager
from unittest.mock import MagicMock, patch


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


def _executed_sql(cursor):
    return [str(call.args[0]) for call in cursor.execute.call_args_list]


def _sign_webhook(raw_bytes: bytes) -> str:
    secret = os.environ.get("PAYMENT_WEBHOOK_SECRET", "test-webhook-secret-key").encode("utf-8")
    return hmac.new(secret, raw_bytes, hashlib.sha256).hexdigest()


def test_create_qr_requires_token(client):
    res = client.post("/api/payment/create-qr", json={"order_id": 7})
    assert res.status_code == 401


def test_create_qr_requires_order_id(client, auth_headers):
    res = client.post("/api/payment/create-qr", headers=auth_headers, json={})
    assert res.status_code == 400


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
    assert not any("INSERT INTO PAYMENTS" in sql for sql in _executed_sql(cursor))


def test_create_qr_rejects_already_paid_order(client, auth_headers):
    cursor = MagicMock()
    # Lần 1: lấy thông tin ORDERS; Lần 2: kiểm tra PAYMENTS đã có bản ghi completed
    cursor.fetchone.side_effect = [
        _order(status="confirmed"),
        {"id": 12, "status": "completed"},
    ]

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 400
    assert not any("INSERT INTO PAYMENTS" in sql for sql in _executed_sql(cursor))


def test_create_qr_success_returns_vietqr_link(client, auth_headers):
    cursor = MagicMock()
    # Lần 1: ORDERS; Lần 2: chưa có PAYMENTS completed; Lần 3: chưa có PAYMENTS pending
    cursor.fetchone.side_effect = [
        _order(),
        None,
        None,
    ]

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["order_id"] == 7
    assert data["amount"] == 150000
    assert data["transaction_code"].startswith("SHP7_")
    assert data["qr_url"].startswith("https://img.vietqr.io/image/")
    assert "amount=150000" in data["qr_url"]
    assert any("INSERT INTO PAYMENTS" in sql for sql in _executed_sql(cursor))


def test_payment_status_requires_token(client):
    res = client.get("/api/payment/status/7")
    assert res.status_code == 401


def test_payment_status_order_not_found(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = None

    with _patch_db(cursor):
        res = client.get("/api/payment/status/999", headers=auth_headers)

    assert res.status_code == 404


def test_payment_status_without_payment_returns_pending(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = {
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

    with _patch_db(cursor):
        res = client.get("/api/payment/status/7", headers=auth_headers)

    assert res.status_code == 200
    body = res.get_json()
    assert body["status"] == "success"
    assert body["data"]["status"] == "pending"


def test_webhook_rejects_missing_or_invalid_signature(client, monkeypatch):
    monkeypatch.setenv("PAYMENT_WEBHOOK_SECRET", "test-webhook-secret-key")
    payload = json.dumps({"order_id": 7, "amount": 150000}).encode("utf-8")

    res_missing = client.post("/api/payment/webhook", data=payload, content_type="application/json")
    assert res_missing.status_code == 401

    res_invalid = client.post(
        "/api/payment/webhook",
        data=payload,
        content_type="application/json",
        headers={"X-Webhook-Signature": "0" * 64},
    )
    assert res_invalid.status_code == 401


def test_webhook_rejects_underpaid_amount(client, monkeypatch):
    monkeypatch.setenv("PAYMENT_WEBHOOK_SECRET", "test-webhook-secret-key")
    cursor = MagicMock()
    cursor.fetchone.return_value = {
        "id": 3,
        "order_id": 7,
        "amount": 150000,
        "status": "pending",
        "buyer_id": 1,
        "order_status": "pending",
    }

    raw_body = json.dumps({
        "transaction_code": "SHP7_ABC123",
        "amount": 50000,
    }).encode("utf-8")

    with _patch_db(cursor):
        res = client.post(
            "/api/payment/webhook",
            data=raw_body,
            content_type="application/json",
            headers={"X-Webhook-Signature": _sign_webhook(raw_body)},
        )

    assert res.status_code == 400
    assert not any("UPDATE ORDERS" in sql for sql in _executed_sql(cursor))


def test_webhook_accepts_valid_hmac_signature(client, monkeypatch):
    monkeypatch.setenv("PAYMENT_WEBHOOK_SECRET", "test-webhook-secret-key")
    cursor = MagicMock()
    cursor.fetchone.return_value = {
        "id": 3,
        "order_id": 7,
        "amount": 150000,
        "status": "pending",
        "buyer_id": 1,
        "order_status": "pending",
    }

    raw_body = json.dumps({
        "transaction_code": "SHP7_ABC123",
        "amount": 150000,
    }).encode("utf-8")

    with _patch_db(cursor):
        res = client.post(
            "/api/payment/webhook",
            data=raw_body,
            content_type="application/json",
            headers={"X-Webhook-Signature": _sign_webhook(raw_body)},
        )

    assert res.status_code == 200
    assert res.get_json()["order_id"] == 7
    sql_list = _executed_sql(cursor)
    assert any("UPDATE PAYMENTS" in sql for sql in sql_list)
    assert any("UPDATE ORDERS" in sql for sql in sql_list)