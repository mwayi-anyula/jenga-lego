"""Per-user data: collection, wishlist, builds, sessions, recently viewed, dashboard."""
from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user
from ..models import (
    Build,
    BuildSession,
    CollectionEntry,
    LegoSet,
    Manual,
    ReadingProgress,
    RecentlyViewed,
    User,
    utcnow,
)
from ..schemas import BuildIn, CollectionIn, SessionNotesIn
from .serializers import build_dict, collection_dict, image_src, manual_cover_url, set_summary
from .sets import manual_count_subq

router = APIRouter(prefix="/api", tags=["personal"])


def _set(db: Session, set_id: int) -> LegoSet:
    s = db.get(LegoSet, set_id)
    if s is None:
        raise HTTPException(404, "set_not_found")
    return s


def _entry(db: Session, user: User, set_id: int) -> CollectionEntry:
    c = db.scalar(select(CollectionEntry).where(CollectionEntry.user_id == user.id, CollectionEntry.set_id == set_id))
    if c is None:
        c = CollectionEntry(user_id=user.id, set_id=set_id)
        db.add(c)
    return c


def _build(db: Session, user: User, set_id: int) -> Build:
    b = db.scalar(select(Build).where(Build.user_id == user.id, Build.set_id == set_id))
    if b is None:
        b = Build(user_id=user.id, set_id=set_id)
        db.add(b)
    return b


