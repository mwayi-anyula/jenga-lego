"""Password hashing (Argon2id), session tokens and login rate limiting."""
from __future__ import annotations

import hashlib
import secrets
import threading
import time
from collections import defaultdict, deque

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from argon2.low_level import Type

_hasher = PasswordHasher(time_cost=3, memory_cost=64 * 1024, parallelism=2, type=Type.ID)

SESSION_COOKIE = "jenga_session"
MIN_PASSWORD_LENGTH = 8


def hash_password(password: str) -> str:
    """Argon2id hash, or "" for an account without a password (passwords are optional)."""
    return _hasher.hash(password) if password else ""


def has_password(password_hash: str) -> bool:
    return bool(password_hash)


def verify_password(password_hash: str, password: str) -> bool:
    if not password_hash:
        return password == ""
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    if not password_hash:
        return False
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


# A precomputed hash so failed logins for unknown users take as long as for known ones.
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))


def dummy_verify() -> None:
    verify_password(_DUMMY_HASH, "not-the-password")


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class LoginRateLimiter:
    """Sliding-window limiter keyed by client IP and by username."""

    def __init__(self, max_attempts: int, window_seconds: int):
        self.max_attempts = max_attempts
        self.window = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        q = self._failures[key]
        while q and now - q[0] > self.window:
            q.popleft()
        return q

    def retry_after(self, *keys: str) -> int:
        now = time.monotonic()
        with self._lock:
            worst = 0
            for key in keys:
                q = self._prune(key, now)
                if len(q) >= self.max_attempts:
                    worst = max(worst, int(self.window - (now - q[0])) + 1)
            return worst

    def record_failure(self, *keys: str) -> None:
        now = time.monotonic()
        with self._lock:
            for key in keys:
                self._prune(key, now).append(now)

    def reset(self, *keys: str) -> None:
        with self._lock:
            for key in keys:
                self._failures.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._failures.clear()
