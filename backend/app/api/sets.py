from __future__ import annotations

import logging
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user, require_permission
from ..models import Build, CollectionEntry, LegoSet, Manual, ReadingProgress, RecentlyViewed, SetCategory, User, utcnow
from ..schemas import SetIn, SetUpdateIn
from ..services.images import InvalidImageError, image_abs_path, store_set_image
from ..services.manuals import delete_manual_file
from ..storage import UnsafePathError, remove_quietly, safe_join
from .serializers import set_detail, set_summary

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["sets"])

SortKey = Literal["name", "number", "year", "age", "pieces", "added", "theme"]


def manual_count_subq():
    return select(Manual.set_id, func.count(Manual.id).label("cnt")).group_by(Manual.set_id).subquery()


def set_query(db: Session, user: User):
    mc = manual_count_subq()
    q = (
        select(LegoSet, CollectionEntry, Build, func.coalesce(mc.c.cnt, 0))
        .outerjoin(CollectionEntry, and_(CollectionEntry.set_id == LegoSet.id, CollectionEntry.user_id == user.id))
        .outerjoin(Build, and_(Build.set_id == LegoSet.id, Build.user_id == user.id))
        .outerjoin(mc, mc.c.set_id == LegoSet.id)
    )
    return q, mc


def apply_filters(q, mc, *, search, theme, subtheme, category=None, brand=None, age_min, age_max, pieces_min, pieces_max, year_min, year_max, ownership, build_status, has_manuals):
    if search:
        for term in search.split():
            like = f"%{term.lstrip('#')}%"
            q = q.where(
                or_(
                    LegoSet.name.ilike(like),
                    LegoSet.set_number.ilike(like),
                    LegoSet.theme.ilike(like),
                    LegoSet.subtheme.ilike(like),
                    LegoSet.brand.ilike(like),
                    LegoSet.keywords.ilike(like),
                    LegoSet.description.ilike(like),
                    LegoSet.id.in_(select(SetCategory.set_id).where(SetCategory.name.ilike(like))),
                )
            )
    if theme:
        q = q.where(LegoSet.theme.in_(theme))
    if subtheme:
        q = q.where(LegoSet.subtheme.in_(subtheme))
    if brand:
        q = q.where(LegoSet.brand.in_(brand))
    if category:
        q = q.where(LegoSet.id.in_(select(SetCategory.set_id).where(SetCategory.slug.in_(category))))
    if age_min is not None:
        q = q.where(LegoSet.age_min >= age_min)
    if age_max is not None:
        q = q.where(LegoSet.age_min <= age_max)
    if pieces_min is not None:
        q = q.where(LegoSet.pieces >= pieces_min)
    if pieces_max is not None:
        q = q.where(LegoSet.pieces <= pieces_max)
    if year_min is not None:
        q = q.where(LegoSet.year >= year_min)
    if year_max is not None:
        q = q.where(LegoSet.year <= year_max)
    if ownership:
        conds = []
        for o in ownership:
            if o == "not_owned":
                conds.append(or_(CollectionEntry.id.is_(None), CollectionEntry.ownership == "not_owned"))
            else:
                conds.append(CollectionEntry.ownership == o)
        q = q.where(or_(*conds))
    if build_status:
        conds = []
        for b in build_status:
            if b == "not_started":
                conds.append(or_(Build.id.is_(None), Build.status == "not_started"))
            else:
                conds.append(Build.status == b)
        q = q.where(or_(*conds))
    if has_manuals is True:
        q = q.where(mc.c.cnt > 0)
    elif has_manuals is False:
        q = q.where(mc.c.cnt.is_(None))
    return q


def sort_clause(sort: str, order: str):
    desc = order == "desc"
    if sort == "number":
        # Natural order for numeric set numbers: shorter numbers first, then lexical.
        length = func.length(LegoSet.set_number)
        return [length.desc() if desc else length.asc(), LegoSet.set_number.desc() if desc else LegoSet.set_number.asc()]
    col = {
        "name": func.lower(LegoSet.name),
        "year": LegoSet.year,
        "age": LegoSet.age_min,
        "pieces": LegoSet.pieces,
        "added": LegoSet.created_at,
        "theme": func.lower(LegoSet.theme),
    }[sort]
    nulls_last = case((col.is_(None), 1), else_=0)
    return [nulls_last, col.desc() if desc else col.asc(), func.lower(LegoSet.name), LegoSet.id]


