from __future__ import annotations

import io
import os
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path

import pytest

_DATA = Path(tempfile.mkdtemp(prefix="jenga-test-"))
os.environ["JENGA_DATA_DIR"] = str(_DATA)
os.environ["JENGA_PROVIDER_MIN_INTERVAL_SECONDS"] = "0"
os.environ["JENGA_LOG_LEVEL"] = "WARNING"

from fastapi.testclient import TestClient  # noqa: E402
from pypdf import PdfWriter  # noqa: E402

from app.api.auth import limiter  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import dispose_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.importer import worker  # noqa: E402

HEADERS = {"X-Requested-With": "jenga"}
PASSWORD = "correct-horse-battery"


def make_pdf(pages: int = 2, marker: str = "") -> bytes:
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=200 + len(marker), height=300)
    w.add_metadata({"/Title": marker or "test"})
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


@pytest.fixture()
def app():
    dispose_engine()
    if _DATA.exists():
        shutil.rmtree(_DATA)
    _DATA.mkdir(parents=True)
    get_settings.cache_clear()
    limiter.clear()
    application = create_app(start_background=False)
    with TestClient(application, headers=HEADERS) as client:
        worker.start()
        yield client
        worker.wait_idle(10)
        worker.stop()
    dispose_engine()


@pytest.fixture()
def client(app):
    return app


@contextmanager
def as_user(client: TestClient, username: str, password: str = PASSWORD):
    old = dict(client.cookies)
    client.cookies.clear()
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    try:
        yield client
    finally:
        client.cookies.clear()
        for k, v in old.items():
            client.cookies.set(k, v)


@pytest.fixture()
def admin(client):
    r = client.post("/api/auth/setup", json={"username": "admin", "password": PASSWORD, "display_name": "Admin"})
    assert r.status_code == 201, r.text
    return client


def create_user(client, username, role="standard", **extra):
    r = client.post("/api/users", json={"username": username, "password": PASSWORD, "role": role, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def create_set(client, number="40468", name="Yellow Taxi", **extra):
    payload = {"set_number": number, "name": name, "theme": "Other", "year": 2021, "pieces": 124, "age_label": "7+", "age_min": 7, **extra}
    r = client.post("/api/sets", json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def upload_pdf(client, set_id, data=None, name="Booklet", **form):
    data = data if data is not None else make_pdf()
    return client.post(
        "/api/manuals/upload",
        data={"set_id": str(set_id), "name": name, **form},
        files={"file": ("manual.pdf", data, "application/pdf")},
    )
