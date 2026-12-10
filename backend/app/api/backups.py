from __future__ import annotations

import logging
import shutil

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..deps import require_admin
from ..models import User
from ..schemas import BackupScheduleIn, RestoreIn
from ..services import backups
from ..services.app_settings import get_setting, put_setting
from ..services.importer import worker

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/backups", tags=["backups"])


def _path(name: str):
    try:
        return backups.backup_path(name)
    except backups.BackupError as exc:
        raise HTTPException(400, "invalid_backup_name") from exc


@router.get("")
def list_backups(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {"backups": backups.list_backups(), "state": backups.state.to_dict(), "schedule": get_setting(db, "backup_schedule")}


@router.post("", status_code=202)
def create_backup(admin: User = Depends(require_admin)):
    if not backups.run_in_background("create", backups.create_backup, "manual"):
        raise HTTPException(409, "backup_busy")
    log.info("backup requested", extra={"by": admin.username})
    return backups.state.to_dict()


@router.get("/state")
def backup_state(_: User = Depends(require_admin)):
    return backups.state.to_dict()


@router.put("/schedule")
def put_schedule(body: BackupScheduleIn, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    cur = get_setting(db, "backup_schedule")
    cur.update(body.model_dump())
    return put_setting(db, "backup_schedule", cur)


@router.get("/{name}/download")
def download_backup(name: str, _: User = Depends(require_admin)):
    p = _path(name)
    if not p.is_file():
        raise HTTPException(404, "not_found")
    return FileResponse(p, media_type="application/zip", filename=name)


@router.delete("/{name}", status_code=204)
def delete_backup(name: str, admin: User = Depends(require_admin)):
    p = _path(name)
    if not p.is_file():
        raise HTTPException(404, "not_found")
    p.unlink()
    log.info("backup deleted", extra={"backup": name, "by": admin.username})


@router.post("/upload", status_code=201)
def upload_backup(file: UploadFile, admin: User = Depends(require_admin)):
    s = get_settings()
    stem = backups.NAME_RE.match(file.filename or "")
    name = file.filename if stem else f"jenga-backup-{backups._now_stamp()}-uploaded.zip"
    dest = s.backups_dir / name
    if dest.exists():
        raise HTTPException(409, "backup_exists")
    tmp = s.tmp_dir / f"{name}.upload"
    with tmp.open("wb") as out:
        shutil.copyfileobj(file.file, out, 1024 * 1024)
    try:
        manifest = backups.validate_backup(tmp, deep=True)
    except backups.BackupError as exc:
        tmp.unlink(missing_ok=True)
        raise HTTPException(400, {"code": "invalid_backup", "detail": str(exc)}) from exc
    tmp.replace(dest)
    log.info("backup uploaded", extra={"backup": name, "by": admin.username})
    return {"name": name, "manifest": manifest}


@router.post("/{name}/validate")
def validate(name: str, _: User = Depends(require_admin)):
    try:
        manifest = backups.validate_backup(_path(name), deep=True)
    except backups.BackupError as exc:
        return {"valid": False, "error": str(exc)}
    return {"valid": True, "manifest": manifest}


@router.post("/{name}/restore")
def restore(name: str, body: RestoreIn, admin: User = Depends(require_admin)):
    if body.confirm != "RESTORE":
        raise HTTPException(400, "confirmation_required")
    p = _path(name)
    try:
        backups.validate_backup(p, deep=True)
    except backups.BackupError as exc:
        raise HTTPException(400, {"code": "invalid_backup", "detail": str(exc)}) from exc
    if backups.state.running:
        raise HTTPException(409, "backup_busy")
    with backups.state.lock:
        backups.state.running, backups.state.action, backups.state.error = True, "restore", ""
    try:
        result = backups.restore_backup(p, worker=worker)
    except backups.BackupError as exc:
        raise HTTPException(400, {"code": "restore_failed", "detail": str(exc)}) from exc
    finally:
        backups.state.running = False
    log.info("restore completed", extra={"backup": name, "by": admin.username})
    return {"restored": name, "safety_backup": result["safety_backup"], "manifest": result["manifest"]}
