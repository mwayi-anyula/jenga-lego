from .conftest import as_user, create_set, create_user, upload_pdf


def seed(admin):
    a = create_set(admin, "40468", "Yellow Taxi", theme="Other", year=2021, pieces=124, age_min=7, age_label="7+")
    b = create_set(admin, "40650", "Klassischer Land Rover Defender", theme="Other", year=2023, pieces=150, age_min=8, age_label="8+")
    c = create_set(admin, "10497", "Galaxy Explorer", theme="Icons", subtheme="Space", year=2022, pieces=1254, age_min=18, age_label="18+",
                   keywords="spaceship classic")
    return a, b, c


def ids(r):
    return [s["set_number"] for s in r.json()["items"]]


def test_search_and_filters(admin):
    a, b, c = seed(admin)
    assert upload_pdf(admin, a["id"]).status_code == 201
    assert ids(admin.get("/api/sets", params={"q": "taxi"})) == ["40468"]
    assert ids(admin.get("/api/sets", params={"q": "#40650"})) == ["40650"]
    assert ids(admin.get("/api/sets", params={"q": "spaceship"})) == ["10497"]
    assert set(ids(admin.get("/api/sets", params={"theme": "Other"}))) == {"40468", "40650"}
    assert ids(admin.get("/api/sets", params={"subtheme": "Space"})) == ["10497"]
    assert ids(admin.get("/api/sets", params={"age_min": 8, "age_max": 12})) == ["40650"]
    assert ids(admin.get("/api/sets", params={"pieces_min": 130, "pieces_max": 2000, "sort": "pieces"})) == ["40650", "10497"]
    assert ids(admin.get("/api/sets", params={"year_min": 2022, "year_max": 2023, "sort": "year", "order": "desc"})) == ["40650", "10497"]
    assert ids(admin.get("/api/sets", params={"has_manuals": True})) == ["40468"]
    assert set(ids(admin.get("/api/sets", params={"has_manuals": False}))) == {"40650", "10497"}
    assert ids(admin.get("/api/sets", params={"theme": "Other", "year_min": 2022})) == ["40650"]
    assert ids(admin.get("/api/sets", params={"sort": "number"})) == ["10497", "40468", "40650"]
    assert ids(admin.get("/api/sets", params={"sort": "age", "order": "desc"}))[0] == "10497"


def test_ownership_and_build_filters_are_per_user(admin):
    a, b, c = seed(admin)
    admin.put(f"/api/sets/{a['id']}/collection", json={"ownership": "owned"})
    admin.put(f"/api/sets/{b['id']}/collection", json={"ownership": "wishlist"})
    admin.put(f"/api/sets/{c['id']}/build", json={"status": "building"})
    assert ids(admin.get("/api/sets", params={"ownership": "owned"})) == ["40468"]
    assert ids(admin.get("/api/sets", params={"ownership": "wishlist"})) == ["40650"]
    assert ids(admin.get("/api/sets", params={"ownership": "not_owned"})) == ["10497"]
    assert ids(admin.get("/api/sets", params={"build_status": "building"})) == ["10497"]
    create_user(admin, "bob")
    with as_user(admin, "bob") as bob:
        assert ids(bob.get("/api/sets", params={"ownership": "owned"})) == []
        assert len(ids(bob.get("/api/sets", params={"ownership": "not_owned"}))) == 3
        assert ids(bob.get("/api/sets", params={"build_status": "building"})) == []


def test_pagination(admin):
    for i in range(30):
        create_set(admin, f"{1000 + i}", f"Set {i:02d}")
    r = admin.get("/api/sets", params={"page_size": 10, "page": 3, "sort": "number"}).json()
    assert r["total"] == 30 and r["pages"] == 3 and len(r["items"]) == 10
    assert r["items"][0]["set_number"] == "1020"


def test_facets_and_categories(admin):
    seed(admin)
    f = admin.get("/api/facets").json()
    names = {t["name"]: t for t in f["themes"]}
    assert names["Other"]["count"] == 2
    assert names["Icons"]["subthemes"] == [{"name": "Space", "count": 1}]
    assert f["year_range"] == [2021, 2023]
    cats = admin.get("/api/categories").json()
    assert {c["name"] for c in cats} == {"Other", "Icons"}


def test_set_crud_permissions(admin):
    a, *_ = seed(admin)
    assert admin.post("/api/sets", json={"set_number": "40468", "name": "dup"}).status_code == 409
    r = admin.patch(f"/api/sets/{a['id']}", json={"description": "A classic NYC cab"})
    assert r.json()["description"] == "A classic NYC cab"
    create_user(admin, "kid", role="child")
    with as_user(admin, "kid") as kid:
        assert kid.get(f"/api/sets/{a['id']}").status_code == 200
        assert kid.patch(f"/api/sets/{a['id']}", json={"name": "x"}).status_code == 403
        assert kid.post("/api/sets", json={"set_number": "1", "name": "x"}).status_code == 403
    assert admin.delete(f"/api/sets/{a['id']}").status_code == 204
    assert admin.get(f"/api/sets/{a['id']}").status_code == 404


def test_set_image_upload_and_path_traversal(admin):
    a, *_ = seed(admin)
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    r = admin.post(f"/api/sets/{a['id']}/image", files={"file": ("x.png", png, "image/png")})
    assert r.status_code == 200 and r.json()["image"].startswith("/api/images/sets/40468.png")
    assert admin.get("/api/images/sets/40468.png").content == png
    assert admin.get("/api/images/../database/jenga.db").status_code in (400, 404)
    assert admin.get("/api/images/%2e%2e/database/jenga.db").status_code in (400, 404)
    bad = admin.post(f"/api/sets/{a['id']}/image", files={"file": ("x.png", b"<svg></svg>", "image/svg+xml")})
    assert bad.status_code == 400
