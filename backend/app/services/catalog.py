"""Creating/updating catalog sets from provider data."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ImportItem, ImportJob, LegoSet, Manual, SetCategory
from ..storage import slugify

META_FIELDS = ("name", "theme", "subtheme", "year", "pieces", "age_label", "age_min", "description", "image_url", "instructions_url")


def apply_categories(db: Session, lego_set: LegoSet, categories: list[dict], replace: bool = False) -> None:
    """Add categories ({name, slug}) to a set. With replace, the set ends up with exactly these."""
    wanted: dict[str, str] = {}
    for c in categories or []:
        name = str(c.get("name") or "").strip()[:128]
        slug = str(c.get("slug") or "").strip().lower()[:255] or f"custom/{slugify(name, '')}"
        if name and slug and slug != "custom/":
            wanted.setdefault(slug, name)
    existing = {c.slug: c for c in lego_set.categories}
    if replace:
        for slug, c in existing.items():
            if slug not in wanted:
                lego_set.categories.remove(c)
    for slug, name in wanted.items():
        if slug in existing:
            existing[slug].name = name
        else:
            lego_set.categories.append(SetCategory(slug=slug, name=name))
    db.flush()


def upsert_set(db: Session, number: str, provider: str, locale: str, info: dict, override: dict | None = None) -> LegoSet:
    """Create the set, or fill gaps on an existing one (never overwrites edited metadata)."""
    override = override or {}
    lego_set = db.scalar(select(LegoSet).where(LegoSet.set_number == number))
    if lego_set is None:
        fields = {k: override.get(k) or info.get(k) for k in META_FIELDS}
        fields["name"] = fields["name"] or f"LEGO {number}"
        for k in ("theme", "subtheme", "age_label", "description"):
            fields[k] = fields[k] or ""
        extra = {"provider": provider, "locale": locale}
        if info.get("product_url"):
            extra["product_url"] = info["product_url"]
        lego_set = LegoSet(set_number=number, source=provider, extra=extra, **fields)
        db.add(lego_set)
        db.flush()
    else:
        for k in META_FIELDS:
            v = override.get(k) or info.get(k)
            if v and not getattr(lego_set, k):
                setattr(lego_set, k, v)
        if info.get("product_url") and not (lego_set.extra or {}).get("product_url"):
            lego_set.extra = {**(lego_set.extra or {}), "product_url": info["product_url"]}
    if info.get("categories"):
        apply_categories(db, lego_set, info["categories"])
    return lego_set


def queue_items(db: Session, job: ImportJob, lego_set: LegoSet, booklets: list[dict], include_image: bool, allowed) -> int:
    """Add download items for the chosen booklets (and artwork). Returns the number of new booklets."""
    existing_urls = {u for (u,) in db.execute(select(Manual.source_url).where(Manual.source_url.is_not(None))).all()}
    seen: set[str] = set()
    added = 0
    for idx, b in enumerate(booklets, start=1):
        url = b.get("url") or ""
        if not url or url in seen or not allowed(url):
            continue
        seen.add(url)
        number = b.get("booklet_number") or idx
        item = ImportItem(job_id=job.id, kind="manual", url=url, name=b.get("name") or f"Booklet {number}",
                          booklet_number=number, language=b.get("language") or "")
        if url in existing_urls:
            item.status, item.error = "duplicate", "Already in library"
        else:
            added += 1
        db.add(item)
    if include_image and lego_set.image_url and not lego_set.image_path and allowed(lego_set.image_url):
        db.add(ImportItem(job_id=job.id, kind="image", url=lego_set.image_url, name="Set image"))
    db.flush()
    return added


def normalize_brand(brand: str | None) -> str:
    """Empty or any spelling of "lego" counts as LEGO; other brands keep the user's spelling."""
    b = (brand or "").strip()
    return "LEGO" if not b or b.lower() == "lego" else b[:64]


def auto_set_number(db, brand: str, name: str) -> str:
    """Item number for things without one (non-LEGO booklets, own creations)."""
    from sqlalchemy import select as _select

    from ..models import LegoSet as _LegoSet
    from ..storage import slugify

    base = f"{slugify(brand, 'item')[:10]}-{slugify(name, 'item')[:18]}".strip("-")[:29]
    candidate, n = base, 2
    while db.scalar(_select(_LegoSet.id).where(_LegoSet.set_number == candidate)) is not None:
        candidate = f"{base}-{n}"[:32]
        n += 1
    return candidate


def mark_owned(db, user_id: int | None, set_id: int) -> None:
    """Mark a set as owned for one user (used when adding a new entry with "I own this")."""
    if user_id is None:
        return
    from sqlalchemy import select as _select

    from ..models import CollectionEntry, utcnow

    c = db.scalar(_select(CollectionEntry).where(CollectionEntry.user_id == user_id, CollectionEntry.set_id == set_id))
    if c is None:
        c = CollectionEntry(user_id=user_id, set_id=set_id)
        db.add(c)
    c.ownership = "owned"
    c.updated_at = utcnow()
