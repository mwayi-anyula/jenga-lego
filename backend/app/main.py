"""Jenga Lego FastAPI application."""
from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import func, select, text

from . import __version__
from .config import get_settings
from .db import get_engine, session_factory
from .logging_setup import setup_logging
from .migrations import run_migrations
from .models import User
from .providers import lego  # noqa: F401  (registers the LEGO provider)
from .security import hash_password
from .services.backups import scheduler
from .services.importer import worker

log = logging.getLogger("jenga")

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def bootstrap_admin() -> None:
    s = get_settings()
    if not (s.initial_admin_username and s.initial_admin_password):
        return
    with session_factory()() as db:
        if (db.scalar(select(func.count(User.id))) or 0) == 0:
            db.add(User(username=s.initial_admin_username, display_name=s.initial_admin_username,
                        password_hash=hash_password(s.initial_admin_password), role="admin",
                        can_import=True, can_upload=True, can_edit_catalog=True))
            db.commit()
            log.info("initial admin created from environment", extra={"user": s.initial_admin_username})


def startup(start_background: bool = True) -> None:
    setup_logging()
    get_settings().ensure_dirs()
    run_migrations()
    get_engine()
    bootstrap_admin()
    if start_background:
        worker.start()
        scheduler.start()
    log.info("Jenga Lego started", extra={"version": __version__, "data_dir": str(get_settings().data_dir)})


@asynccontextmanager
async def lifespan(app: FastAPI):
    startup(start_background=app.state.start_background)
    yield
    worker.stop()
    scheduler.stop()


def create_app(start_background: bool = True) -> FastAPI:
    app = FastAPI(title="Jenga Lego", version=__version__, lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    app.state.start_background = start_background

    @app.middleware("http")
    async def security_middleware(request: Request, call_next):
        # CSRF defence: state-changing API calls must carry a custom header, which browsers
        # never add to cross-site form posts. Combined with SameSite=Lax cookies.
        if request.url.path.startswith("/api/") and request.method not in SAFE_METHODS:
            if request.headers.get("x-requested-with") != "jenga":
                return JSONResponse({"detail": "csrf_header_missing"}, status_code=403)
        start = time.perf_counter()
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        if request.url.path.startswith("/api/") and response.status_code >= 500:
            log.error("request failed", extra={"path": request.url.path, "method": request.method, "status": response.status_code})
        elif request.url.path.startswith("/api/") and request.method not in SAFE_METHODS:
            log.info("request", extra={"path": request.url.path, "method": request.method, "status": response.status_code,
                                       "ms": round((time.perf_counter() - start) * 1000, 1)})
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            {"detail": {"code": "validation_error", "errors": [
                {"loc": list(e.get("loc", [])), "msg": e.get("msg", ""), "type": e.get("type", "")} for e in exc.errors()]}},
            status_code=422)

    @app.get("/api/health", tags=["health"])
    def health():
        s = get_settings()
        db_ok = True
        try:
            with get_engine().connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:  # noqa: BLE001
            db_ok = False
        writable = all(_writable(d) for d in (s.database_dir, s.manuals_dir, s.images_dir, s.backups_dir))
        status = "ok" if db_ok and writable else "degraded"
        return JSONResponse({"status": status, "version": __version__, "database": db_ok, "storage_writable": writable},
                            status_code=200 if status == "ok" else 503)

    from .api import auth, backups, discover, manuals, personal, sets, users

    for r in (auth.router, auth.avatars, users.router, sets.router, manuals.router, personal.router, discover.router, backups.router):
        app.include_router(r)

    static_dir = get_settings().static_dir
    if static_dir and Path(static_dir).is_dir():
        root = Path(static_dir).resolve()
        index = root / "index.html"

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa(full_path: str):
            if full_path.startswith("api/"):
                return JSONResponse({"detail": "Not Found"}, status_code=404)
            candidate = (root / full_path).resolve()
            if full_path and root in candidate.parents and candidate.is_file():
                cache = "public, max-age=31536000, immutable" if full_path.startswith("assets/") else "no-cache"
                return FileResponse(candidate, headers={"Cache-Control": cache})
            return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app


def _writable(d: Path) -> bool:
    try:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / ".probe"
        probe.write_text("ok")
        probe.unlink()
        return True
    except OSError:
        return False


app = create_app()
