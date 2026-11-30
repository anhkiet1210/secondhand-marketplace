import io
from contextlib import contextmanager
from unittest.mock import MagicMock, patch
import base64


def test_create_product_invalid_price(client, auth_headers):
    res = client.post(
        "/api/products",
        headers=auth_headers,
        json={
            "title": "Laptop cu",
            "price": -50000,
            "condition_status": "good",
            "category_id": 1,
            "images": ["https://example.com/1.jpg"],
        },
    )
    assert res.status_code == 400


VALID_1X1_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)

@patch("main.cloudinary_is_configured", return_value=True)
@patch("main.upload_image")
def test_upload_image_success(mock_upload, _mock_cfg, client, auth_headers):
    # Giả lập kết quả trả về từ Cloudinary
    mock_upload.return_value = {
        "url": "https://res.cloudinary.com/demo/image/upload/sample.png",
        "public_id": "products/sample_123",
    }

    fake_img = (io.BytesIO(VALID_1X1_PNG), "test.png")
    res = client.post(
        "/api/upload",
        headers=auth_headers,
        data={"images": fake_img},
        content_type="multipart/form-data",
    )

    assert res.status_code == 200, res.get_json()


def test_upload_image_rejects_invalid_extension(client, auth_headers):
    fake_file = (io.BytesIO(b"not-an-image"), "malware.exe")
    res = client.post(
        "/api/upload",
        headers=auth_headers,
        data={"images": fake_file},
        content_type="multipart/form-data",
    )
    assert res.status_code == 400


def test_create_product_rejects_non_finite_price(client, auth_headers):
    res = client.post(
        "/api/products",
        headers=auth_headers,
        json={
            "title": "Laptop cu",
            "price": "nan",
            "condition_status": "good",
            "category_id": 1,
            "images": ["https://example.com/1.jpg"],
        },
    )
    assert res.status_code == 400


def test_create_product_rejects_more_than_three_images(client, auth_headers):
    res = client.post(
        "/api/products",
        headers=auth_headers,
        json={
            "title": "Laptop cu",
            "price": 5000000,
            "condition_status": "good",
            "category_id": 1,
            "images": [f"https://example.com/{i}.jpg" for i in range(4)],
        },
    )
    assert res.status_code == 400


def test_add_to_cart_requires_product_id(client, auth_headers):
    res = client.post("/api/cart", headers=auth_headers, json={})
    assert res.status_code == 400


def test_create_order_requires_shipping_info(client, auth_headers):
    res = client.post("/api/orders", headers=auth_headers, json={"shipping_name": "An"})
    assert res.status_code == 400


def test_update_order_status_rejects_invalid_status(client, auth_headers):
    res = client.patch("/api/orders/1/status", headers=auth_headers, json={"status": "shipped"})
    assert res.status_code == 400


def test_login_requires_email_and_password(client):
    res = client.post("/api/login", json={"email": "a@example.com"})
    assert res.status_code == 400


def test_get_categories_mocked_db(client):
    # Giả lập cursor trả về danh mục (main.py dùng get_db_cursor, không còn get_db_connection)
    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = [
        {"id": 1, "name": "Điện tử", "slug": "dien-tu"},
        {"id": 2, "name": "Sách", "slug": "sach"},
    ]

    @contextmanager
    def fake_get_db_cursor(commit=False):
        yield mock_cursor

    with patch("main.get_db_cursor", fake_get_db_cursor):
        res = client.get("/api/categories")

    assert res.status_code == 200
    data = res.get_json()
    assert len(data["categories"]) == 2
    assert data["categories"][0]["slug"] == "dien-tu"


# tests/test_products.py
def test_socketio_connect(socket_client):
    assert socket_client.is_connected() is True

def test_socketio_rejects_without_token(anon_socket_client):
    assert anon_socket_client.is_connected() is False