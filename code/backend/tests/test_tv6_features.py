"""
Automated Test Suite for TV6 & System Robustness
Kiểm thử tự động các tính năng TV6 và độ bền hệ thống dưới tải cao (High Concurrency)
"""

import concurrent.futures
import os

import pytest
import requests

BASE_URL = "http://127.0.0.1:5000"


def _server_is_up():
    try:
        requests.get(f"{BASE_URL}/", timeout=2)
        return True
    except requests.exceptions.RequestException:
        return False


@pytest.fixture(scope="module", autouse=True)
def require_live_server():
    """Các test trong tệp này là test tích hợp: cần server + MySQL thật đang chạy."""
    if not _server_is_up():
        pytest.skip(f"Server chưa chạy tại {BASE_URL} (chạy `python main.py` trước); bỏ qua test tích hợp.")


def test_categories_endpoint():
    """Kiểm tra endpoint lấy danh mục hàng hóa."""
    res = requests.get(f"{BASE_URL}/api/categories", timeout=5)
    assert res.status_code == 200
    data = res.json()
    assert "categories" in data
    assert len(data["categories"]) > 0
    print("\n[PASS] GET /api/categories returns 200 and categories list.")


def test_concurrency_connection_pool():
    """
    Kiểm tra khả năng chịu tải đồng thời (High Concurrency).
    Giả lập 25 luồng người dùng truy cập cơ sở dữ liệu cùng một lúc
    để xác nhận DBUtils.PooledDB hoạt động hoàn hảo, không bị đơ hoặc 'Too many connections'.
    """
    def make_request(_):
        r = requests.get(f"{BASE_URL}/api/categories", timeout=5)
        return r.status_code

    with concurrent.futures.ThreadPoolExecutor(max_workers=25) as executor:
        futures = [executor.submit(make_request, i) for i in range(25)]
        results = [f.result() for f in concurrent.futures.as_completed(futures)]

    assert len(results) == 25
    assert all(code == 200 for code in results)
    print("\n[PASS] Concurrency Test: 25 simultaneous queries succeeded (100% status 200 via PooledDB).")


def test_security_auth_and_sql_injection():
    """
    Kiểm tra bảo mật:
    1. Thiếu token hoặc token rác bị từ chối với mã 401.
    2. SQL Injection trong tham số tìm kiếm `q` không làm crash DB.
    """
    # 1. Test Auth 401
    r_unauth = requests.post(f"{BASE_URL}/api/payment/create-qr", json={"order_id": 1}, timeout=5)
    assert r_unauth.status_code == 401

    r_status_unauth = requests.get(f"{BASE_URL}/api/payment/status/1", timeout=5)
    assert r_status_unauth.status_code == 401

    r_fake_token = requests.get(
        f"{BASE_URL}/api/chat/conversations",
        headers={"Authorization": "Bearer fake_token_abc_xyz"},
        timeout=5,
    )
    assert r_fake_token.status_code == 401

    # 2. Test SQL Injection với tham số tìm kiếm đúng (`q`)
    sqli_payload = "' OR '1'='1' -- "
    r_sqli = requests.get(
        f"{BASE_URL}/api/products",
        params={"q": sqli_payload},
        timeout=5,
    )
    assert r_sqli.status_code == 200  # Phải trả về 200 bình thường, không 500
    print("\n[PASS] Security & SQL Injection Protection verified.")


def test_vietqr_payment_flow():
    """
    Smoke test tích hợp cho các tính năng TV6 trên server + MySQL thật:
    1. Đăng ký & đăng nhập (xác nhận JWT_SECRET đã cấu hình trên server)
    2. Chat API đọc được bảng MESSAGES (migration đã chạy)
    3. Payment status API yêu cầu JWT (401 nếu thiếu token) và trả 404 với đơn không tồn tại
    4. create-qr với đơn không tồn tại trả 404 (route và xác thực JWT hoạt động)
    Luồng tạo mã VietQR thành công được kiểm thử offline ở tests/test_payment.py.
    """
    # Tạo user test
    test_email = f"test_tv6_{os.urandom(4).hex()}@example.com"
    r_reg = requests.post(
        f"{BASE_URL}/api/register",
        json={
            "email": test_email,
            "password": "Password123@",
            "full_name": "Test TV6 User",
            "phone": "0912345678",
        },
        timeout=5,
    )
    assert r_reg.status_code in [201, 200, 400], (
        f"POST /api/register lỗi {r_reg.status_code}: {r_reg.text}"
    )

    # Đăng nhập lấy JWT Token
    r_login = requests.post(
        f"{BASE_URL}/api/login",
        json={
            "email": test_email,
            "password": "Password123@",
        },
        timeout=5,
    )
    assert r_login.status_code == 200, (
        f"POST /api/login lỗi {r_login.status_code}: {r_login.text} "
        "(nếu báo thiếu JWT_SECRET: thêm JWT_SECRET vào code/backend/.env rồi khởi động lại server)"
    )
    token = r_login.json().get("token")
    headers = {"Authorization": f"Bearer {token}"}

    # Kiểm tra endpoint chat conversations
    r_conv = requests.get(f"{BASE_URL}/api/chat/conversations", headers=headers, timeout=5)
    assert r_conv.status_code == 200, (
        f"GET /api/chat/conversations lỗi {r_conv.status_code}: {r_conv.text} "
        "(kiểm tra bảng MESSAGES; chạy database/migrate_tv6.py nếu chưa migrate)"
    )

    # Payment status API bắt buộc JWT và trả 404 nếu đơn không tồn tại
    r_status_unauth = requests.get(f"{BASE_URL}/api/payment/status/999999999", timeout=5)
    assert r_status_unauth.status_code == 401, (
        f"GET /api/payment/status không kèm token mong đợi 401, nhận {r_status_unauth.status_code}"
    )

    r_status = requests.get(
        f"{BASE_URL}/api/payment/status/999999999",
        headers=headers,
        timeout=5,
    )
    assert r_status.status_code == 404, (
        f"GET /api/payment/status mong đợi 404 cho đơn không tồn tại, nhận {r_status.status_code}: {r_status.text} "
        "(kiểm tra bảng PAYMENTS; chạy database/migrate_tv6.py nếu chưa migrate)"
    )

    # create-qr với đơn không tồn tại phải trả 404 (xác thực JWT + truy vấn ORDERS hoạt động)
    r_qr = requests.post(
        f"{BASE_URL}/api/payment/create-qr",
        json={"order_id": 999999999},
        headers=headers,
        timeout=5,
    )
    assert r_qr.status_code == 404, (
        f"POST /api/payment/create-qr mong đợi 404, nhận {r_qr.status_code}: {r_qr.text}"
    )

    print("\n[PASS] TV6 smoke flow: Register, Login JWT, Chat + Payment tables, status/create-qr 404 verified.")


if __name__ == "__main__":
    pytest.main(["-v", __file__])