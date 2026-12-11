from contextlib import contextmanager
from pathlib import Path

import pytest
from sqlalchemy import select

from app.providers.lego import LegoProvider, find_product_url, normalize_set_number, parse_product_categories, parse_age, parse_instructions_page, parse_search_page
from app.services import importer

from .conftest import as_user, create_user, make_pdf

FIX = Path(__file__).parent / "fixtures"
BI_HTML = (FIX / "bi_40468.html").read_text()
SEARCH_HTML = (FIX / "search_taxi.html").read_text()
PRODUCT_HTML = (FIX / "product_40468.html").read_text()
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100


def test_parse_instruction_page():
    info = parse_instructions_page(BI_HTML, "40468", "https://www.lego.com/en-us/service/building-instructions/40468")
    assert info.name == "Yellow Taxi"
    assert info.theme == "LEGO® Other" and info.year == 2021 and info.pieces == 124
    assert info.age_label == "7+" and info.age_min == 7
    urls = [b.url for b in info.booklets]
    assert urls[0].endswith("6607918.pdf") and urls[1].endswith("6607919.pdf") and urls[2].endswith("6607920.pdf")
    assert info.booklets[0].name == "Booklet 1 / 2" and info.booklets[2].additional
    assert info.booklets[0].cover_url.endswith("6607918.png")


def test_parse_page_regex_fallback():
    html = '<title>40650 Klassischer Land Rover Defender | LEGO.com</title> <a href="https://www.lego.com/cdn/product-assets/product.bi.core.pdf/6505929.pdf">x</a>'
    info = parse_instructions_page(html, "40650", "u")
    assert [b.url for b in info.booklets] == ["https://www.lego.com/cdn/product-assets/product.bi.core.pdf/6505929.pdf"]
    assert info.name == "Klassischer Land Rover Defender"


def test_parse_search_and_helpers():
    res = parse_search_page(SEARCH_HTML, "en-us")
    assert [(r.set_number, r.name) for r in res] == [("40468", "Yellow Taxi"), ("10312", "Jazz Club")]
    assert normalize_set_number("#40468") == "40468" and normalize_set_number("40468-1") == "40468"
    assert normalize_set_number("taxi") is None
    assert parse_age("1½+") == ("1½+", 1.5) and parse_age("18+") == ("18+", 18.0)


def test_host_allowlist():
    p = LegoProvider()
    assert p.is_allowed_download("https://www.lego.com/cdn/product-assets/product.bi.core.pdf/1.pdf")
    assert not p.is_allowed_download("http://www.lego.com/x.pdf")
    assert not p.is_allowed_download("https://evil.com/lego.com.pdf")
    assert not p.is_allowed_download("https://lego.com.evil.com/x.pdf")
    assert not p.is_allowed_download("https://127.0.0.1/x.pdf")


class FakeResp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body
        self.headers = {"content-length": str(len(body))}

    def iter_bytes(self, n):
        for i in range(0, len(self._body), n):
            yield self._body[i:i + n]


@pytest.fixture()
def fake_lego(monkeypatch):
    pdfs = {
        "6607918.pdf": make_pdf(3, "b1"),
        "6607919.pdf": make_pdf(2, "b2"),
        "6607920.pdf": make_pdf(1, "b3"),
    }
    calls = {"count": 0, "fail_first": set()}

    def fetch(self, url):
        calls.setdefault("fetched", []).append(url)
        if "/product/" in url:
            return PRODUCT_HTML
        if "/search" in url:
            return SEARCH_HTML
        if url.endswith("/40468"):
            return BI_HTML
        return ""

    @contextmanager
    def open_stream(url, allowed, accept="*/*"):
        assert allowed(url)
        calls["count"] += 1
        name = url.rsplit("/", 1)[-1]
        if name in calls["fail_first"]:
            calls["fail_first"].discard(name)
            raise importer.RetryableError("simulated network error")
        if name.endswith(".png"):
            yield FakeResp(200, PNG)
        elif name in pdfs:
            yield FakeResp(200, pdfs[name])
        else:
            yield FakeResp(404, b"")

    monkeypatch.setattr(LegoProvider, "_fetch", fetch)
    monkeypatch.setattr(importer, "open_stream", open_stream)
    monkeypatch.setattr(importer.time, "sleep", lambda s: None)
    return calls


def wait_job(client, job_id):
    importer.worker.wait_idle(20)
    return client.get(f"/api/discover/imports/{job_id}").json()


