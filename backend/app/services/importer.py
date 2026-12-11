"""Background download worker for discover/import jobs (progress, retries, cancellation)."""
from __future__ import annotations

import logging
import queue
import threading
import time

import httpx
from sqlalchemy import select

from ..config import get_settings
from ..db import session_factory
from ..models import ImportItem, ImportJob, LegoSet, Manual, utcnow
from ..providers.base import ProviderError, get_provider
from ..providers.http import BlockedUrlError, open_stream
from ..storage import InvalidPdfError, remove_quietly
from .catalog import apply_categories, queue_items, upsert_set
from .provider_cache import cache_get, cache_put, set_key
from .images import InvalidImageError, MAX_IMAGE_BYTES, store_set_image
from .manuals import DuplicateManualError, ingest_pdf, new_tmp_path

log = logging.getLogger(__name__)


class PermanentError(Exception):
    pass


class Cancelled(Exception):
    pass


class ImportWorker:
    def __init__(self) -> None:
        self._queue: queue.Queue[int | None] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._paused = threading.Event()
        self._idle = threading.Event()
        self._idle.set()

    # -- lifecycle -----------------------------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="import-worker", daemon=True)
        self._thread.start()
        self.requeue_pending()

    def stop(self) -> None:
        if self._thread and self._thread.is_alive():
            self._queue.put(None)
            self._thread.join(timeout=10)
        self._thread = None

    def pause(self, timeout: float = 120) -> None:
        """Stop picking up new jobs and wait for the current one (used during restore)."""
        self._paused.set()
        self._idle.wait(timeout)

    def resume(self) -> None:
        self._paused.clear()
        self.requeue_pending()

    def enqueue(self, job_id: int) -> None:
        self._queue.put(job_id)

    def requeue_pending(self) -> None:
        with session_factory()() as db:
            ids = db.scalars(select(ImportJob.id).where(ImportJob.status.in_(("queued", "running")))).all()
        for jid in ids:
            self._queue.put(jid)

    def wait_idle(self, timeout: float = 30) -> bool:
        """Test helper: wait until the queue is drained."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._queue.empty() and self._idle.is_set():
                return True
            time.sleep(0.05)
        return False

    # -- processing ----------------------------------------------------------------
    def _run(self) -> None:
        while True:
            job_id = self._queue.get()
            if job_id is None:
                return
            while self._paused.is_set():
                time.sleep(0.5)
            self._idle.clear()
            try:
                self.process_job(job_id)
            except Exception:  # noqa: BLE001
                log.exception("import job crashed", extra={"job_id": job_id})
            finally:
                self._idle.set()

    def _resolve(self, job_id: int) -> bool:
        """Bulk jobs: look the set up at the provider, add it to the catalog and queue its booklets."""
        Session = session_factory()
        with Session() as db:
            job = db.get(ImportJob, job_id)
            provider = get_provider(job.provider)
            key = set_key(provider.name, job.locale, job.set_number)
            info = cache_get(db, key)
            number, locale = job.set_number, job.locale
        if info is None:
            try:
                found = provider.get_set(number, locale)
            except ProviderError as exc:
                self._fail_job(job_id, str(exc))
                return False
            if found is None:
                self._fail_job(job_id, f"Set {number} was not found on {provider.label}")
                return False
            info = found.to_dict()
        with Session() as db:
            cache_put(db, key, info)
            job = db.get(ImportJob, job_id)
            if job.status == "cancelled":
                db.commit()
                return False
            lego_set = upsert_set(db, number, provider.name, locale, info)
            job.set_id = lego_set.id
            opts = job.options or {}
            if opts.get("mark_owned"):
                from .catalog import mark_owned

                mark_owned(db, job.user_id, lego_set.id)
            booklets = [b for b in info.get("booklets", []) if opts.get("include_additional", True) or not b.get("additional")]
            queue_items(db, job, lego_set, booklets, bool(opts.get("include_image", True)), provider.is_allowed_download)
            if not booklets:
                job.error = f"{provider.label} lists no downloadable booklets for this set"
            job.resolve = False
            db.commit()
        return True

    def _fail_job(self, job_id: int, error: str) -> None:
        with session_factory()() as db:
            job = db.get(ImportJob, job_id)
            if job:
                job.status, job.error, job.finished_at = "failed", error[:4000], utcnow()
                db.commit()

    def process_job(self, job_id: int) -> None:
        Session = session_factory()
        with Session() as db:
            job = db.get(ImportJob, job_id)
            if job is None or job.status not in ("queued", "running"):
                return
            job.status = "running"
            needs_resolve = job.resolve
            db.commit()
        if needs_resolve and not self._resolve(job_id):
            return
        with Session() as db:
            job = db.get(ImportJob, job_id)
            if job.status == "cancelled":
                return
            item_ids = [i.id for i in job.items if i.status in ("queued", "downloading")]
            provider = get_provider(job.provider)

        for item_id in item_ids:
            self._process_item(item_id, provider)

        with Session() as db:
            job = db.get(ImportJob, job_id)
            if job is None:
                return
            if job.status != "cancelled":
                states = [i.status for i in job.items if i.kind == "manual"] or ["done"]
                ok = sum(s in ("done", "duplicate") for s in states)
                if ok == len(states):
                    job.status = "completed"
                elif ok == 0 and all(s in ("failed", "cancelled") for s in states):
                    job.status = "failed"
                else:
                    job.status = "partial"
                errors = [f"{i.name}: {i.error}" for i in job.items if i.status == "failed" and i.error]
                if errors:
                    job.error = "\n".join(errors)[:4000]
            job.finished_at = utcnow()
            db.commit()
            log.info("import job finished", extra={"job_id": job_id, "status": job.status})
            set_id, locale, provider_name = job.set_id, job.locale, job.provider
        self._add_categories(set_id, locale, provider_name)

    def _add_categories(self, set_id: int | None, locale: str, provider_name: str) -> None:
        """After the downloads: best-effort lookup of LEGO shop categories for sets that have none."""
        from ..models import SetCategory

        if not set_id:
            return
        provider = get_provider(provider_name)
        if not hasattr(provider, "get_categories"):
            return
        with session_factory()() as db:
            lego_set = db.get(LegoSet, set_id)
            if lego_set is None or db.scalar(select(SetCategory.id).where(SetCategory.set_id == set_id).limit(1)):
                return
            number, known_url = lego_set.set_number, (lego_set.extra or {}).get("product_url")
        try:
            product_url, cats = provider.get_categories(number, locale, known_url)
        except Exception as exc:  # noqa: BLE001 - categories are optional
            log.info("could not read LEGO categories", extra={"set": number, "error": str(exc)})
            return
        with session_factory()() as db:
            lego_set = db.get(LegoSet, set_id)
            if lego_set is None:
                return
            if cats:
                apply_categories(db, lego_set, cats)
            if product_url:
                lego_set.extra = {**(lego_set.extra or {}), "product_url": product_url}
            db.commit()

    def _job_cancelled(self, db, job_id: int) -> bool:
        db.expire_all()
        job = db.get(ImportJob, job_id)
        return job is None or job.status == "cancelled"

    def _process_item(self, item_id: int, provider) -> None:
        s = get_settings()
        Session = session_factory()
        with Session() as db:
            item = db.get(ImportItem, item_id)
            if item is None:
                return
            job = item.job
            if job.status == "cancelled":
                item.status = "cancelled"
                db.commit()
                return
            lego_set = db.get(LegoSet, job.set_id) if job.set_id else None
            if lego_set is None:
                item.status, item.error = "failed", "Set no longer exists"
                db.commit()
                return
            if item.kind == "manual":
                existing = db.scalar(select(Manual).where(Manual.source_url == item.url))
                if existing is not None:
                    item.status, item.manual_id, item.error = "duplicate", existing.id, "Already in library"
                    db.commit()
                    return
            attempts_left = max(1, s.download_retries) - item.attempts
            if attempts_left <= 0:
                attempts_left = 1
            url, kind, job_id = item.url, item.kind, job.id

        delay = 2.0
        for attempt in range(attempts_left):
            tmp = new_tmp_path()
            try:
                with Session() as db:
                    item = db.get(ImportItem, item_id)
                    item.status, item.attempts, item.error, item.bytes_done = "downloading", item.attempts + 1, "", 0
                    db.commit()
                self._download(url, tmp, provider, item_id, job_id, max_bytes=MAX_IMAGE_BYTES if kind == "image" else None)
                with Session() as db:
                    item = db.get(ImportItem, item_id)
                    lego_set = db.get(LegoSet, item.job.set_id)
                    if kind == "image":
                        store_set_image(lego_set, tmp.read_bytes())
                        remove_quietly(tmp)
                        item.status = "done"
                    else:
                        try:
                            manual = ingest_pdf(
                                db,
                                tmp,
                                lego_set,
                                name=item.name,
                                booklet_number=item.booklet_number,
                                language=item.language,
                                source_url=url,
                                original_filename=url.rsplit("/", 1)[-1],
                                user_id=item.job.user_id,
                            )
                            item.status, item.manual_id = "done", manual.id
                        except DuplicateManualError as dup:
                            item.status, item.manual_id, item.error = "duplicate", dup.existing.id, "Identical PDF already in library"
                    db.commit()
                return
            except Cancelled:
                remove_quietly(tmp)
                self._mark(item_id, "cancelled", "Cancelled")
                return
            except (PermanentError, BlockedUrlError, InvalidPdfError, InvalidImageError) as exc:
                remove_quietly(tmp)
                self._mark(item_id, "failed", str(exc))
                return
            except (httpx.HTTPError, OSError, RetryableError) as exc:
                remove_quietly(tmp)
                msg = f"{exc.__class__.__name__}: {exc}"
                log.warning("download attempt failed", extra={"item_id": item_id, "attempt": attempt + 1, "error": msg})
                if attempt + 1 >= attempts_left:
                    self._mark(item_id, "failed", f"Failed after {attempt + 1} attempt(s): {msg}")
                    return
                self._mark(item_id, "queued", f"Retrying: {msg}")
                time.sleep(delay)
                delay *= 2

    def _mark(self, item_id: int, status: str, error: str) -> None:
        with session_factory()() as db:
            item = db.get(ImportItem, item_id)
            if item:
                item.status, item.error = status, error[:2000]
                db.commit()

    def _download(self, url: str, tmp, provider, item_id: int, job_id: int, max_bytes: int | None) -> None:
        s = get_settings()
        limit = max_bytes or s.max_upload_mb * 1024 * 1024
        Session = session_factory()
        with open_stream(url, provider.is_allowed_download) as resp:
            if resp.status_code in (404, 410, 401, 403):
                raise PermanentError(f"Server returned HTTP {resp.status_code}")
            if resp.status_code >= 400:
                raise RetryableError(f"Server returned HTTP {resp.status_code}")
            total = int(resp.headers.get("content-length") or 0) or None
            if total and total > limit:
                raise PermanentError("File is larger than the configured upload limit")
            with Session() as db:
                item = db.get(ImportItem, item_id)
                item.bytes_total = total
                db.commit()
            done = 0
            last_update = time.monotonic()
            with tmp.open("wb") as out:
                for chunk in resp.iter_bytes(256 * 1024):
                    out.write(chunk)
                    done += len(chunk)
                    if done > limit:
                        raise PermanentError("File is larger than the configured upload limit")
                    if time.monotonic() - last_update > 0.5:
                        last_update = time.monotonic()
                        with Session() as db:
                            if self._job_cancelled(db, job_id):
                                raise Cancelled()
                            item = db.get(ImportItem, item_id)
                            item.bytes_done = done
                            db.commit()
            with Session() as db:
                item = db.get(ImportItem, item_id)
                item.bytes_done = done
                item.bytes_total = item.bytes_total or done
                db.commit()


class RetryableError(Exception):
    pass


worker = ImportWorker()
