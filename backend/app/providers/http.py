"""Polite HTTP client shared by providers: rate limited, host-restricted, redirect-checked."""
from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from urllib.parse import urljoin, urlparse

import httpx

from ..config import get_settings

_lock = threading.Lock()
_last_request: dict[str, float] = {}


def _throttle(host: str) -> None:
    interval = get_settings().provider_min_interval_seconds
    with _lock:
        now = time.monotonic()
        wait = _last_request.get(host, 0) + interval - now
        _last_request[host] = max(now, _last_request.get(host, 0) + interval)
    if wait > 0:
        time.sleep(wait)


def _client(timeout: float | None = None) -> httpx.Client:
    s = get_settings()
    return httpx.Client(
        timeout=httpx.Timeout(timeout or s.download_timeout_seconds, connect=20),
        headers={
            "User-Agent": s.user_agent,
            "Accept-Language": "en,de;q=0.8",
        },
        follow_redirects=False,
    )


class BlockedUrlError(ValueError):
    pass


@contextmanager
def open_stream(url: str, allowed: Callable[[str], bool], accept: str = "*/*", timeout: float | None = None) -> Iterator[httpx.Response]:
    """Open a streaming GET, following up to 5 redirects that must all stay on allowed hosts."""
    current = url
    with _client(timeout) as client:
        for _ in range(6):
            if not allowed(current):
                raise BlockedUrlError(f"URL not allowed for this provider: {current}")
            _throttle(urlparse(current).hostname or "")
            req = client.build_request("GET", current, headers={"Accept": accept})
            resp = client.send(req, stream=True)
            if resp.is_redirect:
                location = resp.headers.get("location", "")
                resp.close()
                current = urljoin(current, location)
                continue
            try:
                yield resp
            finally:
                resp.close()
            return
        raise httpx.TooManyRedirects("Too many redirects", request=None)


def get_text(url: str, allowed: Callable[[str], bool], timeout: float = 25) -> tuple[int, str]:
    """Fetch a web page. Uses a short timeout: pages should never block the UI for minutes."""
    with open_stream(url, allowed, accept="text/html,application/xhtml+xml,application/json", timeout=timeout) as resp:
        resp.read()
        return resp.status_code, resp.text
