import io
from unittest.mock import MagicMock, patch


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


@patch("main.upload_image")
def test_upload_image_success(mock_upload, client, auth_headers):
    # Giả lập kết quả trả về từ Cloudinary
    mock_upload.return_value = {
        "url": "https://res.cloudinary.com/demo/image/upload/sample.jpg",
        "public_id": "products/sample_123",
    }

    fake_img = (io.BytesIO(b"fake-image-bytes"), "test.jpg")
    res = client.post(
        "/api/upload",
        headers=auth_headers,
        data={"images": fake_img},
        content_type="multipart/form-data",
    )

    assert res.status_code == 200
    data = res.get_json()
    assert data["urls"] == ["https://res.cloudinary.com/demo/image/upload/sample.jpg"]
    assert data["images"][0]["public_id"] == "products/sample_123"
    mock_upload.assert_called_once()


def test_upload_image_rejects_invalid_extension(client, auth_headers):
    fake_file = (io.BytesIO(b"not-an-image"), "malware.exe")
    res = client.post(
        "/api/upload",
        headers=auth_headers,
        data={"images": fake_file},
        content_type="multipart/form-data",
    )
    assert res.status_code == 400


@patch("main.get_db_connection")
def test_get_categories_mocked_db(mock_get_conn, client):
    # Giả lập connection & cursor trả về danh mục
    mock_cursor = MagicMock()
    mock_cursor.fetchall.return_value = [
        {"id": 1, "name": "Điện tử", "slug": "dien-tu"},
        {"id": 2, "name": "Sách", "slug": "sach"},
    ]
    mock_conn = MagicMock()
    mock_conn.cursor.return_value.__enter__.return_value = mock_cursor
    mock_get_conn.return_value = mock_conn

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