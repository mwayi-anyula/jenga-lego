import io
import time
import zipfile

from app.services import backups

from .conftest import PASSWORD, create_set, create_user, make_pdf, upload_pdf


def wait_backup(client):
    for _ in range(200):
        st = client.get("/api/backups/state").json()
        if not st["running"]:
            return st
        time.sleep(0.05)
    raise AssertionError("backup did not finish")


def test_backup_create_validate_restore(admin):
    s = create_set(admin)
    m = upload_pdf(admin, s["id"], make_pdf(2, "keep")).json()
    admin.put(f"/api/sets/{s['id']}/collection", json={"ownership": "owned"})
    admin.put(f"/api/manuals/{m['id']}/progress", json={"page": 2})
    assert admin.post("/api/backups").status_code == 202
    st = wait_backup(admin)
    assert st["error"] == ""
    lst = admin.get("/api/backups").json()["backups"]
    name = lst[0]["name"]
    assert lst[0]["counts"]["manuals"] == 1
    assert admin.post(f"/api/backups/{name}/validate").json()["valid"] is True
    dl = admin.get(f"/api/backups/{name}/download")
    assert dl.status_code == 200 and zipfile.ZipFile(io.BytesIO(dl.content)).read("manifest.json")

    # Change things after the backup.
    create_set(admin, "999", "Later set")
    admin.delete(f"/api/manuals/{m['id']}")
    create_user(admin, "later")

    assert admin.post(f"/api/backups/{name}/restore", json={"confirm": "yes"}).status_code == 400
    r = admin.post(f"/api/backups/{name}/restore", json={"confirm": "RESTORE"})
    assert r.status_code == 200, r.text
    assert r.json()["safety_backup"].startswith("jenga-backup-")
    # Session survives because it existed in the backup? Not guaranteed - log in again.
    admin.cookies.clear()
    assert admin.post("/api/auth/login", json={"username": "admin", "password": PASSWORD}).status_code == 200
    sets = admin.get("/api/sets").json()
    assert [x["set_number"] for x in sets["items"]] == ["40468"]
    d = admin.get(f"/api/sets/{s['id']}").json()
    assert d["ownership"] == "owned" and d["manuals"][0]["progress"]["page"] == 2
    assert admin.get(f"/api/manuals/{m['id']}/file").content.startswith(b"%PDF")
    assert "later" not in [u["username"] for u in admin.get("/api/users").json()]


def test_invalid_backup_upload_rejected(admin):
    r = admin.post("/api/backups/upload", files={"file": ("jenga-backup-x.zip", b"not a zip", "application/zip")})
    assert r.status_code == 400
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("manifest.json", '{"app": "jenga-lego", "format": 1}')
        zf.writestr("../evil.txt", "x")
    r = admin.post("/api/backups/upload", files={"file": ("jenga-backup-evil.zip", buf.getvalue(), "application/zip")})
    assert r.status_code == 400 and "unsafe" in r.json()["detail"]["detail"]
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("manifest.json", '{"app": "other"}')
    assert admin.post("/api/backups/upload", files={"file": ("a.zip", buf.getvalue(), "application/zip")}).status_code == 400


def test_backup_upload_roundtrip_and_names(admin):
    create_set(admin)
    name = backups.create_backup("manual")
    data = admin.get(f"/api/backups/{name}/download").content
    admin.delete(f"/api/backups/{name}")
    r = admin.post("/api/backups/upload", files={"file": (name, data, "application/zip")})
    assert r.status_code == 201 and r.json()["manifest"]["counts"]["sets"] == 1
    assert admin.get("/api/backups/..%2Fdatabase/download").status_code in (400, 404)
    assert admin.get("/api/backups/evil.zip/download").status_code == 400


def test_schedule_and_admin_only(admin):
    r = admin.put("/api/backups/schedule", json={"enabled": True, "interval_hours": 24, "keep": 2})
    assert r.json()["enabled"] is True
    assert backups.scheduler.tick() is True
    assert backups.scheduler.tick() is False  # not due yet
    assert any("scheduled" in b["name"] for b in admin.get("/api/backups").json()["backups"])
    create_user(admin, "bob")
    admin.cookies.clear()
    admin.post("/api/auth/login", json={"username": "bob", "password": PASSWORD})
    assert admin.get("/api/backups").status_code == 403
    assert admin.post("/api/backups").status_code == 403
