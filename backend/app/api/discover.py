"""Discover sets on official LEGO sources and import selected booklets."""
from __future__ import annotations

import logging
import re
import threading
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user, require_permission
from ..models import ImportItem, ImportJob, LegoSet, Manual, ProviderCache, User, utcnow
from ..providers import base as providers
from ..providers.base import ProviderError, SetInfo
from ..providers.lego import normalize_set_number
from ..schemas import BulkImportIn, ImportIn
from ..services.provider_cache import cache_get, cache_put, set_key
from ..services.catalog import queue_items, upsert_set
from ..services.importer import worker

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/discover", tags=["discover"])

URL_NUMBER_RE = re.compile(r"building-instructions/(\d{3,7})")


def _provider(name: str):
    try:
        return providers.get_provider(name)
    except KeyError as exc:
        raise HTTPException(400, "unknown_provider") from exc


_cache_get = cache_get
_cache_put = cache_put


def _annotate(db: Session, info: dict) -> dict:
    """Mark which booklets and which set are already in the local library."""
    local = db.scalar(select(LegoSet).where(LegoSet.set_number == info["set_number"]))
    info["local_set_id"] = local.id if local else None
    urls = [b["url"] for b in info.get("booklets", [])]
    have = set()
    if urls:
        have = {u for (u,) in db.execute(select(Manual.source_url).where(Manual.source_url.in_(urls))).all()}
    for b in info.get("booklets", []):
        b["in_library"] = b["url"] in have
    return info


@router.get("/providers")
def list_providers(user: User = Depends(get_current_user)):
    return [{"name": p.name, "label": p.label} for p in providers.providers()]


@router.get("/search")
async def search(
    q: str = Query(..., min_length=1, max_length=200),
    locale: str = "en-us",
    provider: str = "lego",
    refresh: bool = False,
    user: User = Depends(require_permission("import")),
    db: Session = Depends(get_db),
):
    p = _provider(provider)
    query = q.strip()
    m = URL_NUMBER_RE.search(query)
    if m:
        query = m.group(1)
    key = f"{p.name}:search:{locale}:{query.lower()}"
    cached = None if refresh else _cache_get(db, key)
    if cached is not None:
        results = cached["results"]
    else:
        try:
            infos: list[SetInfo] = await run_in_threadpool(p.search, query, locale)
        except ProviderError as exc:
            raise HTTPException(502, {"code": "provider_error", "detail": str(exc)}) from exc
        results = [i.to_dict() for i in infos]
        _cache_put(db, key, {"results": results})
        for i in infos:
            if i.details_loaded:
                _cache_put(db, f"{p.name}:set:{locale}:{i.set_number}", i.to_dict())
    return {"results": [_annotate(db, dict(r, booklets=[dict(b) for b in r.get("booklets", [])])) for r in results], "provider": p.name}


@router.get("/sets/{set_number}")
async def set_details(
    set_number: str,
    locale: str = "en-us",
    provider: str = "lego",
    refresh: bool = False,
    user: User = Depends(require_permission("import")),
    db: Session = Depends(get_db),
):
    p = _provider(provider)
    num = normalize_set_number(set_number)
    if not num:
        raise HTTPException(400, "invalid_set_number")
    key = f"{p.name}:set:{locale}:{num}"
    cached = None if refresh else _cache_get(db, key)
    if cached is None:
        try:
            info = await run_in_threadpool(p.get_set, num, locale)
        except ProviderError as exc:
            raise HTTPException(502, {"code": "provider_error", "detail": str(exc)}) from exc
        if info is None:
            raise HTTPException(404, "not_found_at_provider")
        cached = info.to_dict()
        _cache_put(db, key, cached)
    return _annotate(db, dict(cached, booklets=[dict(b) for b in cached.get("booklets", [])]))


