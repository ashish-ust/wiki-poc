"""Queue port with one in-process worker thread: the single index writer (principle 3)."""

from __future__ import annotations

import queue
import threading
import time

import structlog

from app.core.models import IndexJob
from app.ports import JobHandler

log = structlog.get_logger(__name__)
MAX_ATTEMPTS = 3


class ThreadQueue:
    def __init__(self, handler: JobHandler | None = None) -> None:
        self._handler = handler
        self._queue: queue.Queue[tuple[IndexJob, int] | None] = queue.Queue()
        self._thread: threading.Thread | None = None
        self.failed: list[IndexJob] = []

    def set_handler(self, handler: JobHandler) -> None:
        self._handler = handler

    def start(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._run, name="wiki-indexer", daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        if self._thread and self._thread.is_alive():
            self._queue.put(None)
            self._thread.join(timeout)

    def enqueue(self, job: IndexJob) -> None:
        self._queue.put((job, 1))

    def drain(self, timeout: float = 30.0) -> None:
        """Block until every queued job has been processed (tests, scripts)."""
        deadline = time.monotonic() + timeout
        while self._queue.unfinished_tasks and time.monotonic() < deadline:
            time.sleep(0.02)

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            if item is None:
                self._queue.task_done()
                return
            job, attempt = item
            try:
                if self._handler is not None:
                    self._handler(job)
            except Exception as exc:
                if attempt < MAX_ATTEMPTS:
                    log.warning(
                        "queue.retry",
                        page_id=job.page_id,
                        attempt=attempt,
                        error=type(exc).__name__,
                    )
                    time.sleep(0.2 * attempt)
                    self._queue.put((job, attempt + 1))
                else:
                    log.error("queue.failed", page_id=job.page_id, error=str(exc))
                    self.failed.append(job)
            finally:
                self._queue.task_done()


class InlineQueue:
    """Runs jobs synchronously. For tests and one-shot scripts."""

    def __init__(self, handler: JobHandler | None = None) -> None:
        self._handler = handler
        self.jobs: list[IndexJob] = []

    def set_handler(self, handler: JobHandler) -> None:
        self._handler = handler

    def enqueue(self, job: IndexJob) -> None:
        self.jobs.append(job)
        if self._handler is not None:
            self._handler(job)
