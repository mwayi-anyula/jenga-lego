"""Booklet covers, profile pictures, non-LEGO items, owned toggle and progress reset."""
import io

from PIL import Image

from .conftest import as_user, create_set, create_user, make_pdf, upload_pdf


def png(w=40, h=30, color=(200, 20, 20)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, "PNG")
    return buf.getvalue()


def test_booklet_cover_falls_back_to_first_page(admin):
    s = create_set(admin)
    m = upload_pdf(admin, s["id"], make_pdf(3)).json()
    assert m["has_custom_cover"] is False
    r = admin.get(m["cover"])
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    img = Image.open(io.BytesIO(r.content))
    assert img.width == 600  # rendered first page
    # Custom image wins; it is re-encoded (PNG in, JPEG out for opaque images).
    r = admin.post(f"/api/manuals/{m['id']}/image", files={"file": ("x.png", png(), "image/png")})
    assert r.status_code == 200, r.text
    custom = r.json()
    assert custom["has_custom_cover"] is True and custom["cover"] != m["cover"]
    assert Image.open(io.BytesIO(admin.get(custom["cover"]).content)).size == (40, 30)
    # Removing it brings the first page back.
    back = admin.delete(f"/api/manuals/{m['id']}/image").json()
    assert back["has_custom_cover"] is False
    assert Image.open(io.BytesIO(admin.get(back["cover"]).content)).width == 600


def test_set_without_picture_uses_first_booklet(admin):
    s = create_set(admin)
    assert s["image"] is None
    upload_pdf(admin, s["id"], make_pdf(2))
    img = admin.get(f"/api/sets/{s['id']}").json()["image"]
    assert img.startswith(f"/api/sets/{s['id']}/cover")
    assert admin.get(img).headers["content-type"] == "image/jpeg"


def test_booklet_image_rejects_non_images(admin):
    s = create_set(admin)
    m = upload_pdf(admin, s["id"]).json()
    r = admin.post(f"/api/manuals/{m['id']}/image", files={"file": ("x.png", b"not an image", "image/png")})
    assert r.status_code == 400


def test_simple_tiles_use_booklet_covers_for_multi_booklet_sets(admin):
    a = create_set(admin, "1", "One")
    admin.post(f"/api/sets/{a['id']}/image", files={"file": ("s.png", png(), "image/png")})
    upload_pdf(admin, a["id"], make_pdf(marker="one"))
    b = create_set(admin, "2", "Two")
    admin.post(f"/api/sets/{b['id']}/image", files={"file": ("s.png", png(), "image/png")})
    upload_pdf(admin, b["id"], make_pdf(marker="two-1"), booklet_number="1")
    upload_pdf(admin, b["id"], make_pdf(marker="two-2"), booklet_number="2")
    tiles = {(t["set_name"], t["booklet_number"]): t["image"] for t in admin.get("/api/simple/booklets").json()}
    assert tiles[("One", 1)].startswith("/api/images/")
    assert "/cover" in tiles[("Two", 1)] and "/cover" in tiles[("Two", 2)]


def test_profile_pictures(admin):
    r = admin.post("/api/auth/me/avatar", files={"file": ("me.png", png(500, 300), "image/png")})
    assert r.status_code == 200, r.text
    me = r.json()
    img = Image.open(io.BytesIO(admin.get(me["avatar"]).content))
    assert img.size == (256, 256)  # square crop

    kid = create_user(admin, "mia", role="child", password="")
    grown = create_user(admin, "dad")
    k = admin.post(f"/api/users/{kid['id']}/avatar", files={"file": ("k.png", png(), "image/png")}).json()
    g = admin.post(f"/api/users/{grown['id']}/avatar", files={"file": ("g.png", png(), "image/png")}).json()
    assert k["avatar"] and g["avatar"]

    admin.cookies.clear()
    profiles = admin.get("/api/auth/profiles").json()
    assert profiles[0]["avatar"] == k["avatar"]
    # Signed out: only passwordless accounts' pictures are served.
    assert admin.get(k["avatar"]).status_code == 200
    assert admin.get(g["avatar"]).status_code == 404
    assert admin.get(me["avatar"]).status_code == 404

    with as_user(admin, "mia", ""):
        assert admin.get(g["avatar"]).status_code == 200
        assert admin.delete("/api/auth/me/avatar").json()["avatar"] is None


