"""Structured JSON logging to stdout and /data/logs/jenga.log (rotated)."""
from __future__ import annotations

import json
import logging
import logging.handlers
from datetime import datetime, timezone

from .config import get_settings


class JsonFormatter(logging.Formatter):
    RESERVED = set(vars(logging.makeLogRecord({})).keys()) | {"message", "asctime"}

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for k, v in vars(record).items():
            if k not in self.RESERVED and not k.startswith("_"):
                try:
                    json.dumps(v)
                    payload[k] = v
                except TypeError:
                    payload[k] = str(v)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def setup_logging() -> None:
    settings = get_settings()
    settings.ensure_dirs()
    root = logging.getLogger()
    root.setLevel(settings.log_level.upper())
    for h in list(root.handlers):
        if getattr(h, "_jenga", False):
            root.removeHandler(h)
    fmt = JsonFormatter()
    stream = logging.StreamHandler()
    stream.setFormatter(fmt)
    stream._jenga = True  # type: ignore[attr-defined]
    fileh = logging.handlers.RotatingFileHandler(
        settings.logs_dir / "jenga.log", maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    fileh.setFormatter(fmt)
    fileh._jenga = True  # type: ignore[attr-defined]
    root.addHandler(stream)
    root.addHandler(fileh)
    logging.getLogger("uvicorn.access").setLevel("WARNING")
