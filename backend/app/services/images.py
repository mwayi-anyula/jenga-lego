"""Set artwork storage."""
from __future__ import annotations

from pathlib import Path

from ..config import get_settings
from ..models import LegoSet
from ..storage import detect_image_ext, remove_quietly, safe_join, set_dir_name

MAX_IMAGE_BYTES = 15 * 1024 * 1024


class InvalidImageError(ValueError):
    pass


def store_set_image(lego_set: LegoSet, data: bytes) -> str:
    if len(data) > MAX_IMAGE_BYTES:
        raise InvalidImageError("Image too large")
    ext = detect_image_ext(data[:16])
    if not ext:
        raise InvalidImageError("Unsupported image type (use PNG, JPEG, GIF or WebP)")
    s = get_settings()
    rel = f"sets/{set_dir_name(lego_set.set_number)}{ext}"
    dest = safe_join(s.images_dir, rel)
    dest.parent.mkdir(parents=True, exist_ok=True)
    old = image_abs_path(lego_set)
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(dest)
    if old and old != dest:
        remove_quietly(old)
    lego_set.image_path = rel
    return rel


def image_abs_path(lego_set: LegoSet) -> Path | None:
    if not lego_set.image_path:
        return None
    return safe_join(get_settings().images_dir, lego_set.image_path)
