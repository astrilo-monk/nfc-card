from app.routers import auth as auth_router
from tests.conftest import make_client, register


def test_register_login_me_logout(client):
    user = register(client)
    assert user["email"] == "owner@example.com"
    assert client.get("/api/v1/auth/me").json()["id"] == user["id"]
    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401

    r = client.post("/api/v1/auth/login", json={"email": "OWNER@example.com", "password": "correct-horse-1"})
    assert r.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 200


def test_bootstrap_admin_login(client):
    r = client.post("/api/v1/auth/login", json={"username": "admin", "password": "admin"})
    assert r.status_code == 200
    assert r.json()["email"] == "admin@local.invalid"
    assert client.get("/api/v1/auth/me").status_code == 200


def test_session_cookie_is_httponly(client):
    r = client.post("/api/v1/auth/register", json={"email": "a@example.com", "password": "password-123", "name": "A"})
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_password_is_hashed_not_stored(client):
    from app.db import SessionLocal
    from app.models import User

    register(client, password="super-secret-pw")
    with SessionLocal() as db:
        stored = db.query(User).one().password_hash
    assert "super-secret-pw" not in stored and stored.startswith("scrypt$")


def test_wrong_password_and_unknown_email_look_identical(client):
    register(client)
    a = client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "nope-nope-nope"})
    b = client.post("/api/v1/auth/login", json={"email": "ghost@example.com", "password": "nope-nope-nope"})
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_duplicate_email_and_validation(client):
    register(client)
    assert client.post("/api/v1/auth/register", json={"email": "owner@example.com", "password": "password-123", "name": "X"}).status_code == 409
    assert client.post("/api/v1/auth/register", json={"email": "x@example.com", "password": "short", "name": "X"}).status_code == 422
    assert client.post("/api/v1/auth/register", json={"email": "not-an-email", "password": "password-123", "name": "X"}).status_code == 422


def test_login_rate_limited(client):
    register(client)
    codes = [client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "wrong-password"}).status_code
             for _ in range(12)]
    assert codes[-1] == 429


def test_csrf_header_required_for_mutations():
    from fastapi.testclient import TestClient
    from app.main import app

    bare = TestClient(app)
    r = bare.post("/api/v1/auth/register", json={"email": "a@example.com", "password": "password-123", "name": "A"})
    assert r.status_code == 403


def test_password_reset_flow(client, monkeypatch):
    sent = {}
    monkeypatch.setattr(auth_router, "_send_reset_email", lambda to, link: sent.update(to=to, link=link))
    register(client)
    other_device = make_client()
    other_device.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "correct-horse-1"})

    # Unknown emails get the same response and send nothing.
    assert client.post("/api/v1/auth/password-reset/request", json={"email": "ghost@example.com"}).status_code == 202
    assert not sent
    assert client.post("/api/v1/auth/password-reset/request", json={"email": "owner@example.com"}).status_code == 202
    token = sent["link"].split("token=")[1]

    assert client.post("/api/v1/auth/password-reset/confirm", json={"token": "bogus", "password": "new-password-1"}).status_code == 400
    assert client.post("/api/v1/auth/password-reset/confirm", json={"token": token, "password": "new-password-1"}).status_code == 204
    # Token is single-use, and existing sessions are revoked.
    assert client.post("/api/v1/auth/password-reset/confirm", json={"token": token, "password": "another-pass-1"}).status_code == 400
    assert other_device.get("/api/v1/auth/me").status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "new-password-1"}).status_code == 200


def test_change_password_signs_out_other_devices(client):
    register(client)
    other = make_client()
    other.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "correct-horse-1"})
    assert client.post("/api/v1/auth/change-password", json={"current_password": "wrong", "new_password": "new-password-1"}).status_code == 400
    assert client.post("/api/v1/auth/change-password", json={"current_password": "correct-horse-1", "new_password": "new-password-1"}).status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 200
    assert other.get("/api/v1/auth/me").status_code == 401