# ---- collection & wishlist ---------------------------------------------------------
@router.put("/sets/{set_id}/collection")
def put_collection(set_id: int, body: CollectionIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _set(db, set_id)
    c = _entry(db, user, set_id)
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        if v is None and k in ("currency", "location", "notes", "wishlist_notes"):
            v = ""
        if k == "ownership" and v is None:
            continue
        setattr(c, k, v)
    if c.ownership is None:
        c.ownership = "not_owned"
    if data.get("ownership") == "wishlist" and c.wishlisted_at is None:
        c.wishlisted_at = utcnow()
    c.updated_at = utcnow()
    db.flush()
    return collection_dict(c)


@router.post("/sets/{set_id}/move-to-owned")
def move_to_owned(set_id: int, body: CollectionIn | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _set(db, set_id)
    c = _entry(db, user, set_id)
    c.ownership = "owned"
    if body:
        for k, v in body.model_dump(exclude_unset=True, exclude={"ownership"}).items():
            setattr(c, k, v)
    if c.purchase_date is None:
        c.purchase_date = date.today()
    if c.purchase_price is None and c.target_price is not None:
        c.purchase_price = c.target_price
    db.flush()
    return collection_dict(c)


@router.get("/wishlist")
def wishlist(
    sort: Literal["priority", "added", "name", "price"] = "priority",
    priority: list[int] = Query(default_factory=list),
    theme: str | None = None,
    q: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mc = manual_count_subq()
    query = (
        select(LegoSet, CollectionEntry, Build, func.coalesce(mc.c.cnt, 0))
        .join(CollectionEntry, and_(CollectionEntry.set_id == LegoSet.id, CollectionEntry.user_id == user.id))
        .outerjoin(Build, and_(Build.set_id == LegoSet.id, Build.user_id == user.id))
        .outerjoin(mc, mc.c.set_id == LegoSet.id)
        .where(CollectionEntry.ownership == "wishlist")
    )
    if priority:
        query = query.where(CollectionEntry.wishlist_priority.in_(priority))
    if theme:
        query = query.where(LegoSet.theme == theme)
    if q:
        like = f"%{q}%"
        query = query.where((LegoSet.name.ilike(like)) | (LegoSet.set_number.ilike(like)))
    order = {
        "priority": [CollectionEntry.wishlist_priority.asc(), CollectionEntry.wishlisted_at.desc()],
        "added": [CollectionEntry.wishlisted_at.desc()],
        "name": [func.lower(LegoSet.name)],
        "price": [CollectionEntry.target_price.is_(None), CollectionEntry.target_price.asc()],
    }[sort]
    rows = db.execute(query.order_by(*order)).all()
    return [{**set_summary(s, c, b, cnt), "collection": collection_dict(c)} for s, c, b, cnt in rows]


# ---- builds ----------------------------------------------------------------------------
@router.put("/sets/{set_id}/build")
def put_build(set_id: int, body: BuildIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _set(db, set_id)
    b = _build(db, user, set_id)
    data = body.model_dump(exclude_unset=True)
    for k, v in data.items():
        if k in ("notes", "missing_pieces") and v is None:
            v = ""
        if k == "status" and v is None:
            continue
        setattr(b, k, v)
    if b.status is None:
        b.status = "not_started"
    today = date.today()
    if data.get("status") == "building" and b.started_on is None:
        b.started_on = today
    if data.get("status") == "completed" and b.completed_on is None and "completed_on" not in data:
        b.completed_on = today
        b.started_on = b.started_on or today
    b.updated_at = utcnow()
    db.flush()
    return build_dict(b)


@router.get("/builds")
def builds(
    status: list[Literal["building", "completed", "partial", "disassembled", "incomplete", "not_started"]] = Query(default_factory=list),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    mc = manual_count_subq()
    query = (
        select(LegoSet, CollectionEntry, Build, func.coalesce(mc.c.cnt, 0))
        .join(Build, and_(Build.set_id == LegoSet.id, Build.user_id == user.id))
        .outerjoin(CollectionEntry, and_(CollectionEntry.set_id == LegoSet.id, CollectionEntry.user_id == user.id))
        .outerjoin(mc, mc.c.set_id == LegoSet.id)
    )
    if status:
        query = query.where(Build.status.in_(status))
    rows = db.execute(query.order_by(Build.completed_on.desc(), Build.updated_at.desc())).all()
    result = []
    for s, c, b, cnt in rows:
        resume = _resume_for_set(db, user, s.id)
        totals = _session_totals(db, user, s.id)
        result.append({**set_summary(s, c, b, cnt), "build": build_dict(b), "resume": resume, "sessions": totals})
    return result


def _resume_for_set(db: Session, user: User, set_id: int) -> dict | None:
    row = db.execute(
        select(ReadingProgress, Manual)
        .join(Manual, Manual.id == ReadingProgress.manual_id)
        .where(ReadingProgress.user_id == user.id, Manual.set_id == set_id)
        .order_by(ReadingProgress.updated_at.desc())
        .limit(1)
    ).first()
    if row:
        p, m = row
        return {"manual_id": m.id, "manual_name": m.name, "page": p.page, "page_count": m.page_count}
    first = db.scalar(select(Manual).where(Manual.set_id == set_id).order_by(Manual.booklet_number).limit(1))
    if first:
        return {"manual_id": first.id, "manual_name": first.name, "page": 1, "page_count": first.page_count}
    return None


# ---- build sessions -------------------------------------------------------------------
def session_dict(s: BuildSession) -> dict:
    end = s.ended_at or (s.paused_at if s.state == "paused" else utcnow())
    duration = max(0, int((end - s.started_at).total_seconds()) - s.paused_seconds)
    return {
        "id": s.id,
        "set_id": s.set_id,
        "state": s.state,
        "started_at": s.started_at.isoformat() + "Z",
        "paused_at": s.paused_at.isoformat() + "Z" if s.paused_at else None,
        "ended_at": s.ended_at.isoformat() + "Z" if s.ended_at else None,
        "paused_seconds": s.paused_seconds,
        "duration_seconds": duration,
        "notes": s.notes,
    }


def _session_totals(db: Session, user: User, set_id: int) -> dict:
    sessions = db.scalars(select(BuildSession).where(BuildSession.user_id == user.id, BuildSession.set_id == set_id)).all()
    active = next((s for s in sessions if s.state != "finished"), None)
    return {
        "count": len(sessions),
        "total_seconds": sum(session_dict(s)["duration_seconds"] for s in sessions),
        "active": session_dict(active) if active else None,
    }


def _session(db: Session, user: User, session_id: int) -> BuildSession:
    s = db.get(BuildSession, session_id)
    if s is None or s.user_id != user.id:
        raise HTTPException(404, "session_not_found")
    return s


@router.get("/sets/{set_id}/sessions")
def list_sessions(set_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _set(db, set_id)
    rows = db.scalars(
        select(BuildSession).where(BuildSession.user_id == user.id, BuildSession.set_id == set_id).order_by(BuildSession.started_at.desc())
    ).all()
    return {"sessions": [session_dict(s) for s in rows], **_session_totals(db, user, set_id)}


@router.post("/sets/{set_id}/sessions", status_code=201)
def start_session(set_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _set(db, set_id)
    active = db.scalar(
        select(BuildSession).where(BuildSession.user_id == user.id, BuildSession.set_id == set_id, BuildSession.state != "finished")
    )
    if active:
        raise HTTPException(409, "session_active")
    s = BuildSession(user_id=user.id, set_id=set_id, started_at=utcnow())
    db.add(s)
    b = _build(db, user, set_id)
    if b.status in (None, "not_started", "disassembled"):
        b.status = "building"
        b.started_on = b.started_on or date.today()
    db.flush()
    return session_dict(s)


@router.post("/sessions/{session_id}/{action}")
def session_action(session_id: int, action: Literal["pause", "resume", "finish"], user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = _session(db, user, session_id)
    now = utcnow()
    if s.state == "finished":
        raise HTTPException(409, "session_finished")
    if action == "pause":
        if s.state != "running":
            raise HTTPException(409, "not_running")
        s.state, s.paused_at = "paused", now
    elif action == "resume":
        if s.state != "paused":
            raise HTTPException(409, "not_paused")
        s.paused_seconds += int((now - s.paused_at).total_seconds()) if s.paused_at else 0
        s.state, s.paused_at = "running", None
    else:
        if s.state == "paused" and s.paused_at:
            s.paused_seconds += int((now - s.paused_at).total_seconds())
        s.state, s.paused_at, s.ended_at = "finished", None, now
    db.flush()
    return session_dict(s)


@router.patch("/sessions/{session_id}")
def session_notes(session_id: int, body: SessionNotesIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = _session(db, user, session_id)
    s.notes = body.notes
    db.flush()
    return session_dict(s)


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(session_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(_session(db, user, session_id))


# ---- recently viewed, continue building, dashboard ---------------------------------------
@router.get("/recent")
def recent(limit: int = Query(50, ge=1, le=200), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    mc = manual_count_subq()
    rows = db.execute(
        select(LegoSet, CollectionEntry, Build, func.coalesce(mc.c.cnt, 0), RecentlyViewed.viewed_at)
        .join(RecentlyViewed, and_(RecentlyViewed.set_id == LegoSet.id, RecentlyViewed.user_id == user.id))
        .outerjoin(CollectionEntry, and_(CollectionEntry.set_id == LegoSet.id, CollectionEntry.user_id == user.id))
        .outerjoin(Build, and_(Build.set_id == LegoSet.id, Build.user_id == user.id))
        .outerjoin(mc, mc.c.set_id == LegoSet.id)
        .order_by(RecentlyViewed.viewed_at.desc())
        .limit(limit)
    ).all()
    return [{**set_summary(s, c, b, cnt), "viewed_at": v.isoformat() + "Z"} for s, c, b, cnt, v in rows]


@router.delete("/recent", status_code=204)
def clear_recent(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.query(RecentlyViewed).filter(RecentlyViewed.user_id == user.id).delete()


def continue_building(db: Session, user: User, limit: int = 6) -> list[dict]:
    """Manuals with saved reading progress; sets currently being built come first."""
    rows = db.execute(
        select(ReadingProgress, Manual, LegoSet, Build)
        .join(Manual, Manual.id == ReadingProgress.manual_id)
        .join(LegoSet, LegoSet.id == Manual.set_id)
        .outerjoin(Build, and_(Build.set_id == LegoSet.id, Build.user_id == user.id))
        .where(ReadingProgress.user_id == user.id)
        .order_by(ReadingProgress.updated_at.desc())
        .limit(100)
    ).all()
    seen: set[int] = set()
    items = []
    for p, m, s, b in rows:
        if s.id in seen or (b is not None and b.status == "completed"):
            continue
        seen.add(s.id)
        items.append({
            "set_id": s.id, "set_number": s.set_number, "set_name": s.name, "image": image_src(s),
            "manual_id": m.id, "manual_name": m.name, "page": p.page, "page_count": m.page_count,
            "build_status": b.status if b else "not_started", "updated_at": p.updated_at.isoformat() + "Z",
        })
    # Sets marked as building without reading progress yet.
    building = db.execute(
        select(LegoSet, Build).join(Build, and_(Build.set_id == LegoSet.id, Build.user_id == user.id)).where(Build.status == "building")
        .order_by(Build.updated_at.desc())
    ).all()
    for s, b in building:
        if s.id in seen:
            continue
        r = _resume_for_set(db, user, s.id)
        if r is None:
            continue
        seen.add(s.id)
        items.append({
            "set_id": s.id, "set_number": s.set_number, "set_name": s.name, "image": image_src(s),
            "manual_id": r["manual_id"], "manual_name": r["manual_name"], "page": r["page"], "page_count": r["page_count"],
            "build_status": "building", "updated_at": b.updated_at.isoformat() + "Z",
        })
    items.sort(key=lambda i: i["build_status"] != "building")
    return items[:limit]


@router.get("/continue")
def continue_endpoint(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return continue_building(db, user, limit=20)


@router.get("/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    total_sets = db.scalar(select(func.count(LegoSet.id))) or 0
    total_manuals = db.scalar(select(func.count(Manual.id))) or 0
    sets_with_manuals = db.scalar(select(func.count(func.distinct(Manual.set_id)))) or 0
    owned = db.execute(
        select(func.count(CollectionEntry.id), func.coalesce(func.sum(LegoSet.pieces * CollectionEntry.quantity), 0))
        .join(LegoSet, LegoSet.id == CollectionEntry.set_id)
        .where(CollectionEntry.user_id == user.id, CollectionEntry.ownership == "owned")
    ).one()
    wishlist_count = db.scalar(
        select(func.count(CollectionEntry.id)).where(CollectionEntry.user_id == user.id, CollectionEntry.ownership == "wishlist")
    ) or 0
    by_status = dict(db.execute(select(Build.status, func.count(Build.id)).where(Build.user_id == user.id).group_by(Build.status)).all())
    mc = manual_count_subq()
    recent_added = db.execute(
        select(LegoSet, CollectionEntry, Build, func.coalesce(mc.c.cnt, 0))
        .outerjoin(CollectionEntry, and_(CollectionEntry.set_id == LegoSet.id, CollectionEntry.user_id == user.id))
        .outerjoin(Build, and_(Build.set_id == LegoSet.id, Build.user_id == user.id))
        .outerjoin(mc, mc.c.set_id == LegoSet.id)
        .order_by(LegoSet.created_at.desc())
        .limit(12)
    ).all()
    return {
        "stats": {
            "total_sets": total_sets,
            "total_manuals": total_manuals,
            "sets_with_manuals": sets_with_manuals,
            "owned_sets": owned[0],
            "owned_pieces": int(owned[1] or 0),
            "completed_builds": by_status.get("completed", 0),
            "active_builds": by_status.get("building", 0),
            "wishlist": wishlist_count,
        },
        "continue_building": continue_building(db, user),
        "recently_viewed": recent(limit=12, user=user, db=db),
        "recently_added": [set_summary(s, c, b, cnt) for s, c, b, cnt in recent_added],
    }


@router.delete("/sets/{set_id}/progress", status_code=204)
def reset_progress(set_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Start a set over for the current user: reading positions of all its booklets, build
    status and build sessions. Ownership, wishlist and notes are kept."""
    _set(db, set_id)
    manual_ids = select(Manual.id).where(Manual.set_id == set_id)
    db.query(ReadingProgress).filter(ReadingProgress.user_id == user.id, ReadingProgress.manual_id.in_(manual_ids)).delete(synchronize_session=False)
    db.query(BuildSession).filter(BuildSession.user_id == user.id, BuildSession.set_id == set_id).delete(synchronize_session=False)
    b = db.scalar(select(Build).where(Build.user_id == user.id, Build.set_id == set_id))
    if b is not None:
        b.status, b.started_on, b.completed_on = "not_started", None, None
    db.flush()


# ---- simple (child-friendly) mode -----------------------------------------------------
@router.get("/simple/booklets")
def simple_booklets(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Every booklet that has a PDF, grouped by set, most recently built/read sets first.

    Activity per set = latest of: reading progress on any of its booklets, build status change,
    build session start. Sets without activity follow, ordered by name. Within a set, booklets
    keep their booklet order so "1, 2, 3" reads naturally for kids.
    """
    activity: dict[int, object] = {}

    def bump(set_id: int, ts) -> None:
        if ts is not None and (set_id not in activity or ts > activity[set_id]):
            activity[set_id] = ts

    progress: dict[int, ReadingProgress] = {}
    for p, set_id in db.execute(
        select(ReadingProgress, Manual.set_id).join(Manual, Manual.id == ReadingProgress.manual_id).where(ReadingProgress.user_id == user.id)
    ):
        progress[p.manual_id] = p
        bump(set_id, p.updated_at)
    for b in db.scalars(select(Build).where(Build.user_id == user.id, Build.status != "not_started")):
        bump(b.set_id, b.updated_at)
    for set_id, ts in db.execute(
        select(BuildSession.set_id, func.max(BuildSession.started_at)).where(BuildSession.user_id == user.id).group_by(BuildSession.set_id)
    ):
        bump(set_id, ts)

    rows = db.execute(select(Manual, LegoSet).join(LegoSet, LegoSet.id == Manual.set_id)).all()
    counts: dict[int, int] = {}
    for m, _ in rows:
        counts[m.set_id] = counts.get(m.set_id, 0) + 1

    def key(row):
        m, s = row
        ts = activity.get(s.id)
        # Active sets first (newest first), then the rest alphabetically.
        return (0 if ts else 1, -(ts.timestamp()) if ts else 0, s.name.lower(), s.id, m.booklet_number, m.id)

    out = []
    for m, s in sorted(rows, key=key):
        p = progress.get(m.id)
        # Several booklets: each gets its own picture (custom, else its first page) so they are
        # easy to tell apart. A single booklet uses its custom picture, else the set picture.
        if m.image_path or counts[s.id] > 1 or not s.image_path:
            image = manual_cover_url(m)
        else:
            image = image_src(s)
        out.append({
            "manual_id": m.id,
            "set_id": s.id,
            "set_number": s.set_number,
            "set_name": s.name,
            "image": image,
            "brand": s.brand,
            "booklet_number": m.booklet_number,
            "booklet_count": counts[s.id],
            "page": p.page if p else None,
            "page_count": m.page_count,
            "last_activity": activity[s.id].isoformat() if s.id in activity else None,
        })
    return out