@router.post("/import", status_code=201)
def create_import(body: ImportIn, user: User = Depends(require_permission("import")), db: Session = Depends(get_db)):
    p = _provider(body.provider)
    num = normalize_set_number(body.set_number)
    if not num:
        raise HTTPException(400, "invalid_set_number")
    if not body.booklets and not body.metadata:
        raise HTTPException(400, "nothing_selected")
    for b in body.booklets:
        if not p.is_allowed_download(b.url):
            raise HTTPException(400, {"code": "url_not_allowed", "detail": b.url})

    cached = _cache_get(db, f"{p.name}:set:{body.locale}:{num}") or {}
    meta = body.metadata.model_dump() if body.metadata else {}
    lego_set = upsert_set(db, num, p.name, body.locale, cached, meta)
    # Note: importing never changes anyone's ownership.
    job = ImportJob(user_id=user.id, set_id=lego_set.id, set_number=num, provider=p.name, status="queued", locale=body.locale)
    db.add(job)
    db.flush()
    queue_items(db, job, lego_set, [b.model_dump() for b in body.booklets], body.include_image, p.is_allowed_download)
    db.flush()
    db.commit()
    worker.enqueue(job.id)
    log.info("import queued", extra={"job_id": job.id, "set": num, "booklets": len(body.booklets), "by": user.username})
    return job_dict(job)


@router.post("/bulk-import", status_code=201)
def bulk_import(body: BulkImportIn, user: User = Depends(require_permission("import")), db: Session = Depends(get_db)):
    """Import several explicitly chosen sets. Each set becomes its own job: the worker looks it up
    on LEGO.com, adds it to the catalog and downloads its booklets (never marks anything owned)."""
    p = _provider(body.provider)
    numbers: list[str] = []
    invalid: list[str] = []
    for raw in body.set_numbers:
        num = normalize_set_number(raw)
        if not num:
            invalid.append(raw)
        elif num not in numbers:
            numbers.append(num)
    if not numbers:
        raise HTTPException(400, {"code": "nothing_selected", "detail": ", ".join(invalid)})
    jobs = []
    for num in numbers:
        job = ImportJob(user_id=user.id, set_number=num, provider=p.name, status="queued", resolve=True, locale=body.locale,
                        options={"include_image": body.include_image, "include_additional": body.include_additional})
        db.add(job)
        jobs.append(job)
    db.flush()
    db.commit()
    for job in jobs:
        worker.enqueue(job.id)
    log.info("bulk import queued", extra={"sets": numbers, "by": user.username})
    return {"jobs": [job_dict(j) for j in jobs], "invalid": invalid}


def job_dict(job: ImportJob) -> dict:
    return {
        "resolve": job.resolve,
        "id": job.id,
        "set_id": job.set_id,
        "set_number": job.set_number,
        "provider": job.provider,
        "status": job.status,
        "created_at": job.created_at.isoformat() + "Z",
        "finished_at": job.finished_at.isoformat() + "Z" if job.finished_at else None,
        "error": job.error,
        "items": [
            {
                "id": i.id, "kind": i.kind, "url": i.url, "name": i.name, "booklet_number": i.booklet_number,
                "status": i.status, "bytes_done": i.bytes_done, "bytes_total": i.bytes_total,
                "attempts": i.attempts, "error": i.error, "manual_id": i.manual_id,
            }
            for i in job.items
        ],
    }


