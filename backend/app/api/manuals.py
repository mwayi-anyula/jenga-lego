from __future__ import annotations

import logging
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user, require_permission
from ..models import LegoSet, Manual, ReadingProgress, User, utcnow
from ..schemas import ManualUpdateIn, ProgressIn, SetIn
from ..services.manuals import (
    DuplicateManualError,
    UploadTooLargeError,
    delete_manual_file,
    ingest_pdf,
    manual_abs_path,
    replace_pdf,
    save_stream_to_tmp,
)
from ..services.pictures import InvalidPictureError, manual_cover_path, remove_manual_image, remove_manual_pictures, store_manual_image
from ..storage import InvalidPdfError, slugify
from .serializers import manual_dict

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["manuals"])


def _get_manual(db: Session, manual_id: int) -> Manual:
    m = db.get(Manual, manual_id)
    if m is None:
        raise HTTPException(404, "manual_not_found")
    return m


def _duplicate(exc: DuplicateManualError) -> HTTPException:
    m = exc.existing
    return HTTPException(
        status.HTTP_409_CONFLICT,
        {"code": "duplicate_pdf", "manual_id": m.id, "set_id": m.set_id, "set_number": m.set.set_number, "name": m.name},
    )


@router.post("/manuals/upload", status_code=201)
async def upload_manual(
    file: UploadFile,
    set_id: int | None = Form(None),
    new_set_number: str | None = Form(None),
    new_set_name: str | None = Form(None),
    new_set_theme: str = Form(""),
    new_set_year: int | None = Form(None),
    new_set_pieces: int | None = Form(None),
    new_set_age: str = Form(""),
    new_set_brand: str = Form("LEGO"),
    new_set_owned: bool = Form(False),
    name: str = Form(""),
    booklet_number: int | None = Form(None),
    language: str = Form(""),
    description: str = Form(""),
    user: User = Depends(require_permission("upload")),
    db: Session = Depends(get_db),
):
    if not (file.filename or "").lower().endswith(".pdf") and file.content_type not in ("application/pdf", "application/x-pdf"):
        raise HTTPException(400, {"code": "not_pdf"})
    try:
        tmp = await run_in_threadpool(save_stream_to_tmp, file.file)
    except UploadTooLargeError as exc:
        raise HTTPException(413, {"code": "too_large", "detail": str(exc)}) from exc

    if set_id is not None:
        lego_set = db.get(LegoSet, set_id)
        if lego_set is None:
            tmp.unlink(missing_ok=True)
            raise HTTPException(404, "set_not_found")
    else:
        number = (new_set_number or "").strip()
        lego_set = db.scalar(select(LegoSet).where(LegoSet.set_number == number)) if number else None
        if lego_set is None:
            from ..providers.lego import parse_age

            from ..services.catalog import auto_set_number, normalize_brand

            age_label, age_min = parse_age(new_set_age) if new_set_age else ("", None)
            brand = normalize_brand(new_set_brand)
            auto = False
            if not number and (new_set_name or "").strip():
                number, auto = auto_set_number(db, brand, new_set_name.strip()), True
            try:
                data = SetIn(
                    set_number=number or "",
                    brand=brand,
                    name=(new_set_name or number or "").strip(),
                    theme=new_set_theme.strip(),
                    year=new_set_year,
                    pieces=new_set_pieces,
                    age_label=age_label,
                    age_min=age_min,
                )
            except ValidationError as exc:
                tmp.unlink(missing_ok=True)
                raise HTTPException(422, {"code": "invalid_set", "detail": exc.errors(include_url=False, include_context=False)}) from exc
            lego_set = LegoSet(**data.model_dump(), source="upload", extra={"auto_number": True} if auto else {})
            db.add(lego_set)
            db.flush()
            if new_set_owned:
                from ..services.catalog import mark_owned

                mark_owned(db, user.id, lego_set.id)
    try:
        manual = await run_in_threadpool(
            ingest_pdf,
            db,
            tmp,
            lego_set,
            name=name or (file.filename or "").rsplit(".", 1)[0],
            booklet_number=booklet_number,
            language=language,
            description=description,
            original_filename=file.filename or "",
            user_id=user.id,
        )
    except InvalidPdfError as exc:
        db.rollback()
        raise HTTPException(400, {"code": "invalid_pdf", "detail": str(exc)}) from exc
    except DuplicateManualError as exc:
        db.rollback()
        raise _duplicate(exc) from exc
    lego_set.updated_at = utcnow()
    log.info("manual uploaded", extra={"manual_id": manual.id, "set": lego_set.set_number, "by": user.username})
    return {**manual_dict(manual), "set_number": lego_set.set_number}


@router.patch("/manuals/{manual_id}")
def update_manual(manual_id: int, body: ManualUpdateIn, user: User = Depends(require_permission("upload")), db: Session = Depends(get_db)):
    m = _get_manual(db, manual_id)
    for k, v in body.model_dump(exclude_unset=True).items():
        if v is not None:
            setattr(m, k, v)
    db.flush()
    return manual_dict(m)


