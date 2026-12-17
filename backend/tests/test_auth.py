from .conftest import make_user


def test_register_and_login(client):
    headers = make_user(client)
    r = client.get("/api/auth/me", headers=headers)
    assert r.status_code == 200
    assert r.json()["username"] == "alice"


def test_duplicate_username(client):
    make_user(client)
    r = client.post("/api/auth/register", json={"username": "alice", "password": "another1"})
    assert r.status_code == 409


def test_wrong_password(client):
    make_user(client)
    r = client.post("/api/auth/login", data={"username": "alice", "password": "nope-nope"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Wrong username or password"


def test_unknown_user(client):
    r = client.post("/api/auth/login", data={"username": "ghost", "password": "secret123"})
    assert r.status_code == 401


def test_register_validation_message_is_readable(client):
    r = client.post("/api/auth/register", json={"username": "a b", "password": "123"})
    assert r.status_code == 422
    detail = r.json()["detail"]
    assert isinstance(detail, str)
    assert "username" in detail and "password" in detail


def test_protected_routes_need_token(client):
    for method, path in [("get", "/api/sightings"), ("get", "/api/stats"),
                         ("post", "/api/sightings"), ("get", "/api/auth/me")]:
        assert getattr(client, method)(path).status_code == 401


def test_bad_token(client):
    r = client.get("/api/sightings", headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401
