"""Filesystem helpers: safe paths, hashing, PDF validation, image handling."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import unicodedata
from pathlib import Path

from pypdf import PdfReader

PDF_MAGIC = b"%PDF-"
IMAGE_TYPES = {
    b"\x89PNG\r\n\x1a\n": ".png",
    b"\xff\xd8\xff": ".jpg",
    b"GIF87a": ".gif",
    b"GIF89a": ".gif",
}


class UnsafePathError(ValueError):
    pass


def safe_join(base: Path, *parts: str) -> Path:
    """Join path parts under base, refusing anything that escapes it (path traversal)."""
    base_resolved = base.resolve()
    candidate = base_resolved.joinpath(*parts).resolve()
    if candidate != base_resolved and base_resolved not in candidate.parents:
        raise UnsafePathError(f"Path escapes storage root: {'/'.join(parts)}")
    return candidate


_slug_re = re.compile(r"[^A-Za-z0-9._-]+")


def slugify(value: str, fallback: str = "file", max_len: int = 80) -> str:
    value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    value = _slug_re.sub("-", value).strip("-._")
    return (value[:max_len] or fallback).lower()


def set_dir_name(set_number: str) -> str:
    return slugify(set_number, fallback="unknown")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class InvalidPdfError(ValueError):
    pass


def validate_pdf(path: Path) -> int:
    """Return the page count, or raise InvalidPdfError when the file isn't a readable PDF."""
    with path.open("rb") as f:
        head = f.read(1024)
    if PDF_MAGIC not in head:
        raise InvalidPdfError("File is not a PDF (missing %PDF header)")
    try:
        reader = PdfReader(str(path), strict=False)
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception as exc:  # noqa: BLE001
                raise InvalidPdfError("PDF is encrypted") from exc
        count = len(reader.pages)
    except InvalidPdfError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise InvalidPdfError(f"PDF could not be read: {exc}") from exc
    if count < 1:
        raise InvalidPdfError("PDF has no pages")
    return count


def detect_image_ext(data: bytes) -> str | None:
    for magic, ext in IMAGE_TYPES.items():
        if data.startswith(magic):
            return ext
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def move_into_place(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.replace(src, dest)
    except OSError:
        shutil.move(str(src), str(dest))


def unique_path(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    i = 2
    while True:
        cand = path.with_name(f"{stem}-{i}{suffix}")
        if not cand.exists():
            return cand
        i += 1


def remove_quietly(path: Path | None) -> None:
    if path is None:
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass
