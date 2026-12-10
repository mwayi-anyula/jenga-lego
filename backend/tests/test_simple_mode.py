"""Optional passwords and the simple (child-friendly) interface."""
import time

from .conftest import PASSWORD, as_user, create_set, create_user, make_pdf, upload_pdf


def test_passwordless_account_login_and_profiles(admin):
    kid = create_user(admin, "mia", role="child", password="", display_name="Mia")
    assert kid["has_password"] is False
    assert kid["ui_mode"] == "simple"  # children default to the simple interface
    create_user(admin, "dad")  # has a password: not listed

    admin.cookies.clear()
    profiles = admin.get("/api/auth/profiles").json()
    assert [p["username"] for p in profiles] == ["mia"]

    r = admin.post("/api/auth/login", json={"username": "mia"})
    assert r.status_code == 200, r.text
    assert r.json()["ui_mode"] == "simple"
    # A wrong (non-empty) password still fails for a passwordless account.
    admin.cookies.clear()
    assert admin.post("/api/auth/login", json={"username": "mia", "password": "whatever1"}).status_code == 401
    # Accounts with a password still need it.
    assert admin.post("/api/auth/login", json={"username": "dad", "password": ""}).status_code == 401


def test_short_password_rejected_but_empty_allowed(admin):
    r = admin.post("/api/users", json={"username": "x1", "password": "short"})
    assert r.status_code == 422
    assert admin.post("/api/users", json={"username": "x2"}).status_code == 201


def test_setup_without_password(client):
    r = client.post("/api/auth/setup", json={"username": "admin"})
    assert r.status_code == 201
    assert r.json()["has_password"] is False
    client.cookies.clear()
    assert client.post("/api/auth/login", json={"username": "admin", "password": ""}).status_code == 200


def test_change_password_add_and_remove(admin):
    create_user(admin, "sam", password="")
    with as_user(admin, "sam", ""):
        assert admin.post("/api/auth/change-password", json={"new_password": PASSWORD}).status_code == 204
        assert admin.get("/api/auth/me").json()["has_password"] is True
        assert admin.post("/api/auth/change-password", json={"current_password": "", "new_password": ""}).status_code == 400
        r = admin.post("/api/auth/change-password", json={"current_password": PASSWORD, "new_password": ""})
        assert r.status_code == 204
        assert admin.get("/api/auth/me").json()["has_password"] is False


def test_admin_clears_password_without_forcing_change(admin):
    u = create_user(admin, "lea")
    r = admin.post(f"/api/users/{u['id']}/reset-password", json={"new_password": "", "must_change": True})
    assert r.status_code == 204
    lea = next(x for x in admin.get("/api/users").json() if x["username"] == "lea")
    assert lea["has_password"] is False and lea["must_change_password"] is False


def test_ui_mode_per_user(admin):
    assert admin.get("/api/auth/me").json()["ui_mode"] == "full"
    assert admin.patch("/api/auth/me", json={"ui_mode": "simple"}).json()["ui_mode"] == "simple"
    assert admin.patch("/api/auth/me", json={"ui_mode": "full"}).json()["ui_mode"] == "full"
    assert admin.patch("/api/auth/me", json={"ui_mode": "fancy"}).status_code == 422

    kid = create_user(admin, "ben", role="child", password="")
    with as_user(admin, "ben", ""):
        assert admin.patch("/api/auth/me", json={"ui_mode": "full"}).status_code == 403
        assert admin.patch("/api/auth/me", json={"theme": "dark"}).status_code == 200
    assert admin.patch(f"/api/users/{kid['id']}", json={"ui_mode": "full"}).json()["ui_mode"] == "full"
    std = create_user(admin, "std", ui_mode="simple")
    assert std["ui_mode"] == "simple"


def test_simple_booklets_order(admin):
    a = create_set(admin, "1001", "Alpha")
    b = create_set(admin, "1002", "Bravo")
    c = create_set(admin, "1003", "Charlie")
    create_set(admin, "1004", "Delta")  # no booklets: never shown
    a1 = upload_pdf(admin, a["id"], make_pdf(marker="a1"), name="A1", booklet_number="1").json()
    upload_pdf(admin, a["id"], make_pdf(marker="a2"), name="A2", booklet_number="2")
    b1 = upload_pdf(admin, b["id"], make_pdf(marker="b1"), name="B1").json()
    upload_pdf(admin, c["id"], make_pdf(marker="c1"), name="C1")

    # Nothing built yet: alphabetical.
    names = [x["set_name"] for x in admin.get("/api/simple/booklets").json()]
    assert names == ["Alpha", "Alpha", "Bravo", "Charlie"]

    admin.put(f"/api/manuals/{a1['id']}/progress", json={"page": 2})
    time.sleep(0.01)
    admin.put(f"/api/sets/{c['id']}/build", json={"status": "building"})
    time.sleep(0.01)
    admin.put(f"/api/manuals/{b1['id']}/progress", json={"page": 1})

    rows = admin.get("/api/simple/booklets").json()
    assert [(x["set_name"], x["booklet_number"]) for x in rows] == [("Bravo", 1), ("Charlie", 1), ("Alpha", 1), ("Alpha", 2)]
    alpha1 = rows[2]
    assert alpha1["page"] == 2 and alpha1["booklet_count"] == 2 and alpha1["manual_id"] == a1["id"]

    # Ordering is per user.
    create_user(admin, "kid", role="child", password="")
    with as_user(admin, "kid", ""):
        names = [x["set_name"] for x in admin.get("/api/simple/booklets").json()]
        assert names == ["Alpha", "Alpha", "Bravo", "Charlie"]