def test_discover_and_selective_import(admin, fake_lego):
    r = admin.get("/api/discover/search", params={"q": "taxi"})
    assert r.status_code == 200 and r.json()["results"][0]["set_number"] == "40468"
    d = admin.get("/api/discover/sets/40468").json()
    assert len(d["booklets"]) == 3 and d["local_set_id"] is None
    # Choose only booklet 2.
    b2 = d["booklets"][1]
    job = admin.post("/api/discover/import", json={"set_number": "40468", "booklets": [b2]}).json()
    job = wait_job(admin, job["id"])
    assert job["status"] == "completed", job
    s = admin.get(f"/api/sets/{job['set_id']}").json()
    assert [m["source_url"] for m in s["manuals"]] == [b2["url"]]
    assert s["name"] == "Yellow Taxi" and s["pieces"] == 124 and s["instructions_url"].endswith("/40468")
    assert s["image"] is not None  # artwork stored locally
    assert s["ownership"] == "not_owned"  # never auto-owned
    # Now add booklet 1 to the existing set - no duplicate set record; re-importing b2 is a duplicate.
    job2 = admin.post("/api/discover/import", json={"set_number": "40468", "booklets": [d["booklets"][0], b2], "mark_owned": True}).json()
    job2 = wait_job(admin, job2["id"])
    assert job2["status"] == "completed"
    assert [i["status"] for i in job2["items"]] == ["done", "duplicate"]
    assert admin.get("/api/sets", params={"q": "40468"}).json()["total"] == 1
    assert len(admin.get(f"/api/sets/{job['set_id']}").json()["manuals"]) == 2
    assert admin.get(f"/api/sets/{job['set_id']}").json()["ownership"] == "owned"
    d2 = admin.get("/api/discover/sets/40468").json()
    assert [b["in_library"] for b in d2["booklets"]] == [True, True, False] and d2["local_set_id"] == job["set_id"]


def test_import_retries_and_errors(admin, fake_lego):
    d = admin.get("/api/discover/sets/40468").json()
    fake_lego["fail_first"].add("6607918.pdf")
    bad = {"url": "https://www.lego.com/cdn/product-assets/product.bi.core.pdf/missing.pdf", "name": "Missing"}
    job = admin.post("/api/discover/import", json={"set_number": "40468", "booklets": [d["booklets"][0], bad], "include_image": False}).json()
    job = wait_job(admin, job["id"])
    assert job["status"] == "partial"
    first, missing = job["items"]
    assert first["status"] == "done" and first["attempts"] == 2
    assert missing["status"] == "failed" and "404" in missing["error"]
    r = admin.post(f"/api/discover/imports/{job['id']}/retry")
    assert r.status_code == 200
    job = wait_job(admin, job["id"])
    assert job["items"][1]["status"] == "failed"


def test_import_rejects_non_lego_urls_and_requires_permission(admin, fake_lego):
    r = admin.post("/api/discover/import", json={"set_number": "40468", "booklets": [{"url": "https://evil.example/x.pdf"}]})
    assert r.status_code == 400
    assert admin.post("/api/discover/import", json={"set_number": "40468", "booklets": []}).status_code == 400
    create_user(admin, "kid", role="child")
    with as_user(admin, "kid") as kid:
        assert kid.get("/api/discover/search", params={"q": "taxi"}).status_code == 403


def test_search_results_are_cached(admin, fake_lego, monkeypatch):
    admin.get("/api/discover/search", params={"q": "taxi"})
    monkeypatch.setattr(LegoProvider, "_fetch", lambda self, url: (_ for _ in ()).throw(AssertionError("should be cached")))
    assert admin.get("/api/discover/search", params={"q": "taxi"}).status_code == 200


def test_provider_error_is_reported(admin, monkeypatch):
    from app.providers.base import ProviderError

    def boom(self, url):
        raise ProviderError("lego.com is rate limiting requests (HTTP 429).")

    monkeypatch.setattr(LegoProvider, "_fetch", boom)
    r = admin.get("/api/discover/sets/99999")
    assert r.status_code == 502 and "429" in r.json()["detail"]["detail"]


CATS = [
    {"name": "Sonstiges", "slug": "other"},
    {"name": "Autos", "slug": "categories/cars/car-toys"},
    {"name": "Kleine Sets", "slug": "categories/small-sets"},
    {"name": "Fahrzeuge", "slug": "categories/vehicles"},
]


def test_parse_product_categories():
    assert parse_product_categories(PRODUCT_HTML) == CATS
    assert find_product_url(BI_HTML, "40468") == "https://www.lego.com/en-us/product/yellow-taxi-40468"
    assert find_product_url("<a href='/x'>", "40468") is None


