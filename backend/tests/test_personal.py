from .conftest import as_user, create_set, create_user, make_pdf, upload_pdf


def test_collection_details_and_isolation(admin):
    s = create_set(admin)
    r = admin.put(f"/api/sets/{s['id']}/collection", json={
        "ownership": "owned", "purchase_date": "2024-05-01", "purchase_price": 12.99, "currency": "EUR",
        "location": "Shelf A", "notes": "Gift"})
    assert r.status_code == 200 and r.json()["location"] == "Shelf A"
    create_user(admin, "bob")
    with as_user(admin, "bob") as bob:
        d = bob.get(f"/api/sets/{s['id']}").json()
        assert d["ownership"] == "not_owned" and d["collection"]["notes"] == ""
    d = admin.get(f"/api/sets/{s['id']}").json()
    assert d["collection"]["purchase_price"] == 12.99


def test_wishlist_priority_and_move_to_owned(admin):
    a = create_set(admin, "1", "A")
    b = create_set(admin, "2", "B")
    admin.put(f"/api/sets/{a['id']}/collection", json={"ownership": "wishlist", "wishlist_priority": 4, "target_price": 20})
    admin.put(f"/api/sets/{b['id']}/collection", json={"ownership": "wishlist", "wishlist_priority": 1, "wishlist_notes": "want"})
    w = admin.get("/api/wishlist").json()
    assert [x["set_number"] for x in w] == ["2", "1"]
    assert [x["set_number"] for x in admin.get("/api/wishlist", params={"priority": 4}).json()] == ["1"]
    r = admin.post(f"/api/sets/{a['id']}/move-to-owned")
    assert r.json()["ownership"] == "owned" and r.json()["purchase_price"] == 20
    assert [x["set_number"] for x in admin.get("/api/wishlist").json()] == ["2"]


def test_build_status_independent_of_ownership(admin):
    s = create_set(admin)
    r = admin.put(f"/api/sets/{s['id']}/build", json={"status": "incomplete", "missing_pieces": "2x 3001 red", "notes": "n"})
    assert r.json()["status"] == "incomplete" and r.json()["missing_pieces"] == "2x 3001 red"
    assert admin.get(f"/api/sets/{s['id']}").json()["ownership"] == "not_owned"
    for st in ("partial", "disassembled", "building", "completed", "not_started"):
        assert admin.put(f"/api/sets/{s['id']}/build", json={"status": st}).json()["status"] == st
    admin.put(f"/api/sets/{s['id']}/build", json={"status": "completed"})
    assert [x["set_number"] for x in admin.get("/api/builds", params={"status": "completed"}).json()] == ["40468"]
    assert admin.get("/api/builds", params={"status": "building"}).json() == []
    assert admin.put(f"/api/sets/{s['id']}/build", json={"status": "flying"}).status_code == 422


def test_build_sessions(admin):
    s = create_set(admin)
    sess = admin.post(f"/api/sets/{s['id']}/sessions").json()
    assert sess["state"] == "running"
    assert admin.get(f"/api/sets/{s['id']}").json()["build_status"] == "building"
    assert admin.post(f"/api/sets/{s['id']}/sessions").status_code == 409
    assert admin.post(f"/api/sessions/{sess['id']}/pause").json()["state"] == "paused"
    assert admin.post(f"/api/sessions/{sess['id']}/pause").status_code == 409
    assert admin.post(f"/api/sessions/{sess['id']}/resume").json()["state"] == "running"
    fin = admin.post(f"/api/sessions/{sess['id']}/finish").json()
    assert fin["state"] == "finished" and fin["duration_seconds"] >= 0
    assert admin.patch(f"/api/sessions/{sess['id']}", json={"notes": "Bag 1 done"}).json()["notes"] == "Bag 1 done"
    lst = admin.get(f"/api/sets/{s['id']}/sessions").json()
    assert lst["count"] == 1 and lst["active"] is None
    create_user(admin, "bob")
    with as_user(admin, "bob") as bob:
        assert bob.post(f"/api/sessions/{sess['id']}/resume").status_code == 404
        assert bob.get(f"/api/sets/{s['id']}/sessions").json()["count"] == 0


def test_continue_building_and_dashboard(admin):
    s = create_set(admin)
    m1 = upload_pdf(admin, s["id"], make_pdf(4, "1"), name="Booklet 1").json()
    m2 = upload_pdf(admin, s["id"], make_pdf(4, "2"), name="Booklet 2").json()
    admin.put(f"/api/sets/{s['id']}/build", json={"status": "building"})
    admin.put(f"/api/manuals/{m1['id']}/progress", json={"page": 4})
    admin.put(f"/api/manuals/{m2['id']}/progress", json={"page": 3})
    cont = admin.get("/api/continue").json()
    assert cont[0]["manual_id"] == m2["id"] and cont[0]["page"] == 3
    admin.put(f"/api/sets/{s['id']}/collection", json={"ownership": "owned", "quantity": 2})
    admin.post(f"/api/sets/{s['id']}/viewed")
    d = admin.get("/api/dashboard").json()
    st = d["stats"]
    assert st["total_sets"] == 1 and st["total_manuals"] == 2 and st["owned_sets"] == 1
    assert st["owned_pieces"] == 248 and st["active_builds"] == 1 and st["completed_builds"] == 0
    assert d["recently_viewed"][0]["set_number"] == "40468"
    assert d["recently_added"][0]["set_number"] == "40468"
    assert d["continue_building"][0]["page"] == 3
    # completed sets drop out of continue building
    admin.put(f"/api/sets/{s['id']}/build", json={"status": "completed"})
    assert admin.get("/api/continue").json() == []


def test_recently_viewed_private(admin):
    s = create_set(admin)
    admin.post(f"/api/sets/{s['id']}/viewed")
    create_user(admin, "bob")
    with as_user(admin, "bob") as bob:
        assert bob.get("/api/recent").json() == []
    assert len(admin.get("/api/recent").json()) == 1
    admin.delete("/api/recent")
    assert admin.get("/api/recent").json() == []
