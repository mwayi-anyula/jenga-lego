"""Booklet covers and profile pictures.

* Booklet cover: a custom image if one was uploaded, otherwise the first page of the PDF,
  rendered once with PDFium and cached under images/thumbs/.
* Profile picture: a square crop, re-encoded (this also strips EXIF/location data).

Uploaded images are always decoded and re-encoded with Pillow, so only real images are stored.
"""
from __future__ import annotations

import io
import logging
import secrets
import threading
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from ..config import get_settings
from ..models import Manual, User
from ..storage import remove_quietly, safe_join

log = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
COVER_MAX_SIDE = 1200
THUMB_WIDTH = 600
AVATAR_SIDE = 256
Image.MAX_IMAGE_PIXELS = 80_000_000  # refuse decompression bombs

_render_lock = threading.Lock()


class InvalidPictureError(ValueError):
    pass


def _open(data: bytes) -> Image.Image:
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidPictureError("Image too large (max 15 MB)")
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise InvalidPictureError("Unsupported image (use PNG, JPEG, GIF or WebP)") from exc
    return ImageOps.exif_transpose(img)


def _encode(img: Image.Image) -> tuple[bytes, str]:
    buf = io.BytesIO()
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        img.convert("RGBA").save(buf, "PNG", optimize=True)
        return buf.getvalue(), ".png"
    img.convert("RGB").save(buf, "JPEG", quality=85, optimize=True)
    return buf.getvalue(), ".jpg"


def _write(rel: str, data: bytes) -> Path:
    dest = safe_join(get_settings().images_dir, rel)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(dest)
    return dest


def _abs(rel: str | None) -> Path | None:
    return safe_join(get_settings().images_dir, rel) if rel else None


# ---- booklet covers -------------------------------------------------------------------
def store_manual_image(manual: Manual, data: bytes) -> None:
    img = _open(data)
    img.thumbnail((COVER_MAX_SIDE, COVER_MAX_SIDE))
    blob, ext = _encode(img)
    old = _abs(manual.image_path)
    rel = f"manuals/manual-{manual.id}-{secrets.token_hex(4)}{ext}"
    _write(rel, blob)
    manual.image_path = rel
    remove_quietly(old)


def remove_manual_image(manual: Manual) -> None:
    remove_quietly(_abs(manual.image_path))
    manual.image_path = None


def _thumb_rel(manual: Manual) -> str:
    # Keyed by the PDF's hash: replacing the PDF automatically yields a new thumbnail.
    return f"thumbs/manual-{manual.id}-{manual.sha256[:12]}.jpg"


def manual_cover_path(manual: Manual) -> Path | None:
    """The custom cover, or the (cached) rendering of the PDF's first page. None if neither works."""
    custom = _abs(manual.image_path)
    if custom and custom.is_file():
        return custom
    thumb = safe_join(get_settings().images_dir, _thumb_rel(manual))
    if thumb.is_file():
        return thumb
    from .manuals import manual_abs_path

    pdf = manual_abs_path(manual)
    if not pdf.is_file():
        return None
    with _render_lock:
        if thumb.is_file():
            return thumb
        try:
            blob = render_first_page(pdf)
        except Exception:  # noqa: BLE001 - broken PDFs just get no thumbnail
            log.warning("could not render booklet thumbnail", extra={"manual_id": manual.id}, exc_info=True)
            return None
        for stale in thumb.parent.glob(f"manual-{manual.id}-*.jpg") if thumb.parent.is_dir() else []:
            remove_quietly(stale)
        return _write(_thumb_rel(manual), blob)


def render_first_page(pdf: Path, width: int = THUMB_WIDTH) -> bytes:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(pdf))
    try:
        page = doc[0]
        try:
            w, _ = page.get_size()
            bitmap = page.render(scale=max(0.1, width / w))
            img = bitmap.to_pil()
        finally:
            page.close()
    finally:
        doc.close()
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=82, optimize=True)
    return buf.getvalue()


def remove_manual_pictures(manual: Manual) -> None:
    """Delete the custom cover and cached thumbnails (when the booklet is deleted)."""
    remove_quietly(_abs(manual.image_path))
    d = get_settings().images_dir / "thumbs"
    if d.is_dir():
        for p in d.glob(f"manual-{manual.id}-*.jpg"):
            remove_quietly(p)


# ---- profile pictures -----------------------------------------------------------------
def store_avatar(user: User, data: bytes) -> None:
    img = _open(data)
    img = ImageOps.fit(img.convert("RGBA") if img.mode in ("RGBA", "LA", "P") else img, (AVATAR_SIDE, AVATAR_SIDE))
    blob, ext = _encode(img)
    old = _abs(user.avatar_path)
    rel = f"avatars/user-{user.id}-{secrets.token_hex(4)}{ext}"
    _write(rel, blob)
    user.avatar_path = rel
    remove_quietly(old)


def remove_avatar(user: User) -> None:
    remove_quietly(_abs(user.avatar_path))
    user.avatar_path = None


def avatar_path(user: User) -> Path | None:
    p = _abs(user.avatar_path)
    return p if p and p.is_file() else None