def test_import_adds_lego_categories_and_filters(admin, fake_lego):
    d = admin.get("/api/discover/sets/40468").json()
    assert d["product_url"].endswith("yellow-taxi-40468")
    job = admin.post("/api/discover/import", json={"set_number": "40468", "booklets": [d["booklets"][0]], "include_image": False}).json()
    job = wait_job(admin, job["id"])
    s = admin.get(f"/api/sets/{job['set_id']}").json()
    assert {c["slug"] for c in s["categories"]} == {c["slug"] for c in CATS}
    assert s["product_url"].endswith("yellow-taxi-40468")
    admin.post("/api/sets", json={"set_number": "10497", "name": "Galaxy Explorer"})
    r = admin.get("/api/sets", params={"category": "categories/vehicles"}).json()
    assert [x["set_number"] for x in r["items"]] == ["40468"]
    assert admin.get("/api/sets", params={"q": "Fahrzeuge"}).json()["total"] == 1
    facets = admin.get("/api/facets").json()["categories"]
    assert {"slug": "categories/vehicles", "name": "Fahrzeuge", "count": 1} in facets
    assert len(admin.get("/api/lego-categories").json()) == 4
    # Editing replaces the list; hand-made categories get a custom slug.
    r = admin.patch(f"/api/sets/{job['set_id']}", json={"categories": [{"name": "Autos", "slug": "categories/cars/car-toys"}, {"name": "Geschenke"}]})
    assert {c["slug"] for c in r.json()["categories"]} == {"categories/cars/car-toys", "custom/geschenke"}


def test_bulk_import_only_chosen_sets(admin, fake_lego):
    r = admin.post("/api/discover/bulk-import", json={"set_numbers": ["40468", "99999", "taxi", "40468"], "include_image": False, "include_additional": False})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["invalid"] == ["taxi"] and [j["set_number"] for j in body["jobs"]] == ["40468", "99999"]
    importer.worker.wait_idle(20)
    jobs = {j["set_number"]: j for j in admin.get("/api/discover/imports").json()}
    ok, missing = jobs["40468"], jobs["99999"]
    assert ok["status"] == "completed", ok
    assert [i["status"] for i in ok["items"]] == ["done", "done"]  # additional-info booklet skipped
    assert missing["status"] == "failed" and "not found" in missing["error"]
    s = admin.get(f"/api/sets/{ok['set_id']}").json()
    assert s["name"] == "Yellow Taxi" and len(s["manuals"]) == 2 and s["ownership"] == "not_owned"
    assert len(s["categories"]) == 4
    assert admin.get("/api/sets").json()["total"] == 1  # nothing else imported
    # Bulk again: the set is reused and booklets are recognised as duplicates.
    r = admin.post("/api/discover/bulk-import", json={"set_numbers": ["40468"], "include_image": False, "mark_owned": True})
    importer.worker.wait_idle(20)
    j = admin.get(f"/api/discover/imports/{r.json()['jobs'][0]['id']}").json()
    assert [i["status"] for i in j["items"]] == ["duplicate", "duplicate", "done"]
    assert admin.get(f"/api/sets/{ok['set_id']}").json()["ownership"] == "owned"  # "I own this" ticked
    assert admin.get("/api/sets").json()["total"] == 1
    assert admin.post("/api/discover/bulk-import", json={"set_numbers": ["taxi"]}).status_code == 400


def test_category_problems_never_break_discover_or_import(admin, fake_lego, monkeypatch):
    real_fetch = LegoProvider._fetch

    def flaky(self, url):
        if "/product/" in url or "/search" in url:
            from app.providers.base import ProviderError
            raise ProviderError("timed out")
        return real_fetch(self, url)

    monkeypatch.setattr(LegoProvider, "_fetch", flaky)
    d = admin.get("/api/discover/sets/40468")
    assert d.status_code == 200 and len(d.json()["booklets"]) == 3
    job = admin.post("/api/discover/import", json={"set_number": "40468", "booklets": [d.json()["booklets"][0]], "include_image": False}).json()
    job = wait_job(admin, job["id"])
    assert job["status"] == "completed"
    assert admin.get(f"/api/sets/{job['set_id']}").json()["categories"] == []


def test_discover_details_do_not_fetch_shop_pages(admin, fake_lego):
    admin.get("/api/discover/sets/40468")
    assert not any("/product/" in u or "/search" in u for u in fake_lego["fetched"])


def test_refresh_categories_for_existing_set(admin, fake_lego):
    s = admin.post("/api/sets", json={"set_number": "40468", "name": "My taxi"}).json()
    r = admin.post(f"/api/discover/sets/{s['id']}/categories")
    assert r.status_code == 200 and r.json()["found"] == 4
    assert admin.get(f"/api/sets/{s['id']}").json()["name"] == "My taxi"  # metadata untouched
    r = admin.post("/api/discover/categories-refresh", params={"only_missing": False})
    assert r.status_code == 202
    import time
    for _ in range(100):
        st = admin.get("/api/discover/categories-refresh").json()
        if not st["running"]:
            break
        time.sleep(0.05)
    assert st["done"] == 1 and st["updated"] == 1
