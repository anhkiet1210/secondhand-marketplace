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
from datetime import datetime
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
        "transaction_code": "SHP7_ABC123",
        "amount": 150000,
        "status": "pending",
        "buyer_id": 1,
        "order_status": "pending",
    }
    row.update(overrides)
    return row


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


def _executed_sql(cursor):
    return [str(call.args[0]) for call in cursor.execute.call_args_list]


def _has_write_sql(cursor, *, exclude_audit_logs: bool = False):
    """Kiểm tra có câu lệnh ghi dữ liệu (INSERT/UPDATE/DELETE) hay không, tránh khớp nhầm SELECT ... FOR UPDATE."""
    for sql in _executed_sql(cursor):
        normalized = " ".join(sql.upper().split())
        if not normalized.startswith(("INSERT", "UPDATE", "DELETE")):
            continue
        if exclude_audit_logs and "PAYMENT_LOGS" in normalized:
            continue
        return True
    return False

def _has_audit_log_insert(cursor):
    """Kiểm tra đã ghi bản ghi đối soát vào bảng PAYMENT_LOGS hay chưa."""
    return any(
        "INSERT INTO PAYMENT_LOGS" in " ".join(sql.upper().split())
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


def _post_signed_webhook(client, raw_body: bytes, header_name: str = "X-Webhook-Signature", prefix: str = ""):
    return client.post(
        "/api/payment/webhook",
        data=raw_body,
        content_type="application/json",
        headers={header_name: f"{prefix}{_sign(raw_body)}"},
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


@pytest.mark.parametrize("bad_order_id", [0, -5, "abc", True, False, None, "", "   ", "07", 1.5])
def test_create_qr_rejects_invalid_order_id(client, auth_headers, bad_order_id):
    res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": bad_order_id})
    assert res.status_code == 400


def test_create_qr_rejects_non_dict_json_body(client, auth_headers):
    res = client.post("/api/payment/create-qr", headers=auth_headers, json=[1, 2, 3])
    assert res.status_code == 400


def test_create_qr_fails_when_vietqr_bank_id_not_configured(client, auth_headers, monkeypatch):
    monkeypatch.delenv("VIETQR_BANK_ID", raising=False)
    cursor = MagicMock()

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 500
    assert "VIETQR" in res.get_json()["message"]
    cursor.execute.assert_not_called()


def test_create_qr_fails_when_vietqr_account_no_not_configured(client, auth_headers, monkeypatch):
    monkeypatch.delenv("VIETQR_ACCOUNT_NO", raising=False)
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


def test_create_qr_forbidden_for_seller(client, auth_headers):
    # auth_headers là user_id=1 -> là seller của đơn này, không phải buyer
    cursor = MagicMock()
    cursor.fetchone.return_value = _order(buyer_id=2, seller_id=1)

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
    assert not _has_write_sql(cursor)


def test_create_qr_already_paid_returns_flag_without_writing(client, auth_headers):
    cursor = MagicMock()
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


@pytest.mark.parametrize("bad_total", [0, -50000, None, "NaN", "0.4"])
def test_create_qr_rejects_invalid_or_zero_rounded_order_amount(client, auth_headers, bad_total):
    cursor = MagicMock()
    cursor.fetchone.side_effect = [_order(total_amount=bad_total), None]

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 400
    assert not _has_write_sql(cursor)


def test_create_qr_success_inserts_payment_and_returns_vietqr_link(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.side_effect = [_order(), None]

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 200
    body = res.get_json()
    assert body["simulation_enabled"] is True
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


@pytest.mark.parametrize("prev_status", ["pending", "failed"])
def test_create_qr_reuses_existing_non_completed_payment_row(client, auth_headers, prev_status):
    cursor = MagicMock()
    cursor.fetchone.side_effect = [_order(), {"id": 9, "status": prev_status}]

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 200
    sql_list = _executed_sql(cursor)
    assert any("UPDATE PAYMENTS" in sql for sql in sql_list)
    assert not any("INSERT INTO PAYMENTS" in sql for sql in sql_list)


def test_create_qr_reflects_disabled_simulation_flag(client, auth_headers, monkeypatch):
    monkeypatch.setenv("ALLOW_PAYMENT_SIMULATION", "false")
    cursor = MagicMock()
    cursor.fetchone.side_effect = [_order(), None]

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 200
    assert res.get_json()["simulation_enabled"] is False


def test_create_qr_handles_db_exception(client, auth_headers):
    cursor = MagicMock()
    cursor.execute.side_effect = RuntimeError("DB connection lost")

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 500


# ---------------------------------------------------------------------------
# GET /api/payment/status/<order_id>
# ---------------------------------------------------------------------------

def test_payment_status_requires_token(client):
    res = client.get("/api/payment/status/7")
    assert res.status_code == 401


def test_payment_status_rejects_zero_order_id(client, auth_headers):
    cursor = MagicMock()
    with _patch_db(cursor):
        res = client.get("/api/payment/status/0", headers=auth_headers)
    assert res.status_code == 400
    cursor.execute.assert_not_called()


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


def test_payment_status_allows_seller(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = _status_row(buyer_id=5, seller_id=1)

    with _patch_db(cursor):
        res = client.get("/api/payment/status/7", headers=auth_headers)

    assert res.status_code == 200
    assert res.get_json()["data"]["order_id"] == 7


def test_payment_status_allows_admin(client, admin_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = _status_row(buyer_id=5, seller_id=6)

    with _patch_db(cursor):
        res = client.get("/api/payment/status/7", headers=admin_headers)

    assert res.status_code == 200
    assert res.get_json()["data"]["order_id"] == 7


def test_payment_status_without_payment_returns_pending(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = _status_row()

    with _patch_db(cursor):
        res = client.get("/api/payment/status/7", headers=auth_headers)

    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["status"] == "pending"
    assert data["is_paid"] is False
    assert data["payment_method"] == "vietqr"
    assert data["amount"] is None
    assert data["updated_at"] is None


def test_payment_status_existing_pending_payment_is_not_paid(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = _status_row(
        status="pending",
        transaction_code="SHP7_ABC123",
        amount=150000,
        payment_method="vietqr",
        updated_at=datetime(2026, 1, 15, 10, 30, 0),
    )

    with _patch_db(cursor):
        res = client.get("/api/payment/status/7", headers=auth_headers)

    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["status"] == "pending"
    assert data["is_paid"] is False
    assert data["transaction_code"] == "SHP7_ABC123"
    assert data["amount"] == 150000
    assert data["updated_at"] == "2026-01-15T10:30:00"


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


def test_payment_status_handles_db_exception(client, auth_headers):
    cursor = MagicMock()
    cursor.execute.side_effect = RuntimeError("Query timeout")

    with _patch_db(cursor):
        res = client.get("/api/payment/status/7", headers=auth_headers)

    assert res.status_code == 500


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


def test_webhook_rejects_invalid_json_body(client, webhook_secret):
    raw_body = b"{invalid-json"
    cursor = MagicMock()

    with _patch_db(cursor):
        res = _post_signed_webhook(client, raw_body)

    assert res.status_code == 400
    cursor.execute.assert_not_called()


@pytest.mark.parametrize("bad_code", [None, "", "   "])
def test_webhook_requires_valid_transaction_code_or_order_id(client, webhook_secret, bad_code):
    payload = {"amount": 150000}
    if bad_code is not None:
        payload["transaction_code"] = bad_code
    raw_body = json.dumps(payload).encode("utf-8")
    cursor = MagicMock()

    with _patch_db(cursor):
        res = _post_signed_webhook(client, raw_body)

    assert res.status_code == 400
    cursor.execute.assert_not_called()


@pytest.mark.parametrize("bad_order_id", [0, -1, "abc", True])
def test_webhook_rejects_invalid_explicit_order_id(client, webhook_secret, bad_order_id):
    raw_body = json.dumps({"order_id": bad_order_id, "amount": 150000}).encode("utf-8")
    cursor = MagicMock()

    with _patch_db(cursor):
        res = _post_signed_webhook(client, raw_body)

    assert res.status_code == 400
    cursor.execute.assert_not_called()


def test_webhook_requires_amount(client, webhook_secret):
    raw_body = json.dumps({"transaction_code": "SHP7_ABC123"}).encode("utf-8")
    cursor = MagicMock()

    with _patch_db(cursor):
        res = _post_signed_webhook(client, raw_body)

    assert res.status_code == 400
    cursor.execute.assert_not_called()


@pytest.mark.parametrize("bad_amount", [0, -100, "abc", True, "NaN", "Infinity"])
def test_webhook_rejects_invalid_amount(client, webhook_secret, bad_amount):
    raw_body = _webhook_body(amount=bad_amount)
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


def test_webhook_rejects_mismatched_order_id_and_transaction_code(client, webhook_secret):
    cursor = MagicMock()
    cursor.fetchone.return_value = _payment_row(order_id=7)

    with _patch_db(cursor):
        res = _post_signed_webhook(
            client,
            _webhook_body(transaction_code="SHP7_ABC123", order_id=8, amount=150000),
        )

    assert res.status_code == 400
    assert not _has_write_sql(cursor)


def test_webhook_rejects_underpaid_amount_and_logs_alert(client, webhook_secret, caplog):
    cursor = MagicMock()
    cursor.fetchone.return_value = _payment_row()

    with caplog.at_level("ERROR"), _patch_db(cursor):
        res = _post_signed_webhook(client, _webhook_body(amount=50000))

    assert res.status_code == 400
    assert res.get_json()["manual_refund_required"] is True
    assert not _has_write_sql(cursor, exclude_audit_logs=True)
    assert _has_audit_log_insert(cursor)
    assert "MANUAL_REFUND_REQUIRED" in caplog.text
    assert "underpaid_webhook_amount" in caplog.text


def test_webhook_overpaid_amount_logs_alert_and_confirms_order(client, webhook_secret, caplog):
    cursor = MagicMock()
    cursor.fetchone.return_value = _payment_row(amount=150000)

    with caplog.at_level("ERROR"), _patch_db(cursor):
        res = _post_signed_webhook(client, _webhook_body(amount=200000))

    assert res.status_code == 200
    assert "MANUAL_REFUND_REQUIRED" in caplog.text
    assert "overpaid_webhook_amount" in caplog.text
    assert '"overpaid_amount": "50000"' in caplog.text
    sql_list = _executed_sql(cursor)
    assert any("UPDATE PAYMENTS" in sql for sql in sql_list)
    assert any("UPDATE ORDERS" in sql for sql in sql_list)
    assert _has_audit_log_insert(cursor)


def test_webhook_rejects_cancelled_order(client, webhook_secret, caplog):
    cursor = MagicMock()
    cursor.fetchone.return_value = _payment_row(order_status="cancelled")

    with caplog.at_level("ERROR"), _patch_db(cursor):
        res = _post_signed_webhook(client, _webhook_body())

    assert res.status_code == 400
    assert res.get_json()["manual_refund_required"] is True
    assert not _has_write_sql(cursor, exclude_audit_logs=True)
    assert _has_audit_log_insert(cursor)
    assert "MANUAL_REFUND_REQUIRED" in caplog.text
    assert "webhook_received_for_cancelled_or_refunded_order" in caplog.text


def test_webhook_rejects_refunded_payment(client, webhook_secret, caplog):
    cursor = MagicMock()
    cursor.fetchone.return_value = _payment_row(status="refunded")

    with caplog.at_level("ERROR"), _patch_db(cursor):
        res = _post_signed_webhook(client, _webhook_body())

    assert res.status_code == 400
    assert res.get_json()["manual_refund_required"] is True
    assert not _has_write_sql(cursor, exclude_audit_logs=True)
    assert _has_audit_log_insert(cursor)
    assert "MANUAL_REFUND_REQUIRED" in caplog.text
    assert "webhook_received_for_cancelled_or_refunded_order" in caplog.text


def test_webhook_rejects_corrupted_expected_amount_in_db(client, webhook_secret):
    cursor = MagicMock()
    cursor.fetchone.return_value = _payment_row(amount=0)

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


@pytest.mark.parametrize(
    ("header_name", "prefix"),
    [
        ("X-Webhook-Signature", ""),
        ("X-Webhook-Signature", "sha256="),
        ("X-Signature", ""),
    ],
)
def test_webhook_accepts_valid_hmac_headers_and_emits_socket_event(
    client, webhook_secret, header_name, prefix
):
    cursor = MagicMock()
    cursor.fetchone.return_value = _payment_row()
    socketio_mock = MagicMock()

    with _patch_db(cursor), patch.dict(client.application.extensions, {"socketio": socketio_mock}):
        res = _post_signed_webhook(client, _webhook_body(), header_name=header_name, prefix=prefix)

    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["order_id"] == 7
    assert data["status"] == "completed"
    assert data["order_status"] == "confirmed"
    sql_list = _executed_sql(cursor)
    assert any("UPDATE PAYMENTS" in sql for sql in sql_list)
    assert any("UPDATE ORDERS" in sql for sql in sql_list)
    socketio_mock.emit.assert_called_once_with(
        "payment_success",
        {"order_id": 7, "status": "completed", "is_paid": True, "order_status": "confirmed"},
        room="user_1",
    )


def test_webhook_succeeds_even_if_socketio_emit_raises(client, webhook_secret):
    cursor = MagicMock()
    cursor.fetchone.return_value = _payment_row()
    socketio_mock = MagicMock()
    socketio_mock.emit.side_effect = RuntimeError("Socket transport down")

    with _patch_db(cursor), patch.dict(client.application.extensions, {"socketio": socketio_mock}):
        res = _post_signed_webhook(client, _webhook_body())

    assert res.status_code == 200
    assert res.get_json()["data"]["status"] == "completed"


@pytest.mark.parametrize(
    "payload_override",
    [
        {"content": "THANH TOAN DON 7 shp7_abc123", "transferAmount": 150000},
        {"description": "Chuyen khoan DON 7", "amount": 150000},
        {"addInfo": "Thanh toan RM 7", "amount": 150000},
        {"order_id": 7, "amount": 150000},
    ],
)
def test_webhook_extracts_transaction_from_gateway_aliases(client, webhook_secret, payload_override):
    raw_body = json.dumps(payload_override).encode("utf-8")
    cursor = MagicMock()
    cursor.fetchone.return_value = _payment_row()

    with _patch_db(cursor):
        res = _post_signed_webhook(client, raw_body)

    assert res.status_code == 200
    assert res.get_json()["data"]["order_id"] == 7


def test_webhook_accepts_signature_inside_json_body(client, webhook_secret):
    payload = {"transaction_code": "SHP7_ABC123", "amount": 150000}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    body_with_hash = {**payload, "secure_hash": f"sha256={_sign(canonical)}"}
    cursor = MagicMock()
    cursor.fetchone.return_value = _payment_row()

    with _patch_db(cursor):
        res = client.post("/api/payment/webhook", json=body_with_hash)

    assert res.status_code == 200
    assert res.get_json()["data"]["order_id"] == 7


def test_webhook_rejects_tampered_body_secure_hash(client, webhook_secret):
    payload = {"transaction_code": "SHP7_ABC123", "amount": 150000}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    tampered = {"transaction_code": "SHP7_ABC123", "amount": 1000, "secure_hash": _sign(canonical)}
    cursor = MagicMock()

    with _patch_db(cursor):
        res = client.post("/api/payment/webhook", json=tampered)

    assert res.status_code == 401
    cursor.execute.assert_not_called()


def test_webhook_handles_db_exception(client, webhook_secret):
    cursor = MagicMock()
    cursor.execute.side_effect = RuntimeError("Deadlock found")

    with _patch_db(cursor):
        res = _post_signed_webhook(client, _webhook_body())

    assert res.status_code == 500


# ---------------------------------------------------------------------------
# POST /api/payment/simulate-success
# ---------------------------------------------------------------------------

def test_simulate_requires_token(client):
    res = client.post("/api/payment/simulate-success", json={"order_id": 7})
    assert res.status_code == 401


def test_simulate_forbidden_when_disabled_for_regular_user(client, auth_headers, monkeypatch):
    monkeypatch.setenv("ALLOW_PAYMENT_SIMULATION", "false")
    cursor = MagicMock()

    with _patch_db(cursor):
        res = client.post("/api/payment/simulate-success", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 403
    cursor.execute.assert_not_called()


def test_simulate_forbidden_when_flag_unset_and_debug_false(client, auth_headers, monkeypatch):
    monkeypatch.delenv("ALLOW_PAYMENT_SIMULATION", raising=False)
    monkeypatch.setenv("FLASK_DEBUG", "false")
    cursor = MagicMock()

    with _patch_db(cursor):
        res = client.post("/api/payment/simulate-success", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 403
    cursor.execute.assert_not_called()


def test_simulate_enabled_by_flask_debug_fallback(client, auth_headers, monkeypatch):
    monkeypatch.delenv("ALLOW_PAYMENT_SIMULATION", raising=False)
    monkeypatch.setenv("FLASK_DEBUG", "true")
    cursor = MagicMock()
    cursor.fetchone.side_effect = [_order(), None]

    with _patch_db(cursor):
        res = client.post("/api/payment/simulate-success", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 200
    assert res.get_json()["data"]["is_paid"] is True


def test_simulate_allowed_for_admin_even_when_flag_disabled(client, admin_headers, monkeypatch):
    monkeypatch.setenv("ALLOW_PAYMENT_SIMULATION", "false")
    cursor = MagicMock()
    cursor.fetchone.side_effect = [_order(buyer_id=2), None]

    with _patch_db(cursor):
        res = client.post("/api/payment/simulate-success", headers=admin_headers, json={"order_id": 7})

    assert res.status_code == 200
    assert res.get_json()["data"]["order_id"] == 7


@pytest.mark.parametrize("bad_order_id", [None, 0, -3, "abc", True, False, "", "   "])
def test_simulate_rejects_invalid_order_id(client, auth_headers, bad_order_id):
    cursor = MagicMock()
    with _patch_db(cursor):
        res = client.post("/api/payment/simulate-success", headers=auth_headers, json={"order_id": bad_order_id})
    assert res.status_code == 400
    cursor.execute.assert_not_called()


def test_simulate_order_not_found(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = None

    with _patch_db(cursor):
        res = client.post("/api/payment/simulate-success", headers=auth_headers, json={"order_id": 999})

    assert res.status_code == 404


def test_simulate_forbidden_for_other_buyer_or_seller(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = _order(buyer_id=2, seller_id=1)

    with _patch_db(cursor):
        res = client.post("/api/payment/simulate-success", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 403
    assert not _has_write_sql(cursor)


def test_simulate_rejects_cancelled_order(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = _order(status="cancelled")

    with _patch_db(cursor):
        res = client.post("/api/payment/simulate-success", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 400
    assert not _has_write_sql(cursor)


@pytest.mark.parametrize("bad_total", [0, -100, None, "NaN", "0.4"])
def test_simulate_rejects_invalid_or_zero_rounded_order_amount(client, auth_headers, bad_total):
    cursor = MagicMock()
    cursor.fetchone.return_value = _order(total_amount=bad_total)

    with _patch_db(cursor):
        res = client.post("/api/payment/simulate-success", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 400
    assert not _has_write_sql(cursor)


def test_simulate_already_paid_returns_flag_without_writing(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.side_effect = [
        _order(status="confirmed"),
        {"id": 12, "status": "completed", "transaction_code": "SHP7_ABC123"},
    ]

    with _patch_db(cursor):
        res = client.post("/api/payment/simulate-success", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 200
    body = res.get_json()
    assert body["already_paid"] is True
    assert "data" not in body
    assert not _has_write_sql(cursor)


def test_simulate_rejects_refunded_payment(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.side_effect = [
        _order(status="pending"),
        {"id": 12, "status": "refunded", "transaction_code": "SHP7_ABC123"},
    ]

    with _patch_db(cursor):
        res = client.post("/api/payment/simulate-success", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 400
    assert not _has_write_sql(cursor)


def test_simulate_rejects_completed_order_without_payment(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.side_effect = [_order(status="completed"), None]

    with _patch_db(cursor):
        res = client.post("/api/payment/simulate-success", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 400
    assert not _has_write_sql(cursor)


def test_simulate_inserts_payment_when_none_exists_and_emits_socket(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.side_effect = [_order(status="pending"), None]
    socketio_mock = MagicMock()

    with _patch_db(cursor), patch.dict(client.application.extensions, {"socketio": socketio_mock}):
        res = client.post("/api/payment/simulate-success", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["order_id"] == 7
    assert data["transaction_code"].startswith("SHP7_SIM")
    assert data["status"] == "completed"
    assert data["is_paid"] is True
    assert data["order_status"] == "confirmed"
    sql_list = _executed_sql(cursor)
    assert any("INSERT INTO PAYMENTS" in sql for sql in sql_list)
    assert any("UPDATE ORDERS" in sql for sql in sql_list)
    socketio_mock.emit.assert_called_once_with(
        "payment_success",
        {"order_id": 7, "status": "completed", "is_paid": True, "order_status": "confirmed"},
        room="user_1",
    )


def test_simulate_reuses_existing_pending_payment_and_keeps_confirmed_order_status(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.side_effect = [
        _order(status="confirmed"),
        {"id": 9, "status": "pending", "transaction_code": "SHP7_EXIST1"},
    ]

    with _patch_db(cursor):
        res = client.post("/api/payment/simulate-success", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["transaction_code"] == "SHP7_EXIST1"
    assert data["order_status"] == "confirmed"
    sql_list = _executed_sql(cursor)
    assert any("UPDATE PAYMENTS" in sql for sql in sql_list)
    assert not any("INSERT INTO PAYMENTS" in sql for sql in sql_list)


def test_simulate_handles_db_exception(client, auth_headers):
    cursor = MagicMock()
    cursor.execute.side_effect = RuntimeError("DB write failure")

    with _patch_db(cursor):
        res = client.post("/api/payment/simulate-success", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 500