from __future__ import annotations

import logging
from datetime import timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import get_current_user, has_permission
from ..models import AuthSession, User, utcnow
from ..schemas import LoginIn, MeOut, PasswordChangeIn, ProfileIn, SetupIn
from ..security import (
    SESSION_COOKIE,
    LoginRateLimiter,
    dummy_verify,
    hash_password,
    needs_rehash,
    new_session_token,
    token_hash,
    verify_password,
)

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])

_settings = get_settings()
limiter = LoginRateLimiter(_settings.login_max_attempts, _settings.login_window_seconds)


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def me_out(user: User) -> MeOut:
    from ..schemas import UserOut

    data = UserOut.model_validate(user, from_attributes=True).model_dump()
    perms = {p: has_permission(user, p) for p in ("import", "upload", "edit_catalog")}
    perms["admin"] = user.role == "admin"
    return MeOut(**data, permissions=perms)


def start_session(db: Session, user: User, request: Request, response: Response) -> None:
    s = get_settings()
    token = new_session_token()
    now = utcnow()
    db.add(
        AuthSession(
            token_hash=token_hash(token),
            user_id=user.id,
            created_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(days=s.session_days),
            ip=client_ip(request)[:64],
            user_agent=(request.headers.get("user-agent") or "")[:255],
        )
    )
    user.last_login_at = now
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=s.session_days * 86400,
        httponly=True,
        samesite="lax",
        secure=s.secure_cookies,
        path="/",
    )


@router.get("/setup-status")
def setup_status(db: Session = Depends(get_db)) -> dict:
    return {"needs_setup": (db.scalar(select(func.count(User.id))) or 0) == 0}


@router.get("/profiles")
def profiles(db: Session = Depends(get_db)) -> list[dict]:
    """Active accounts without a password, shown as one-tap sign-in tiles on the login page.

    Only accounts that need no password are listed, so nothing is revealed that a blank
    password would not already open.
    """
    users = db.scalars(select(User).where(User.is_active.is_(True), User.password_hash == "").order_by(User.display_name, User.username))
    return [{"username": u.username, "display_name": u.display_name or u.username, "ui_mode": u.ui_mode, "avatar": u.avatar} for u in users]


@router.post("/setup", response_model=MeOut, status_code=201)
def setup(body: SetupIn, request: Request, response: Response, db: Session = Depends(get_db)):
    if (db.scalar(select(func.count(User.id))) or 0) > 0:
        raise HTTPException(status.HTTP_409_CONFLICT, "already_set_up")
    user = User(
        username=body.username,
        display_name=body.display_name or body.username,
        password_hash=hash_password(body.password),
        role="admin",
        can_import=True,
        can_upload=True,
        can_edit_catalog=True,
        language=body.language,
    )
    db.add(user)
    db.flush()
    start_session(db, user, request, response)
    log.info("initial admin created", extra={"user": user.username})
    return me_out(user)


@router.post("/login", response_model=MeOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    ip_key, user_key = f"ip:{client_ip(request)}", f"user:{body.username.lower()}"
    wait = limiter.retry_after(ip_key, user_key)
    if wait:
        log.warning("login rate limited", extra={"ip": client_ip(request), "user": body.username})
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too_many_attempts", headers={"Retry-After": str(wait)})
    user = db.scalar(select(User).where(func.lower(User.username) == body.username.lower()))
    if user is None:
        dummy_verify()
        ok = False
    else:
        ok = verify_password(user.password_hash, body.password)
    if not ok or user is None or not user.is_active:
        limiter.record_failure(ip_key, user_key)
        log.info("login failed", extra={"ip": client_ip(request), "user": body.username})
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid_credentials" if not ok or user is None else "account_disabled")
    limiter.reset(user_key)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    start_session(db, user, request, response)
    log.info("login ok", extra={"user": user.username})
    return me_out(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        sess = db.scalar(select(AuthSession).where(AuthSession.token_hash == token_hash(token)))
        if sess:
            db.delete(sess)
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.status_code = 204
    return response


@router.get("/me", response_model=MeOut)
def me(user: User = Depends(get_current_user)):
    return me_out(user)


@router.patch("/me", response_model=MeOut)
def update_me(body: ProfileIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.display_name is not None:
        user.display_name = body.display_name
    if "language" in body.model_fields_set:
        user.language = body.language
    if body.theme is not None:
        user.theme = body.theme
    if body.ui_mode is not None and body.ui_mode != user.ui_mode:
        # Children cannot leave the simple interface on their own; an admin sets it for them.
        if user.role == "child":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "ui_mode_locked")
        user.ui_mode = body.ui_mode
    db.flush()
    return me_out(user)


@router.post("/change-password", status_code=204)
def change_password(body: PasswordChangeIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Accounts without a password accept an empty current password; an empty new password
    # removes the password (passwords are optional).
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "wrong_password")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    # End all other sessions.
    current = getattr(request.state, "session_id", None)
    for s in list(user.sessions):
        if s.id != current:
            db.delete(s)
    return Response(status_code=204)


# ---- profile pictures -----------------------------------------------------------------
avatars = APIRouter(prefix="/api", tags=["auth"])


async def save_avatar_upload(user: User, file: UploadFile) -> None:
    from ..services.pictures import InvalidPictureError, store_avatar

    data = await file.read(16 * 1024 * 1024)
    try:
        await run_in_threadpool(store_avatar, user, data)
    except InvalidPictureError as exc:
        raise HTTPException(400, {"code": "invalid_image", "detail": str(exc)}) from exc


@router.post("/me/avatar", response_model=MeOut)
async def upload_my_avatar(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    await save_avatar_upload(user, file)
    db.flush()
    return me_out(user)


@router.delete("/me/avatar", response_model=MeOut)
def delete_my_avatar(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from ..services.pictures import remove_avatar

    remove_avatar(user)
    db.flush()
    return me_out(user)


@avatars.get("/avatars/{user_id}")
def get_avatar(user_id: int, request: Request, db: Session = Depends(get_db)):
    """Signed-in users see every profile picture. Without a session only the pictures of
    passwordless accounts are served, because those appear as tiles on the sign-in page."""
    from ..services.pictures import avatar_path

    u = db.get(User, user_id)
    if u is None or not u.avatar_path:
        raise HTTPException(404, "not_found")
    try:
        get_current_user(request, db)
    except HTTPException:
        if u.password_hash or not u.is_active:
            raise HTTPException(404, "not_found") from None
    p = avatar_path(u)
    if p is None:
        raise HTTPException(404, "not_found")
    return FileResponse(p, headers={"Cache-Control": "private, max-age=604800", "X-Content-Type-Options": "nosniff"})