@router.get("/sets")
def list_sets(
    q: str | None = Query(None, max_length=200),
    theme: list[str] = Query(default_factory=list),
    subtheme: list[str] = Query(default_factory=list),
    category: list[str] = Query(default_factory=list),
    brand: list[str] = Query(default_factory=list),
    age_min: float | None = None,
    age_max: float | None = None,
    pieces_min: int | None = None,
    pieces_max: int | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    ownership: list[Literal["not_owned", "owned", "wishlist"]] = Query(default_factory=list),
    build_status: list[Literal["not_started", "building", "completed", "partial", "disassembled", "incomplete"]] = Query(default_factory=list),
    has_manuals: bool | None = None,
    sort: SortKey = "name",
    order: Literal["asc", "desc"] = "asc",
    page: int = Query(1, ge=1),
    page_size: int = Query(48, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    base, mc = set_query(db, user)
    filtered = apply_filters(
        base, mc, search=q, theme=theme, subtheme=subtheme, category=category, brand=brand, age_min=age_min, age_max=age_max,
        pieces_min=pieces_min, pieces_max=pieces_max, year_min=year_min, year_max=year_max,
        ownership=ownership, build_status=build_status, has_manuals=has_manuals,
    )
    total = db.scalar(select(func.count()).select_from(filtered.subquery())) or 0
    rows = db.execute(filtered.order_by(*sort_clause(sort, order)).offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "items": [set_summary(s, c, b, cnt) for s, c, b, cnt in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
    }


@router.get("/facets")
def facets(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    themes = db.execute(
        select(LegoSet.theme, LegoSet.subtheme, func.count(LegoSet.id)).group_by(LegoSet.theme, LegoSet.subtheme).order_by(LegoSet.theme, LegoSet.subtheme)
    ).all()
    tree: dict[str, dict] = {}
    for theme, sub, cnt in themes:
        t = tree.setdefault(theme or "", {"name": theme or "", "count": 0, "subthemes": []})
        t["count"] += cnt
        if sub:
            t["subthemes"].append({"name": sub, "count": cnt})
    stats = db.execute(
        select(func.min(LegoSet.year), func.max(LegoSet.year), func.min(LegoSet.pieces), func.max(LegoSet.pieces), func.min(LegoSet.age_min), func.max(LegoSet.age_min))
    ).one()
    return {
        "themes": list(tree.values()),
        "categories": category_facets(db),
        "brands": [{"name": b, "count": c} for b, c in db.execute(select(LegoSet.brand, func.count(LegoSet.id)).group_by(LegoSet.brand).order_by(LegoSet.brand))],
        "year_range": [stats[0], stats[1]],
        "pieces_range": [stats[2], stats[3]],
        "age_range": [stats[4], stats[5]],
    }


def category_facets(db: Session) -> list[dict]:
    rows = db.execute(
        select(SetCategory.slug, func.min(SetCategory.name), func.count(SetCategory.set_id)).group_by(SetCategory.slug).order_by(func.min(SetCategory.name))
    ).all()
    return [{"slug": slug, "name": name, "count": cnt} for slug, name, cnt in rows]


@router.get("/lego-categories")
def lego_categories(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """LEGO shop categories with counts and a representative image."""
    out = category_facets(db)
    for c in out:
        s = db.scalar(
            select(LegoSet).join(SetCategory, SetCategory.set_id == LegoSet.id)
            .where(SetCategory.slug == c["slug"], LegoSet.image_path.is_not(None)).order_by(LegoSet.created_at.desc()).limit(1)
        )
        c["image"] = f"/api/images/{s.image_path}" if s else None
    return out


@router.get("/categories")
def categories(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Themes with counts and a representative image, for the Categories page."""
    data = facets(user, db)
    for t in data["themes"]:
        s = db.scalar(
            select(LegoSet).where(LegoSet.theme == t["name"], LegoSet.image_path.is_not(None)).order_by(LegoSet.created_at.desc()).limit(1)
        )
        t["image"] = f"/api/images/{s.image_path}" if s else None
    return data["themes"]


def _get_set(db: Session, set_id: int) -> LegoSet:
    s = db.get(LegoSet, set_id)
    if s is None:
        raise HTTPException(404, "set_not_found")
    return s


def detail_for(db: Session, s: LegoSet, user: User) -> dict:
    c = db.scalar(select(CollectionEntry).where(CollectionEntry.user_id == user.id, CollectionEntry.set_id == s.id))
    b = db.scalar(select(Build).where(Build.user_id == user.id, Build.set_id == s.id))
    ids = [m.id for m in s.manuals]
    progress = {}
    if ids:
        for p in db.scalars(select(ReadingProgress).where(ReadingProgress.user_id == user.id, ReadingProgress.manual_id.in_(ids))):
            progress[p.manual_id] = {"page": p.page, "zoom": p.zoom, "zoom_mode": p.zoom_mode, "updated_at": p.updated_at.isoformat()}
    return set_detail(s, c, b, progress)


@router.get("/sets/by-number/{set_number}")
def get_set_by_number(set_number: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = db.scalar(select(LegoSet).where(LegoSet.set_number == set_number))
    if s is None:
        raise HTTPException(404, "set_not_found")
    return detail_for(db, s, user)


@router.get("/sets/{set_id}")
def get_set(set_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return detail_for(db, _get_set(db, set_id), user)


@router.post("/sets/{set_id}/viewed", status_code=204)
def mark_viewed(set_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _get_set(db, set_id)
    rv = db.scalar(select(RecentlyViewed).where(RecentlyViewed.user_id == user.id, RecentlyViewed.set_id == set_id))
    if rv is None:
        db.add(RecentlyViewed(user_id=user.id, set_id=set_id, viewed_at=utcnow()))
    else:
        rv.viewed_at = utcnow()


@router.post("/sets", status_code=201)
def create_set(body: SetIn, owned: bool = False, user: User = Depends(require_permission("upload")), db: Session = Depends(get_db)):
    from ..services.catalog import auto_set_number, normalize_brand

    body.brand = normalize_brand(body.brand)
    auto = not body.set_number
    if auto:
        body.set_number = auto_set_number(db, body.brand, body.name)
    if db.scalar(select(LegoSet).where(LegoSet.set_number == body.set_number)):
        raise HTTPException(status.HTTP_409_CONFLICT, "set_exists")
    s = LegoSet(**body.model_dump(), source="manual", extra={"auto_number": True} if auto else {})
    db.add(s)
    db.flush()
    if owned:
        from ..services.catalog import mark_owned

        mark_owned(db, user.id, s.id)
        db.flush()
    log.info("set created", extra={"set": s.set_number, "by": user.username})
    return detail_for(db, s, user)


@router.patch("/sets/{set_id}")
def update_set(set_id: int, body: SetUpdateIn, user: User = Depends(require_permission("edit_catalog")), db: Session = Depends(get_db)):
    s = _get_set(db, set_id)
    data = body.model_dump(exclude_unset=True)
    cats = data.pop("categories", None)
    if cats is not None:
        from ..services.catalog import apply_categories

        apply_categories(db, s, cats, replace=True)
    if "brand" in data:
        from ..services.catalog import normalize_brand

        data["brand"] = normalize_brand(data["brand"])
    for k, v in data.items():
        if k in ("name",) and v is None:
            continue
        if isinstance(getattr(s, k), str) and v is None:
            v = ""
        setattr(s, k, v)
    s.updated_at = utcnow()
    db.flush()
    return detail_for(db, s, user)


@router.delete("/sets/{set_id}", status_code=204)
def delete_set(set_id: int, user: User = Depends(require_permission("edit_catalog")), db: Session = Depends(get_db)):
    s = _get_set(db, set_id)
    from ..services.pictures import remove_manual_pictures

    for m in list(s.manuals):
        delete_manual_file(m)
        remove_manual_pictures(m)
    img = image_abs_path(s)
    db.delete(s)
    db.flush()
    remove_quietly(img)
    log.info("set deleted", extra={"set": s.set_number, "by": user.username})


@router.post("/sets/{set_id}/image")
async def upload_image(set_id: int, file: UploadFile = File(...), user: User = Depends(require_permission("upload")), db: Session = Depends(get_db)):
    s = _get_set(db, set_id)
    data = await file.read(16 * 1024 * 1024)
    try:
        store_set_image(s, data)
    except InvalidImageError as exc:
        raise HTTPException(400, str(exc)) from exc
    s.updated_at = utcnow()
    db.flush()
    return detail_for(db, s, user)


@router.get("/sets/{set_id}/cover")
def set_cover(set_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Picture for sets without their own image: the first booklet's cover."""
    from ..services.pictures import manual_cover_path

    s = _get_set(db, set_id)
    for m in s.manuals:
        p = manual_cover_path(m)
        if p is not None:
            return FileResponse(p, headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})
    raise HTTPException(404, "no_cover")


@router.get("/images/{path:path}")
def get_image(path: str, user: User = Depends(get_current_user)):
    try:
        p = safe_join(get_settings().images_dir, path)
    except UnsafePathError as exc:
        raise HTTPException(400, "invalid_path") from exc
    if not p.is_file():
        raise HTTPException(404, "not_found")
    return FileResponse(p, headers={"Cache-Control": "private, max-age=604800"})