@router.post("/manuals/{manual_id}/replace")
async def replace_manual(manual_id: int, file: UploadFile, user: User = Depends(require_permission("upload")), db: Session = Depends(get_db)):
    m = _get_manual(db, manual_id)
    try:
        tmp = await run_in_threadpool(save_stream_to_tmp, file.file)
    except UploadTooLargeError as exc:
        raise HTTPException(413, {"code": "too_large", "detail": str(exc)}) from exc
    try:
        await run_in_threadpool(replace_pdf, db, m, tmp)
    except InvalidPdfError as exc:
        raise HTTPException(400, {"code": "invalid_pdf", "detail": str(exc)}) from exc
    except DuplicateManualError as exc:
        raise _duplicate(exc) from exc
    m.original_filename = (file.filename or m.original_filename)[:255]
    # Reading positions past the new page count are clamped.
    for p in db.scalars(select(ReadingProgress).where(ReadingProgress.manual_id == m.id)):
        if m.page_count and p.page > m.page_count:
            p.page = m.page_count
    db.flush()
    return manual_dict(m)


@router.delete("/manuals/{manual_id}", status_code=204)
def delete_manual(manual_id: int, user: User = Depends(require_permission("edit_catalog")), db: Session = Depends(get_db)):
    m = _get_manual(db, manual_id)
    delete_manual_file(m)
    remove_manual_pictures(m)
    db.delete(m)
    log.info("manual deleted", extra={"manual_id": manual_id, "by": user.username})


@router.get("/manuals/{manual_id}")
def get_manual(manual_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = _get_manual(db, manual_id)
    p = db.scalar(select(ReadingProgress).where(ReadingProgress.user_id == user.id, ReadingProgress.manual_id == m.id))
    s = m.set
    siblings = [{"id": x.id, "name": x.name, "booklet_number": x.booklet_number, "page_count": x.page_count} for x in s.manuals]
    return {
        **manual_dict(m),
        "set": {"id": s.id, "set_number": s.set_number, "name": s.name},
        "siblings": siblings,
        "progress": {"page": p.page, "zoom": p.zoom, "zoom_mode": p.zoom_mode} if p else None,
    }


@router.get("/manuals/{manual_id}/file")
def manual_file(manual_id: int, download: bool = False, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = _get_manual(db, manual_id)
    path = manual_abs_path(m)
    if not path.is_file():
        raise HTTPException(404, "file_missing")
    filename = f"{slugify(m.set.set_number)}-{slugify(m.name, 'manual')}.pdf"
    disposition = "attachment" if download else "inline"
    return FileResponse(
        path,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"{disposition}; filename=\"{filename}\"; filename*=UTF-8''{quote(filename)}",
            "Cache-Control": "private, max-age=86400",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/manuals/{manual_id}/cover")
def manual_cover(manual_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Custom booklet image, else the PDF's first page (rendered once and cached)."""
    m = _get_manual(db, manual_id)
    path = manual_cover_path(m)
    if path is None:
        raise HTTPException(404, "no_cover")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=604800", "X-Content-Type-Options": "nosniff"})


@router.post("/manuals/{manual_id}/image")
async def upload_manual_image(manual_id: int, file: UploadFile = File(...), user: User = Depends(require_permission("upload")), db: Session = Depends(get_db)):
    m = _get_manual(db, manual_id)
    data = await file.read(16 * 1024 * 1024)
    try:
        await run_in_threadpool(store_manual_image, m, data)
    except InvalidPictureError as exc:
        raise HTTPException(400, {"code": "invalid_image", "detail": str(exc)}) from exc
    db.flush()
    return manual_dict(m)


@router.delete("/manuals/{manual_id}/image")
def delete_manual_image(manual_id: int, user: User = Depends(require_permission("upload")), db: Session = Depends(get_db)):
    m = _get_manual(db, manual_id)
    remove_manual_image(m)
    db.flush()
    return manual_dict(m)


@router.get("/manuals/{manual_id}/progress")
def get_progress(manual_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _get_manual(db, manual_id)
    p = db.scalar(select(ReadingProgress).where(ReadingProgress.user_id == user.id, ReadingProgress.manual_id == manual_id))
    return {"page": p.page, "zoom": p.zoom, "zoom_mode": p.zoom_mode} if p else None


@router.put("/manuals/{manual_id}/progress")
def put_progress(manual_id: int, body: ProgressIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = _get_manual(db, manual_id)
    page = min(body.page, m.page_count) if m.page_count else body.page
    p = db.scalar(select(ReadingProgress).where(ReadingProgress.user_id == user.id, ReadingProgress.manual_id == manual_id))
    if p is None:
        # Opening a booklet and only looking at the cover is not progress: nothing is stored
        # until a later page is reached.
        if page <= 1:
            return None
        p = ReadingProgress(user_id=user.id, manual_id=manual_id)
        db.add(p)
    p.page, p.zoom, p.zoom_mode, p.updated_at = page, body.zoom, body.zoom_mode, utcnow()
    db.flush()
    return {"page": p.page, "zoom": p.zoom, "zoom_mode": p.zoom_mode}


@router.delete("/manuals/{manual_id}/progress", status_code=204)
def reset_manual_progress(manual_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Start one booklet over (for the current user only)."""
    _get_manual(db, manual_id)
    db.query(ReadingProgress).filter(ReadingProgress.user_id == user.id, ReadingProgress.manual_id == manual_id).delete(synchronize_session=False)