@router.get("/imports")
def list_imports(limit: int = Query(30, ge=1, le=200), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = select(ImportJob).order_by(ImportJob.created_at.desc()).limit(limit)
    if user.role != "admin":
        q = q.where(ImportJob.user_id == user.id)
    return [job_dict(j) for j in db.scalars(q).all()]


def _job(db: Session, user: User, job_id: int) -> ImportJob:
    job = db.get(ImportJob, job_id)
    if job is None or (user.role != "admin" and job.user_id != user.id):
        raise HTTPException(404, "job_not_found")
    return job


@router.get("/imports/{job_id}")
def get_import(job_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return job_dict(_job(db, user, job_id))


@router.post("/imports/{job_id}/cancel")
def cancel_import(job_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = _job(db, user, job_id)
    if job.status in ("queued", "running"):
        job.status = "cancelled"
        job.finished_at = utcnow()
        for i in job.items:
            if i.status in ("queued", "downloading"):
                i.status = "cancelled"
    db.flush()
    return job_dict(job)


@router.post("/imports/{job_id}/retry")
def retry_import(job_id: int, user: User = Depends(require_permission("import")), db: Session = Depends(get_db)):
    job = _job(db, user, job_id)
    if job.status in ("queued", "running"):
        raise HTTPException(409, "job_active")
    retried = 0
    if job.resolve:  # the set lookup itself failed: try again from the start
        retried = 1
    for i in job.items:
        if i.status in ("failed", "cancelled"):
            i.status, i.error, i.attempts, i.bytes_done = "queued", "", 0, 0
            retried += 1
    if not retried:
        raise HTTPException(409, "nothing_to_retry")
    job.status, job.finished_at, job.error = "queued", None, ""
    db.flush()
    db.commit()
    worker.enqueue(job.id)
    return job_dict(job)


# ---- LEGO shop categories for sets already in the library ------------------------------
def _lookup_categories(provider, lego_set_number: str, locale: str) -> SetInfo | None:
    return provider.get_set(lego_set_number, locale)


@router.post("/sets/{set_id}/categories")
async def refresh_set_categories(set_id: int, locale: str = "en-us", user: User = Depends(require_permission("import")), db: Session = Depends(get_db)):
    """Read the set's categories from its LEGO.com shop page and add them."""
    from ..models import LegoSet
    from ..services.catalog import apply_categories

    s = db.get(LegoSet, set_id)
    if s is None:
        raise HTTPException(404, "set_not_found")
    num = normalize_set_number(s.set_number)
    if not num:
        raise HTTPException(400, "invalid_set_number")
    p = _provider("lego")
    try:
        info = await run_in_threadpool(_lookup_categories, p, num, locale)
    except ProviderError as exc:
        raise HTTPException(502, {"code": "provider_error", "detail": str(exc)}) from exc
    if info is None:
        raise HTTPException(404, "not_found_at_provider")
    _cache_put(db, set_key(p.name, locale, num), info.to_dict())
    apply_categories(db, s, info.categories)
    if info.product_url:
        s.extra = {**(s.extra or {}), "product_url": info.product_url}
    return {"categories": [{"name": c.name, "slug": c.slug} for c in s.categories], "found": len(info.categories)}


_cat_state = {"running": False, "done": 0, "total": 0, "updated": 0, "errors": 0, "last_error": ""}
_cat_lock = threading.Lock()


def _refresh_all_categories(locale: str, only_missing: bool) -> None:
    from ..db import session_factory
    from ..models import LegoSet, SetCategory
    from ..services.catalog import apply_categories

    p = providers.get_provider("lego")
    try:
        with session_factory()() as db:
            q = select(LegoSet.id, LegoSet.set_number)
            if only_missing:
                q = q.where(~LegoSet.id.in_(select(SetCategory.set_id)))
            todo = [(i, n) for i, n in db.execute(q).all() if normalize_set_number(n)]
        _cat_state["total"] = len(todo)
        for set_id, number in todo:
            try:
                info = p.get_set(normalize_set_number(number), locale)
                if info and info.categories:
                    with session_factory()() as db:
                        s = db.get(LegoSet, set_id)
                        if s is not None:
                            apply_categories(db, s, info.categories)
                            if info.product_url:
                                s.extra = {**(s.extra or {}), "product_url": info.product_url}
                            db.commit()
                            _cat_state["updated"] += 1
            except ProviderError as exc:
                _cat_state["errors"] += 1
                _cat_state["last_error"] = str(exc)
            _cat_state["done"] += 1
    finally:
        _cat_state["running"] = False


@router.get("/categories-refresh")
def categories_refresh_state(user: User = Depends(require_permission("import"))):
    return dict(_cat_state)


@router.post("/categories-refresh", status_code=202)
def categories_refresh(locale: str = "en-us", only_missing: bool = True, user: User = Depends(require_permission("import"))):
    """Fetch LEGO shop categories for every set in the library (background, rate limited)."""
    with _cat_lock:
        if _cat_state["running"]:
            raise HTTPException(409, "already_running")
        _cat_state.update(running=True, done=0, total=0, updated=0, errors=0, last_error="")
    threading.Thread(target=_refresh_all_categories, args=(locale, only_missing), daemon=True, name="categories-refresh").start()
    return dict(_cat_state)
