from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import require_admin
from ..models import AuthSession, User
from ..schemas import PasswordResetIn, UserCreateIn, UserOut, UserUpdateIn
from ..security import hash_password

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/users", tags=["users"])

ROLE_DEFAULTS = {
    "admin": dict(can_import=True, can_upload=True, can_edit_catalog=True),
    "standard": dict(can_import=True, can_upload=True, can_edit_catalog=False),
    "child": dict(can_import=False, can_upload=False, can_edit_catalog=False),
}


def _active_admins(db: Session, exclude: int | None = None) -> int:
    q = select(func.count(User.id)).where(User.role == "admin", User.is_active.is_(True))
    if exclude is not None:
        q = q.where(User.id != exclude)
    return db.scalar(q) or 0


@router.get("", response_model=list[UserOut])
def list_users(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    return db.scalars(select(User).order_by(User.username)).all()


@router.post("", response_model=UserOut, status_code=201)
def create_user(body: UserCreateIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(User).where(func.lower(User.username) == body.username.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "username_taken")
    perms = dict(ROLE_DEFAULTS[body.role])
    for k in perms:
        v = getattr(body, k)
        if v is not None and body.role == "standard":
            perms[k] = v
    user = User(
        username=body.username,
        display_name=body.display_name or body.username,
        password_hash=hash_password(body.password),
        role=body.role,
        ui_mode=body.ui_mode or ("simple" if body.role == "child" else "full"),
        language=body.language,
        **perms,
    )
    db.add(user)
    db.flush()
    log.info("user created", extra={"by": admin.username, "user": user.username, "role": user.role})
    return user


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdateIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "user_not_found")
    demoting = (body.role is not None and body.role != "admin") or body.is_active is False
    if user.role == "admin" and demoting and _active_admins(db, exclude=user.id) == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "last_admin")
    if body.display_name is not None:
        user.display_name = body.display_name
    if body.ui_mode is not None:
        user.ui_mode = body.ui_mode
    if body.role is not None and body.role != user.role:
        user.role = body.role
        for k, v in ROLE_DEFAULTS[body.role].items():
            setattr(user, k, v)
    for k in ("can_import", "can_upload", "can_edit_catalog"):
        v = getattr(body, k)
        if v is not None and user.role == "standard":
            setattr(user, k, v)
    if body.is_active is not None:
        user.is_active = body.is_active
        if not body.is_active:
            for s in list(user.sessions):
                db.delete(s)
    db.flush()
    log.info("user updated", extra={"by": admin.username, "user": user.username})
    return user


@router.post("/{user_id}/reset-password", status_code=204)
def reset_password(user_id: int, body: PasswordResetIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "user_not_found")
    user.password_hash = hash_password(body.new_password)
    # Clearing a password (empty) makes it a passwordless account: nothing to change.
    user.must_change_password = body.must_change and bool(body.new_password) and user.id != admin.id
    if user.id != admin.id:
        db.query(AuthSession).filter(AuthSession.user_id == user.id).delete()
    log.info("password reset", extra={"by": admin.username, "user": user.username})
    return Response(status_code=204)


@router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "user_not_found")
    if user.id == admin.id:
        raise HTTPException(status.HTTP_409_CONFLICT, "cannot_delete_self")
    if user.role == "admin" and _active_admins(db, exclude=user.id) == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "last_admin")
    from ..services.pictures import remove_avatar

    remove_avatar(user)
    db.delete(user)
    log.info("user deleted", extra={"by": admin.username, "user": user.username})
    return Response(status_code=204)


@router.post("/{user_id}/avatar", response_model=UserOut)
async def upload_avatar(user_id: int, file: UploadFile = File(...), admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    from .auth import save_avatar_upload

    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "user_not_found")
    await save_avatar_upload(user, file)
    db.flush()
    return user


@router.delete("/{user_id}/avatar", response_model=UserOut)
def delete_avatar(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    from ..services.pictures import remove_avatar

    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "user_not_found")
    remove_avatar(user)
    db.flush()
    return user
