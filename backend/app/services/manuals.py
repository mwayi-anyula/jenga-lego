"""Storing PDFs as manuals: validation, SHA256 de-duplication and file placement."""
from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import LegoSet, Manual
from ..storage import (
    move_into_place,
    remove_quietly,
    safe_join,
    set_dir_name,
    sha256_file,
    slugify,
    unique_path,
    validate_pdf,
)

log = logging.getLogger(__name__)


class UploadTooLargeError(ValueError):
    pass


class DuplicateManualError(Exception):
    def __init__(self, existing: Manual):
        super().__init__("duplicate")
        self.existing = existing


def new_tmp_path(suffix: str = ".part") -> Path:
    s = get_settings()
    s.tmp_dir.mkdir(parents=True, exist_ok=True)
    return s.tmp_dir / f"{uuid.uuid4().hex}{suffix}"


def save_stream_to_tmp(src: BinaryIO, max_bytes: int | None = None) -> Path:
    max_bytes = max_bytes or get_settings().max_upload_mb * 1024 * 1024
    tmp = new_tmp_path()
    size = 0
    try:
        with tmp.open("wb") as out:
            while chunk := src.read(1024 * 1024):
                size += len(chunk)
                if size > max_bytes:
                    raise UploadTooLargeError(f"File exceeds {max_bytes // (1024 * 1024)} MB limit")
                out.write(chunk)
    except BaseException:
        remove_quietly(tmp)
        raise
    return tmp


def manual_abs_path(manual: Manual) -> Path:
    return safe_join(get_settings().manuals_dir, manual.file_path)


def next_booklet_number(db: Session, set_id: int) -> int:
    current = db.scalar(select(func.max(Manual.booklet_number)).where(Manual.set_id == set_id))
    return (current or 0) + 1


def _target_path(lego_set: LegoSet, name: str, digest: str) -> tuple[Path, str]:
    s = get_settings()
    folder = set_dir_name(lego_set.set_number)
    filename = f"{slugify(name or 'manual', 'manual', 60)}-{digest[:10]}.pdf"
    path = unique_path(safe_join(s.manuals_dir, folder, filename))
    return path, f"{folder}/{path.name}"


def ingest_pdf(
    db: Session,
    tmp: Path,
    lego_set: LegoSet,
    *,
    name: str = "",
    booklet_number: int | None = None,
    language: str = "",
    description: str = "",
    source_url: str | None = None,
    original_filename: str = "",
    user_id: int | None = None,
) -> Manual:
    """Validate a temp PDF and store it as a manual of ``lego_set``.

    Raises InvalidPdfError or DuplicateManualError (tmp file is removed in both cases).
    """
    try:
        pages = validate_pdf(tmp)
        digest = sha256_file(tmp)
        existing = db.scalar(select(Manual).where(Manual.sha256 == digest))
        if existing is not None:
            raise DuplicateManualError(existing)
        if booklet_number is None:
            booklet_number = next_booklet_number(db, lego_set.id)
        name = (name or f"Booklet {booklet_number}").strip()[:255]
        dest, rel = _target_path(lego_set, name, digest)
        size = tmp.stat().st_size
        move_into_place(tmp, dest)
    except BaseException:
        remove_quietly(tmp)
        raise
    manual = Manual(
        set_id=lego_set.id,
        name=name,
        booklet_number=booklet_number,
        language=language[:16],
        description=description,
        file_path=rel,
        file_size=size,
        sha256=digest,
        page_count=pages,
        source_url=source_url,
        original_filename=original_filename[:255],
        uploaded_by=user_id,
    )
    db.add(manual)
    try:
        db.flush()
    except Exception:
        remove_quietly(dest)
        raise
    log.info("manual stored", extra={"manual_id": manual.id, "set": lego_set.set_number, "sha256": digest, "bytes": size})
    return manual


def replace_pdf(db: Session, manual: Manual, tmp: Path) -> Manual:
    try:
        pages = validate_pdf(tmp)
        digest = sha256_file(tmp)
        existing = db.scalar(select(Manual).where(Manual.sha256 == digest, Manual.id != manual.id))
        if existing is not None:
            raise DuplicateManualError(existing)
        old_path = manual_abs_path(manual)
        dest, rel = _target_path(manual.set, manual.name, digest)
        size = tmp.stat().st_size
        move_into_place(tmp, dest)
    except BaseException:
        remove_quietly(tmp)
        raise
    manual.file_path, manual.sha256, manual.file_size, manual.page_count = rel, digest, size, pages
    db.flush()
    if old_path != dest:
        remove_quietly(old_path)
    return manual


def delete_manual_file(manual: Manual) -> None:
    try:
        remove_quietly(manual_abs_path(manual))
    except Exception:  # noqa: BLE001
        log.warning("could not delete manual file", extra={"manual_id": manual.id})
