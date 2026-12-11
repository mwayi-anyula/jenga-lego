"""Backups: create, validate, restore, schedule.

A backup is a ZIP with:
  manifest.json            format/version info, counts, checksums
  database/jenga.db        consistent SQLite snapshot (sqlite3 backup API)
  manuals/...              all PDFs
  images/...               all images
  config/settings.json     application settings (backup schedule etc.; no secrets)
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import shutil
import sqlite3
import threading
import time
import uuid
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select

from ..config import get_settings
from ..db import dispose_engine, session_factory
from ..models import AppSetting
from .app_settings import get_setting, put_setting

log = logging.getLogger(__name__)

APP_ID = "jenga-lego"
FORMAT_VERSION = 1
NAME_RE = re.compile(r"^jenga-backup-[A-Za-z0-9_.-]+\.zip$")
REQUIRED_TABLES = {"users", "sets", "manuals", "collection", "builds", "reading_progress", "alembic_version"}


class BackupError(Exception):
    pass


@dataclass
class BackupState:
    running: bool = False
    action: str = ""
    started_at: str | None = None
    error: str = ""
    last_name: str | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)

    def to_dict(self) -> dict:
        return {"running": self.running, "action": self.action, "started_at": self.started_at, "error": self.error, "last_name": self.last_name}


state = BackupState()


def _now_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def backup_path(name: str) -> Path:
    if not NAME_RE.match(name or "") or "/" in name or ".." in name:
        raise BackupError("Invalid backup name")
    return get_settings().backups_dir / name


def list_backups() -> list[dict]:
    s = get_settings()
    out = []
    for p in sorted(s.backups_dir.glob("jenga-backup-*.zip"), key=lambda p: p.stat().st_mtime, reverse=True):
        info = {"name": p.name, "size": p.stat().st_size, "created_at": datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat(), "kind": "manual", "counts": {}}
        try:
            with zipfile.ZipFile(p) as zf:
                m = json.loads(zf.read("manifest.json"))
                info.update(kind=m.get("kind", "manual"), counts=m.get("counts", {}), created_at=m.get("created_at", info["created_at"]))
        except Exception:  # noqa: BLE001
            info["kind"] = "invalid"
        out.append(info)
    return out


def _snapshot_db(dest: Path) -> None:
    s = get_settings()
    src = sqlite3.connect(str(s.database_path))
    try:
        dst = sqlite3.connect(str(dest))
        with dst:
            src.backup(dst)
        dst.close()
    finally:
        src.close()


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def create_backup(kind: str = "manual") -> str:
    s = get_settings()
    s.backups_dir.mkdir(parents=True, exist_ok=True)
    name = f"jenga-backup-{_now_stamp()}-{kind}.zip"
    final = s.backups_dir / name
    if final.exists():
        name = f"jenga-backup-{_now_stamp()}-{kind}-{uuid.uuid4().hex[:4]}.zip"
        final = s.backups_dir / name
    work = s.tmp_dir / f"backup-{uuid.uuid4().hex}"
    work.mkdir(parents=True)
    tmp_zip = s.tmp_dir / f"{name}.part"
    try:
        db_copy = work / "jenga.db"
        _snapshot_db(db_copy)
        with session_factory()() as db:
            settings_dump = {row.key: row.value for row in db.scalars(select(AppSetting)).all()}
        conn = sqlite3.connect(str(db_copy))
        try:
            counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("users", "sets", "manuals")}  # noqa: S608
            revision = conn.execute("SELECT version_num FROM alembic_version").fetchone()[0]
        finally:
            conn.close()
        files = 0
        with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
            zf.write(db_copy, "database/jenga.db")
            for folder in ("manuals", "images"):
                root = s.data_dir / folder
                for p in sorted(root.rglob("*")):
                    # images/thumbs holds rendered first pages: rebuilt on demand, not worth backing up.
                    if p.is_file() and not p.name.endswith((".tmp", ".part")) and not (folder == "images" and p.relative_to(root).parts[0] == "thumbs"):
                        arc = f"{folder}/{p.relative_to(root).as_posix()}"
                        zf.write(p, arc, compress_type=zipfile.ZIP_STORED if p.suffix.lower() in (".pdf", ".jpg", ".png", ".webp", ".gif") else zipfile.ZIP_DEFLATED)
                        files += 1
            zf.writestr("config/settings.json", json.dumps(settings_dump, indent=2, default=str))
            manifest = {
                "app": APP_ID,
                "format": FORMAT_VERSION,
                "kind": kind,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "schema_revision": revision,
                "database_sha256": _sha256(db_copy),
                "counts": {**counts, "files": files},
            }
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))
        tmp_zip.replace(final)
        log.info("backup created", extra={"backup": name, "kind": kind, "files": files})
        return name
    finally:
        shutil.rmtree(work, ignore_errors=True)
        tmp_zip.unlink(missing_ok=True)


def _safe_member(name: str) -> bool:
    if name.startswith(("/", "\\")) or ".." in Path(name).parts or ":" in name.split("/")[0]:
        return False
    return name == "manifest.json" or name.split("/")[0] in ("database", "manuals", "images", "config")


def validate_backup(path: Path, deep: bool = True) -> dict:
    """Validate a backup archive. Returns the manifest; raises BackupError with a reason."""
    if not path.is_file():
        raise BackupError("Backup file not found")
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise BackupError("Not a valid ZIP archive") from exc
    with zf:
        names = zf.namelist()
        bad = [n for n in names if not _safe_member(n)]
        if bad:
            raise BackupError(f"Archive contains unsafe or unexpected paths: {bad[:3]}")
        if "manifest.json" not in names:
            raise BackupError("manifest.json missing")
        try:
            manifest = json.loads(zf.read("manifest.json"))
        except Exception as exc:  # noqa: BLE001
            raise BackupError("manifest.json is not valid JSON") from exc
        if manifest.get("app") != APP_ID:
            raise BackupError("This is not a Jenga Lego backup")
        if int(manifest.get("format", 0)) > FORMAT_VERSION:
            raise BackupError("Backup was made by a newer version of Jenga Lego")
        if "database/jenga.db" not in names:
            raise BackupError("Database missing from backup")
        if deep:
            broken = zf.testzip()
            if broken:
                raise BackupError(f"Corrupted file in archive: {broken}")
            s = get_settings()
            s.tmp_dir.mkdir(parents=True, exist_ok=True)
            tmp_db = s.tmp_dir / f"validate-{uuid.uuid4().hex}.db"
            try:
                with zf.open("database/jenga.db") as src, tmp_db.open("wb") as out:
                    shutil.copyfileobj(src, out)
                if manifest.get("database_sha256") and _sha256(tmp_db) != manifest["database_sha256"]:
                    raise BackupError("Database checksum mismatch")
                conn = sqlite3.connect(str(tmp_db))
                try:
                    if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise BackupError("Database integrity check failed")
                    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                    missing = REQUIRED_TABLES - tables
                    if missing:
                        raise BackupError(f"Database is missing tables: {sorted(missing)}")
                    manual_paths = [r[0] for r in conn.execute("SELECT file_path FROM manuals")]
                except sqlite3.DatabaseError as exc:
                    raise BackupError(f"Database is not readable: {exc}") from exc
                finally:
                    conn.close()
                name_set = set(names)
                missing_files = [p for p in manual_paths if f"manuals/{p}" not in name_set]
                if missing_files:
                    raise BackupError(f"{len(missing_files)} manual file(s) referenced by the database are missing")
            finally:
                tmp_db.unlink(missing_ok=True)
        return manifest


def restore_backup(path: Path, worker=None) -> dict:
    """Replace the database, manuals and images with the backup's content.

    A safety backup of the current state is created first. Afterwards migrations run so
    older backups are upgraded to the current schema.
    """
    from ..migrations import run_migrations

    manifest = validate_backup(path, deep=True)
    s = get_settings()
    safety = create_backup("pre-restore")
    stage = s.tmp_dir / f"restore-{uuid.uuid4().hex}"
    old = s.tmp_dir / f"old-{uuid.uuid4().hex}"
    stage.mkdir(parents=True)
    old.mkdir(parents=True)
    if worker is not None:
        worker.pause()
    try:
        with zipfile.ZipFile(path) as zf:
            for member in zf.infolist():
                if member.is_dir() or member.filename in ("manifest.json",) or member.filename.startswith("config/"):
                    continue
                target = (stage / member.filename).resolve()
                if stage.resolve() not in target.parents:
                    raise BackupError("Unsafe path in archive")
                target.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member) as src, target.open("wb") as out:
                    shutil.copyfileobj(src, out)
        (stage / "manuals").mkdir(exist_ok=True)
        (stage / "images").mkdir(exist_ok=True)
        dispose_engine()
        db_dir = s.database_dir
        # Move current state aside.
        for fname in ("jenga.db", "jenga.db-wal", "jenga.db-shm"):
            p = db_dir / fname
            if p.exists():
                (old / "database").mkdir(exist_ok=True)
                shutil.move(str(p), str(old / "database" / fname))
        for folder in ("manuals", "images"):
            cur = s.data_dir / folder
            if cur.exists():
                shutil.move(str(cur), str(old / folder))
        try:
            db_dir.mkdir(parents=True, exist_ok=True)
            shutil.move(str(stage / "database" / "jenga.db"), str(db_dir / "jenga.db"))
            shutil.move(str(stage / "manuals"), str(s.data_dir / "manuals"))
            shutil.move(str(stage / "images"), str(s.data_dir / "images"))
            run_migrations()
        except Exception:
            log.exception("restore failed, rolling back")
            dispose_engine()
            for fname in ("jenga.db", "jenga.db-wal", "jenga.db-shm"):
                (db_dir / fname).unlink(missing_ok=True)
                if (old / "database" / fname).exists():
                    shutil.move(str(old / "database" / fname), str(db_dir / fname))
            for folder in ("manuals", "images"):
                shutil.rmtree(s.data_dir / folder, ignore_errors=True)
                if (old / folder).exists():
                    shutil.move(str(old / folder), str(s.data_dir / folder))
            raise
        log.info("backup restored", extra={"backup": path.name, "safety_backup": safety})
        return {"manifest": manifest, "safety_backup": safety}
    finally:
        shutil.rmtree(stage, ignore_errors=True)
        shutil.rmtree(old, ignore_errors=True)
        if worker is not None:
            worker.resume()


def run_in_background(action: str, fn, *args) -> bool:
    """Run a backup/restore action in a thread; returns False when one is already running."""
    with state.lock:
        if state.running:
            return False
        state.running, state.action, state.error = True, action, ""
        state.started_at = datetime.now(timezone.utc).isoformat()

    def target():
        try:
            result = fn(*args)
            state.last_name = result if isinstance(result, str) else state.last_name
        except Exception as exc:  # noqa: BLE001
            log.exception("backup action failed", extra={"action": action})
            state.error = str(exc)
        finally:
            state.running = False

    threading.Thread(target=target, daemon=True, name=f"backup-{action}").start()
    return True


def prune_scheduled(keep: int) -> None:
    s = get_settings()
    scheduled = sorted(s.backups_dir.glob("jenga-backup-*-scheduled*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in scheduled[max(keep, 1):]:
        p.unlink(missing_ok=True)


class BackupScheduler:
    def __init__(self) -> None:
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="backup-scheduler")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def tick(self) -> bool:
        with session_factory()() as db:
            sched = get_setting(db, "backup_schedule")
        if not sched.get("enabled"):
            return False
        last = sched.get("last_run")
        now = datetime.now(timezone.utc)
        if last:
            try:
                if now - datetime.fromisoformat(last) < timedelta(hours=float(sched.get("interval_hours", 24))):
                    return False
            except ValueError:
                pass
        if state.running:
            return False
        with state.lock:
            state.running, state.action = True, "scheduled"
        try:
            name = create_backup("scheduled")
            prune_scheduled(int(sched.get("keep", 7)))
            with session_factory()() as db:
                cur = get_setting(db, "backup_schedule")
                cur["last_run"] = now.isoformat()
                put_setting(db, "backup_schedule", cur)
                db.commit()
            state.last_name = name
            return True
        except Exception as exc:  # noqa: BLE001
            log.exception("scheduled backup failed")
            state.error = str(exc)
            return False
        finally:
            state.running = False

    def _run(self) -> None:
        while not self._stop.wait(60):
            try:
                self.tick()
            except Exception:  # noqa: BLE001
                log.exception("scheduler tick failed")
            time.sleep(0)


scheduler = BackupScheduler()
