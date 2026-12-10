from __future__ import annotations

from datetime import timedelta

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import ProviderCache, utcnow


def cache_get(db: Session, key: str) -> dict | None:
    row = db.get(ProviderCache, key)
    if row and utcnow() - row.fetched_at < timedelta(hours=get_settings().provider_cache_hours):
        return row.payload
    return None


def cache_put(db: Session, key: str, payload: dict) -> None:
    row = db.get(ProviderCache, key)
    if row is None:
        db.add(ProviderCache(key=key, payload=payload, fetched_at=utcnow()))
    else:
        row.payload, row.fetched_at = payload, utcnow()
    db.flush()


def set_key(provider: str, locale: str, number: str) -> str:
    return f"{provider}:set:{locale}:{number}"
