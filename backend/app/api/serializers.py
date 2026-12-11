from __future__ import annotations

from ..models import Build, CollectionEntry, LegoSet, Manual
from ..schemas import ManualOut


def image_src(s: LegoSet) -> str | None:
    if s.image_path:
        ts = int(s.updated_at.timestamp()) if s.updated_at else 0
        return f"/api/images/{s.image_path}?v={ts}"
    return None


def collection_dict(c: CollectionEntry | None) -> dict:
    if c is None:
        return {"ownership": "not_owned", "quantity": 1, "purchase_date": None, "purchase_price": None, "currency": "",
                "location": "", "notes": "", "wishlist_priority": 3, "wishlist_notes": "", "target_price": None, "wishlisted_at": None}
    return {
        "ownership": c.ownership,
        "quantity": c.quantity,
        "purchase_date": c.purchase_date.isoformat() if c.purchase_date else None,
        "purchase_price": c.purchase_price,
        "currency": c.currency,
        "location": c.location,
        "notes": c.notes,
        "wishlist_priority": c.wishlist_priority,
        "wishlist_notes": c.wishlist_notes,
        "target_price": c.target_price,
        "wishlisted_at": c.wishlisted_at.isoformat() if c.wishlisted_at else None,
    }


def build_dict(b: Build | None) -> dict:
    if b is None:
        return {"status": "not_started", "notes": "", "missing_pieces": "", "started_on": None, "completed_on": None, "updated_at": None}
    return {
        "status": b.status,
        "notes": b.notes,
        "missing_pieces": b.missing_pieces,
        "started_on": b.started_on.isoformat() if b.started_on else None,
        "completed_on": b.completed_on.isoformat() if b.completed_on else None,
        "updated_at": b.updated_at.isoformat() if b.updated_at else None,
    }


def set_summary(s: LegoSet, c: CollectionEntry | None = None, b: Build | None = None, manual_count: int = 0) -> dict:
    return {
        "id": s.id,
        "set_number": s.set_number,
        "name": s.name,
        "brand": s.brand,
        "theme": s.theme,
        "subtheme": s.subtheme,
        "year": s.year,
        "pieces": s.pieces,
        "age_label": s.age_label,
        "age_min": s.age_min,
        # No set picture: fall back to the first booklet's cover (custom or first PDF page).
        "image": image_src(s) or (f"/api/sets/{s.id}/cover?v={int(s.updated_at.timestamp()) if s.updated_at else 0}" if manual_count else None),
        "auto_number": bool((s.extra or {}).get("auto_number")),
        "manual_count": manual_count,
        "ownership": c.ownership if c else "not_owned",
        "build_status": b.status if b else "not_started",
        "wishlist_priority": c.wishlist_priority if c else None,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }


def manual_cover_url(m: Manual) -> str:
    """Booklet cover: custom image or the PDF's first page (resolved by the endpoint)."""
    v = (m.image_path or "").rsplit("-", 1)[-1].split(".")[0] or m.sha256[:8]
    return f"/api/manuals/{m.id}/cover?v={v}"


def manual_dict(m: Manual) -> dict:
    d = ManualOut.model_validate(m).model_dump(mode="json")
    d["cover"] = manual_cover_url(m)
    d["has_custom_cover"] = bool(m.image_path)
    return d


def set_detail(s: LegoSet, c: CollectionEntry | None, b: Build | None, progress: dict[int, dict]) -> dict:
    d = set_summary(s, c, b, len(s.manuals))
    d.update(
        description=s.description,
        keywords=s.keywords,
        image_url=s.image_url,
        instructions_url=s.instructions_url,
        source=s.source,
        updated_at=s.updated_at.isoformat() if s.updated_at else None,
        manuals=[{**manual_dict(m), "progress": progress.get(m.id)} for m in s.manuals],
        categories=[{"name": c.name, "slug": c.slug} for c in s.categories],
        product_url=(s.extra or {}).get("product_url"),
        collection=collection_dict(c),
        build=build_dict(b),
    )
    return d
