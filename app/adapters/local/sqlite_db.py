"""Thread-local SQLite connections (WAL) for the local runtime."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path


class Database:
    """One connection per thread to the same file. Autocommit mode; use ``transaction()``
    for multi-statement atomic writes (BEGIN IMMEDIATE takes the write lock up front)."""

    def __init__(
        self, path: Path | str, on_connect: Callable[[sqlite3.Connection], None] | None = None
    ) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._on_connect = on_connect
        self._shared: sqlite3.Connection | None = None
        self._lock = threading.RLock()

    def conn(self) -> sqlite3.Connection:
        if self.path == ":memory:":
            # A memory database must be shared by every thread.
            if self._shared is None:
                self._shared = self._open(check_same_thread=False)
            return self._shared
        conn: sqlite3.Connection | None = getattr(self._local, "conn", None)
        if conn is None:
            conn = self._open(check_same_thread=True)
            self._local.conn = conn
        return conn

    def _open(self, *, check_same_thread: bool) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.path, isolation_level=None, timeout=10, check_same_thread=check_same_thread
        )
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=10000")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA synchronous=NORMAL")
        if self._on_connect:
            self._on_connect(conn)
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = self.conn()
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")

    def execute(self, sql: str, params: tuple[object, ...] | list[object] = ()) -> sqlite3.Cursor:
        with self._lock:
            return self.conn().execute(sql, params)
