from .conftest import HEADERS, PASSWORD, as_user, create_user


def test_setup_once_and_login(client):
    assert client.get("/api/auth/setup-status").json() == {"needs_setup": True}
    r = client.post("/api/auth/setup", json={"username": "admin", "password": PASSWORD})
    assert r.status_code == 201
    assert r.json()["role"] == "admin"
    assert client.get("/api/auth/me").json()["username"] == "admin"
    assert client.post("/api/auth/setup", json={"username": "other", "password": PASSWORD}).status_code == 409
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"username": "ADMIN", "password": PASSWORD}).status_code == 200


def test_password_is_argon2id(admin):
    from sqlalchemy import select

    from app.db import session_factory
    from app.models import User

    with session_factory()() as db:
        u = db.scalar(select(User).where(User.username == "admin"))
        assert u.password_hash.startswith("$argon2id$")


def test_wrong_password_and_rate_limit(admin):
    admin.cookies.clear()
    for _ in range(5):
        assert admin.post("/api/auth/login", json={"username": "admin", "password": "nope"}).status_code == 401
    r = admin.post("/api/auth/login", json={"username": "admin", "password": PASSWORD})
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0


def test_csrf_header_required(admin):
    r = admin.post("/api/sets", json={"set_number": "1", "name": "x"}, headers={"X-Requested-With": ""})
    assert r.status_code == 403


def test_admin_user_management(admin):
    u = create_user(admin, "kid", role="child")
    assert u["can_import"] is False
    r = admin.patch(f"/api/users/{u['id']}", json={"is_active": False})
    assert r.json()["is_active"] is False
    admin_cookies = dict(admin.cookies)
    admin.cookies.clear()
    assert admin.post("/api/auth/login", json={"username": "kid", "password": PASSWORD}).status_code == 401
    for k, v in admin_cookies.items():
        admin.cookies.set(k, v)
    admin.patch(f"/api/users/{u['id']}", json={"is_active": True})
    assert admin.post(f"/api/users/{u['id']}/reset-password", json={"new_password": "brand-new-pass"}).status_code == 204
    with as_user(admin, "kid", "brand-new-pass") as c:
        assert c.get("/api/auth/me").json()["must_change_password"] is True
        assert c.get("/api/users").status_code == 403
    assert admin.delete(f"/api/users/{u['id']}").status_code == 204


def test_cannot_remove_last_admin(admin):
    me = admin.get("/api/auth/me").json()
    assert admin.patch(f"/api/users/{me['id']}", json={"role": "standard"}).status_code == 409
    assert admin.delete(f"/api/users/{me['id']}").status_code == 409


def test_language_preference_saved(admin):
    assert admin.get("/api/auth/me").json()["language"] is None
    assert admin.patch("/api/auth/me", json={"language": "de"}).json()["language"] == "de"
    assert admin.get("/api/auth/me").json()["language"] == "de"
    assert admin.patch("/api/auth/me", json={"language": "fr"}).status_code == 422


def test_change_password(admin):
    assert admin.post("/api/auth/change-password", json={"current_password": "bad", "new_password": "another-pass1"}).status_code == 400
    assert admin.post("/api/auth/change-password", json={"current_password": PASSWORD, "new_password": "another-pass1"}).status_code == 204
    assert admin.get("/api/auth/me").status_code == 200


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    assert HEADERS