def test_non_lego_items(admin):
    r = admin.post("/api/sets", json={"name": "Robot Kit", "brand": "Cobi"})
    assert r.status_code == 201, r.text
    item = r.json()
    assert item["brand"] == "Cobi" and item["set_number"].startswith("cobi-robot-kit") and item["auto_number"] is True
    assert admin.post("/api/sets", json={"name": "Robot Kit", "brand": "Cobi"}).json()["set_number"] != item["set_number"]
    assert admin.post("/api/sets", json={"set_number": "40468", "name": "Taxi", "brand": "lego"}).json()["brand"] == "LEGO"

    facets = admin.get("/api/facets").json()["brands"]
    assert {"name": "Cobi", "count": 2} in facets
    names = [s["name"] for s in admin.get("/api/sets", params={"brand": "Cobi"}).json()["items"]]
    assert names == ["Robot Kit", "Robot Kit"]
    assert admin.patch(f"/api/sets/{item['id']}", json={"brand": "My own"}).json()["brand"] == "My own"

    # Upload into a new non-LEGO item without a number.
    r = admin.post("/api/manuals/upload", data={"new_set_name": "Marble Run", "new_set_brand": "Mould King"},
                   files={"file": ("m.pdf", make_pdf(marker="mk"), "application/pdf")})
    assert r.status_code == 201, r.text
    assert r.json()["set_number"].startswith("mould-king")


def test_owned_toggle_and_reset_progress(admin):
    s = create_set(admin)
    m1 = upload_pdf(admin, s["id"], make_pdf(5, "r1")).json()
    m2 = upload_pdf(admin, s["id"], make_pdf(5, "r2")).json()
    assert admin.put(f"/api/sets/{s['id']}/collection", json={"ownership": "owned"}).json()["ownership"] == "owned"
    admin.put(f"/api/manuals/{m1['id']}/progress", json={"page": 3})
    admin.put(f"/api/manuals/{m2['id']}/progress", json={"page": 2})
    admin.put(f"/api/sets/{s['id']}/build", json={"status": "building", "notes": "keep me"})
    admin.post(f"/api/sets/{s['id']}/sessions")

    create_user(admin, "bob")
    with as_user(admin, "bob"):
        admin.put(f"/api/manuals/{m1['id']}/progress", json={"page": 4})

    assert admin.delete(f"/api/sets/{s['id']}/progress").status_code == 204
    d = admin.get(f"/api/sets/{s['id']}").json()
    assert all(x["progress"] is None for x in d["manuals"])
    assert d["build"]["status"] == "not_started" and d["build"]["notes"] == "keep me"
    assert d["ownership"] == "owned"
    assert admin.get(f"/api/sets/{s['id']}/sessions").json()["sessions"] == []
    with as_user(admin, "bob"):  # other users keep their progress
        assert admin.get(f"/api/manuals/{m1['id']}/progress").json()["page"] == 4
    assert admin.put(f"/api/sets/{s['id']}/collection", json={"ownership": "not_owned"}).json()["ownership"] == "not_owned"


def test_first_page_only_is_not_progress_and_booklet_reset(admin):
    s = create_set(admin)
    m1 = upload_pdf(admin, s["id"], make_pdf(5, "p1")).json()
    m2 = upload_pdf(admin, s["id"], make_pdf(5, "p2")).json()
    assert admin.put(f"/api/manuals/{m1['id']}/progress", json={"page": 1}).json() is None
    assert admin.get(f"/api/manuals/{m1['id']}/progress").json() is None
    assert admin.get("/api/simple/booklets").json()[0]["last_activity"] is None
    admin.put(f"/api/manuals/{m1['id']}/progress", json={"page": 3})
    # Once registered, going back to page 1 is remembered.
    assert admin.put(f"/api/manuals/{m1['id']}/progress", json={"page": 1}).json()["page"] == 1
    admin.put(f"/api/manuals/{m2['id']}/progress", json={"page": 4})
    assert admin.delete(f"/api/manuals/{m1['id']}/progress").status_code == 204
    assert admin.get(f"/api/manuals/{m1['id']}/progress").json() is None
    assert admin.get(f"/api/manuals/{m2['id']}/progress").json()["page"] == 4


def test_owned_when_adding_new_entries(admin):
    assert admin.post("/api/sets", params={"owned": "true"}, json={"set_number": "1", "name": "A"}).json()["ownership"] == "owned"
    assert admin.post("/api/sets", json={"set_number": "2", "name": "B"}).json()["ownership"] == "not_owned"
    r = admin.post("/api/manuals/upload", data={"new_set_number": "3", "new_set_name": "C", "new_set_owned": "true"},
                   files={"file": ("m.pdf", make_pdf(marker="own"), "application/pdf")})
    assert r.status_code == 201
    assert admin.get(f"/api/sets/{r.json()['set_id']}").json()["ownership"] == "owned"
