"""
Kiểm thử offline cho API thanh toán VietQR (app/routes/payment.py).

Giả lập get_db_cursor nên không cần MySQL hay server đang chạy.
Luồng tích hợp với server + MySQL thật nằm ở tests/test_tv6_features.py.
"""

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
    cursor.fetchone.return_value = _order(status="confirmed")

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 400
    assert not any("INSERT INTO PAYMENTS" in sql for sql in _executed_sql(cursor))


def test_create_qr_success_returns_vietqr_link(client, auth_headers):
    cursor = MagicMock()
    cursor.fetchone.return_value = _order()

    with _patch_db(cursor):
        res = client.post("/api/payment/create-qr", headers=auth_headers, json={"order_id": 7})

    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["order_id"] == 7
    assert data["amount"] == 150000
    assert data["transaction_code"].startswith("SHP7_")
    assert data["qr_url"].startswith("https://img.vietqr.io/image/")
    assert "amount=150000" in data["qr_url"]
    # Giao dịch phải được ghi vào bảng PAYMENTS
    assert any("INSERT INTO PAYMENTS" in sql for sql in _executed_sql(cursor))


def test_payment_status_without_payment_returns_pending(client):
    cursor = MagicMock()
    cursor.fetchone.return_value = None

    with _patch_db(cursor):
        res = client.get("/api/payment/status/7")

    assert res.status_code == 200
    assert res.get_json()["status"] == "pending"
