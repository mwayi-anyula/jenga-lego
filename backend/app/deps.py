"""FastAPI dependencies: current user, permissions."""
from __future__ import annotations

from datetime import timedelta

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import AuthSession, User, utcnow
from .security import SESSION_COOKIE, token_hash


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "not_authenticated")
    sess = db.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash(token)))
    now = utcnow()
    if sess is None or sess.expires_at < now:
        if sess is not None:
            db.delete(sess)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "session_expired")
    user = db.get(User, sess.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "account_disabled")
    # Sliding expiry, written at most once a minute.
    if (now - sess.last_seen_at).total_seconds() > 60:
        sess.last_seen_at = now
        sess.expires_at = now + timedelta(days=get_settings().session_days)
    request.state.user_id = user.id
    request.state.session_id = sess.id
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "admin_required")
    return user


def has_permission(user: User, perm: str) -> bool:
    if user.role == "admin":
        return True
    if user.role == "child":
        return False
    return bool(getattr(user, f"can_{perm}", False))


def require_permission(perm: str):
    def dep(user: User = Depends(get_current_user)) -> User:
        if not has_permission(user, perm):
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"permission_required:{perm}")
        return user

    return dep
