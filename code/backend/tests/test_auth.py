def test_home_endpoint(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "Secondhand Marketplace API" in res.get_json()["message"]


def test_me_requires_token(client):
    res = client.get("/api/me")
    assert res.status_code == 401


def test_me_with_invalid_token(client):
    res = client.get("/api/me", headers={"Authorization": "Bearer token-sai"})
    assert res.status_code == 401


def test_me_with_valid_token(client, auth_headers):
    res = client.get("/api/me", headers=auth_headers)
    assert res.status_code == 200
    data = res.get_json()
    assert data["current_user"]["user_id"] == 1
    assert data["current_user"]["role"] == "user"


def test_admin_route_blocks_normal_user(client, auth_headers):
    res = client.get("/api/admin/products", headers=auth_headers)
    assert res.status_code == 403


def test_register_validation_short_password(client):
    res = client.post("/api/register", json={
        "email": "test@example.com",
        "password": "123",
        "full_name": "Nguyen Van A"
    })
    assert res.status_code == 400