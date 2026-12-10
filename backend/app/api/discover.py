"""Discover sets on official LEGO sources and import selected booklets."""
from __future__ import annotations

import logging
import re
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
from ..schemas import ImportIn
from ..services.importer import worker

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/discover", tags=["discover"])

URL_NUMBER_RE = re.compile(r"building-instructions/(\d{3,7})")


def _provider(name: str):
    try:
        return providers.get_provider(name)
    except KeyError as exc:
        raise HTTPException(400, "unknown_provider") from exc


def _cache_get(db: Session, key: str) -> dict | None:
    row = db.get(ProviderCache, key)
    if row and utcnow() - row.fetched_at < timedelta(hours=get_settings().provider_cache_hours):
        return row.payload
    return None


def _cache_put(db: Session, key: str, payload: dict) -> None:
    row = db.get(ProviderCache, key)
    if row is None:
        db.add(ProviderCache(key=key, payload=payload, fetched_at=utcnow()))
    else:
        row.payload, row.fetched_at = payload, utcnow()
    db.flush()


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
    lego_set = db.scalar(select(LegoSet).where(LegoSet.set_number == num))
    if lego_set is None:
        fields = {k: meta.get(k) or cached.get(k) for k in (
            "name", "theme", "subtheme", "year", "pieces", "age_label", "age_min", "description", "image_url", "instructions_url")}
        fields["name"] = fields["name"] or f"LEGO {num}"
        for k in ("theme", "subtheme", "age_label", "description"):
            fields[k] = fields[k] or ""
        lego_set = LegoSet(set_number=num, source=p.name, extra={"provider": p.name, "locale": body.locale}, **fields)
        db.add(lego_set)
        db.flush()
    else:
        # Fill gaps only; never overwrite metadata someone already edited.
        for k in ("name", "theme", "subtheme", "year", "pieces", "age_label", "age_min", "description", "image_url", "instructions_url"):
            v = meta.get(k) or cached.get(k)
            if v and not getattr(lego_set, k):
                setattr(lego_set, k, v)
    # Note: importing never changes anyone's ownership.

    job = ImportJob(user_id=user.id, set_id=lego_set.id, set_number=num, provider=p.name, status="queued")
    db.add(job)
    db.flush()
    existing_urls = {u for (u,) in db.execute(select(Manual.source_url).where(Manual.set_id == lego_set.id)).all()}
    seen = set()
    for idx, b in enumerate(body.booklets, start=1):
        if b.url in seen:
            continue
        seen.add(b.url)
        item = ImportItem(job_id=job.id, kind="manual", url=b.url, name=b.name or f"Booklet {b.booklet_number or idx}",
                          booklet_number=b.booklet_number or idx, language=b.language)
        if b.url in existing_urls:
            item.status, item.error = "duplicate", "Already in library"
        db.add(item)
    image_url = lego_set.image_url
    if body.include_image and image_url and not lego_set.image_path and p.is_allowed_download(image_url):
        db.add(ImportItem(job_id=job.id, kind="image", url=image_url, name="Set image"))
    db.flush()
    db.commit()
    worker.enqueue(job.id)
    log.info("import queued", extra={"job_id": job.id, "set": num, "booklets": len(body.booklets), "by": user.username})
    return job_dict(job)


def job_dict(job: ImportJob) -> dict:
    return {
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
