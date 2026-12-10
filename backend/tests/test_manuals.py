from .conftest import as_user, create_set, create_user, make_pdf, upload_pdf


def test_upload_validate_and_dedupe(admin):
    s = create_set(admin)
    pdf = make_pdf(3, "a")
    r = upload_pdf(admin, s["id"], pdf, name="Booklet 1", language="en", booklet_number="1", description="Main")
    assert r.status_code == 201, r.text
    m = r.json()
    assert m["page_count"] == 3 and m["language"] == "en" and len(m["sha256"]) == 64
    dup = upload_pdf(admin, s["id"], pdf)
    assert dup.status_code == 409 and dup.json()["detail"]["code"] == "duplicate_pdf"
    assert dup.json()["detail"]["manual_id"] == m["id"]
    other = create_set(admin, "40650", "Defender")
    assert upload_pdf(admin, other["id"], pdf).status_code == 409  # dedupe across sets
    bad = upload_pdf(admin, s["id"], b"%PDF-1.4 this is garbage")
    assert bad.status_code == 400 and bad.json()["detail"]["code"] == "invalid_pdf"
    notpdf = admin.post("/api/manuals/upload", data={"set_id": s["id"]}, files={"file": ("x.txt", b"hello", "text/plain")})
    assert notpdf.status_code == 400
    assert len(admin.get(f"/api/sets/{s['id']}").json()["manuals"]) == 1


def test_upload_creates_new_set(admin):
    r = admin.post(
        "/api/manuals/upload",
        data={"new_set_number": "40650", "new_set_name": "Klassischer Land Rover Defender", "new_set_theme": "Other",
              "new_set_year": "2023", "new_set_pieces": "150", "new_set_age": "8+"},
        files={"file": ("bi.pdf", make_pdf(1, "x"), "application/pdf")},
    )
    assert r.status_code == 201, r.text
    s = admin.get(f"/api/sets/{r.json()['set_id']}").json()
    assert s["set_number"] == "40650" and s["age_min"] == 8 and s["pieces"] == 150
    # Uploading never marks as owned.
    assert s["ownership"] == "not_owned"
    # Booklet numbering continues.
    r2 = admin.post("/api/manuals/upload", data={"new_set_number": "40650"}, files={"file": ("b2.pdf", make_pdf(1, "yy"), "application/pdf")})
    assert r2.json()["booklet_number"] == 2


def test_rename_replace_download_delete(admin):
    s = create_set(admin)
    m = upload_pdf(admin, s["id"], make_pdf(2, "orig")).json()
    r = admin.patch(f"/api/manuals/{m['id']}", json={"name": "Renamed", "language": "de"})
    assert r.json()["name"] == "Renamed"
    f = admin.get(f"/api/manuals/{m['id']}/file")
    assert f.status_code == 200 and f.headers["content-type"] == "application/pdf" and f.content.startswith(b"%PDF")
    assert "inline" in f.headers["content-disposition"]
    d = admin.get(f"/api/manuals/{m['id']}/file", params={"download": 1})
    assert "attachment" in d.headers["content-disposition"]
    rng = admin.get(f"/api/manuals/{m['id']}/file", headers={"Range": "bytes=0-9"})
    assert rng.status_code == 206 and len(rng.content) == 10
    new = make_pdf(5, "replacement")
    rep = admin.post(f"/api/manuals/{m['id']}/replace", files={"file": ("n.pdf", new, "application/pdf")})
    assert rep.status_code == 200 and rep.json()["page_count"] == 5
    assert admin.get(f"/api/manuals/{m['id']}/file").content == new
    assert admin.delete(f"/api/manuals/{m['id']}").status_code == 204
    assert admin.get(f"/api/manuals/{m['id']}/file").status_code == 404


def test_upload_permission(admin):
    s = create_set(admin)
    create_user(admin, "kid", role="child")
    with as_user(admin, "kid") as kid:
        assert upload_pdf(kid, s["id"]).status_code == 403
        assert kid.get("/api/sets").status_code == 200


def test_reading_progress_isolated_per_user(admin):
    s = create_set(admin)
    m = upload_pdf(admin, s["id"], make_pdf(10, "p")).json()
    assert admin.put(f"/api/manuals/{m['id']}/progress", json={"page": 7, "zoom": 1.5, "zoom_mode": "custom"}).status_code == 200
    assert admin.put(f"/api/manuals/{m['id']}/progress", json={"page": 99}).json()["page"] == 10  # clamped
    admin.put(f"/api/manuals/{m['id']}/progress", json={"page": 7, "zoom": 1.5, "zoom_mode": "custom"})
    create_user(admin, "bob")
    with as_user(admin, "bob") as bob:
        assert bob.get(f"/api/manuals/{m['id']}/progress").json() is None
        bob.put(f"/api/manuals/{m['id']}/progress", json={"page": 2})
        # Same shared file for both users
        assert bob.get(f"/api/manuals/{m['id']}/file").status_code == 200
    assert admin.get(f"/api/manuals/{m['id']}/progress").json() == {"page": 7, "zoom": 1.5, "zoom_mode": "custom"}
    detail = admin.get(f"/api/manuals/{m['id']}").json()
    assert detail["progress"]["page"] == 7 and detail["set"]["set_number"] == "40468"
