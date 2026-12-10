from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import AppSetting

DEFAULTS: dict[str, dict] = {
    "backup_schedule": {"enabled": False, "interval_hours": 24, "keep": 7, "last_run": None},
}


def get_setting(db: Session, key: str) -> dict:
    row = db.get(AppSetting, key)
    value = dict(DEFAULTS.get(key, {}))
    if row and isinstance(row.value, dict):
        value.update(row.value)
    return value


def put_setting(db: Session, key: str, value: dict) -> dict:
    row = db.get(AppSetting, key)
    if row is None:
        row = AppSetting(key=key, value=value)
        db.add(row)
    else:
        row.value = dict(value)
    db.flush()
    return value
