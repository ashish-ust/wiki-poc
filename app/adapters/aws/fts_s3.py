"""The SQLite FTS5 keyword index kept as one file, ``index/fts.sqlite``, in the content bucket.

Readers (the API Lambda) download it to ``/tmp`` and re-check its ETag at most every
``refresh_seconds``. The only writer is the indexer Lambda (reserved concurrency 1). A
write downloads the latest copy, applies the change in a SQLite transaction and uploads with
an S3 conditional write (``If-Match`` on the ETag it started from, or ``If-None-Match: *``
for the first upload). On a 412 it downloads again, replays the pending changes and retries,
so even a concurrent writer (e.g. ``scripts/reembed.py`` run from a laptop) cannot lose
updates.

Writes can be batched: inside ``with fts.batch():`` changes are applied locally and uploaded
once when the outermost block exits (the indexer wraps each SQS batch in one).
"""

from __future__ import annotations

import contextlib
import os
import sqlite3
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import structlog
from botocore.exceptions import ClientError

from app.adapters.common import fts5

log = structlog.get_logger(__name__)

FTS_KEY = "index/fts.sqlite"
MAX_ATTEMPTS = 6

Change = Callable[[sqlite3.Connection], None]


def connect(path: str) -> sqlite3.Connection:
    """Open a connection with a sqlite3 build that has FTS5 (falls back to pysqlite3)."""
    conn = sqlite3.connect(path, check_same_thread=False)
    if fts5.has_fts5(conn):
        return conn
    conn.close()
    try:  # pragma: no cover - only on runtimes whose sqlite3 lacks FTS5
        import pysqlite3

        alt: sqlite3.Connection = pysqlite3.connect(path, check_same_thread=False)
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "this Python's sqlite3 has no FTS5 and pysqlite3 is not installed; "
            "see docs/RUNBOOK.md (FTS5 missing)"
        ) from exc
    if not fts5.has_fts5(alt):  # pragma: no cover
        raise RuntimeError("no SQLite build with FTS5 is available")
    return alt


class FtsS3:
    def __init__(
        self,
        client: Any,
        bucket: str,
        *,
        key: str = FTS_KEY,
        cache_dir: str | None = None,
        refresh_seconds: float = 60,
    ) -> None:
        self.s3 = client
        self.bucket = bucket
        self.key = key
        self.refresh_seconds = refresh_seconds
        # One private folder per instance under /tmp (Lambda) so instances never share a file.
        if cache_dir:
            folder = Path(cache_dir)
            folder.mkdir(parents=True, exist_ok=True)
        else:
            folder = Path(tempfile.mkdtemp(prefix="wiki-fts-"))
        self.path = folder / f"{bucket}-{key.replace('/', '_')}"
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None
        self._etag: str | None = None
        self._checked = 0.0
        self._pending: list[Change] = []
        self._batch_depth = 0

    # ---------------------------------------------------------------- reading
    def _remote_etag(self) -> str | None:
        try:
            return str(self.s3.head_object(Bucket=self.bucket, Key=self.key)["ETag"])
        except ClientError as exc:
            if exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
                return None
            raise

    def _download(self) -> None:
        """Replace the local copy with the remote one (or an empty index if there is none)."""
        if self._conn is not None:
            self._conn.close()
            self._conn = None
        tmp = self.path.with_suffix(".download")
        etag: str | None
        try:
            resp = self.s3.get_object(Bucket=self.bucket, Key=self.key)
            tmp.write_bytes(resp["Body"].read())
            etag = str(resp["ETag"])
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") not in {"NoSuchKey", "404"}:
                raise
            tmp.unlink(missing_ok=True)
            etag = None
        if etag is None:
            self.path.unlink(missing_ok=True)
        else:
            os.replace(tmp, self.path)
        self._etag = etag
        self._conn = connect(str(self.path))
        fts5.ensure_schema(self._conn)
        self._conn.commit()
        self._checked = time.monotonic()

    def conn(self) -> sqlite3.Connection:
        """A connection to an up-to-date local copy (refreshed every ``refresh_seconds``)."""
        with self._lock:
            if self._conn is None:
                self._download()
            elif not self._pending and time.monotonic() - self._checked >= self.refresh_seconds:
                self._checked = time.monotonic()
                if self._remote_etag() != self._etag:
                    self._download()
            assert self._conn is not None  # noqa: S101
            return self._conn

    def query[T](self, fn: Callable[[sqlite3.Connection], T]) -> T:
        with self._lock:
            return fn(self.conn())

    # ---------------------------------------------------------------- writing
    def _apply(self, change: Change) -> None:
        assert self._conn is not None  # noqa: S101
        conn = self._conn
        conn.execute("BEGIN IMMEDIATE")
        try:
            change(conn)
        except BaseException:
            conn.rollback()
            raise
        conn.commit()

    def write(self, change: Change) -> None:
        with self._lock:
            if self._conn is None or not self._pending:
                self._download()  # always write on top of the latest copy
            self._apply(change)
            self._pending.append(change)
            if self._batch_depth == 0:
                self.flush()

    @contextlib.contextmanager
    def batch(self) -> Iterator[None]:
        with self._lock:
            self._batch_depth += 1
            try:
                yield
            finally:
                self._batch_depth -= 1
                if self._batch_depth == 0 and self._pending:
                    self.flush()

    def flush(self) -> None:
        with self._lock:
            for attempt in range(1, MAX_ATTEMPTS + 1):
                assert self._conn is not None  # noqa: S101
                self._conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                data = self.path.read_bytes()
                cond = {"IfMatch": self._etag} if self._etag else {"IfNoneMatch": "*"}
                try:
                    resp = self.s3.put_object(
                        Bucket=self.bucket,
                        Key=self.key,
                        Body=data,
                        ContentType="application/vnd.sqlite3",
                        **cond,
                    )
                except ClientError as exc:
                    status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
                    code = exc.response.get("Error", {}).get("Code")
                    if status not in (409, 412) and code not in {
                        "PreconditionFailed",
                        "ConditionalRequestConflict",
                    }:
                        raise
                    log.warning("fts.upload_conflict", attempt=attempt)
                    pending = list(self._pending)
                    self._download()
                    for change in pending:
                        self._apply(change)
                    time.sleep(min(0.2 * attempt, 1.0))
                    continue
                self._etag = str(resp["ETag"])
                self._checked = time.monotonic()
                self._pending.clear()
                return
            self._pending.clear()
            self._download()
            raise RuntimeError("could not upload the FTS index after repeated conflicts")
