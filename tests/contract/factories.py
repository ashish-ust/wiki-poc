"""Adapter factories for the contract suites. Each port's suite runs against every factory
listed here. Add a new adapter by appending a factory (see the `add-adapter` skill)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from app.adapters.local.fs_blobs import FsBlobStore
from app.adapters.local.local_auth import LocalAuth
from app.adapters.local.sqlite_db import Database
from app.adapters.local.sqlite_index import SqliteIndex, load_sqlite_vec
from app.adapters.local.sqlite_store import SqliteStore

# A factory is a context manager taking a temp dir and yielding the adapter.
Factory = Callable[[Path], Any]


@contextmanager
def local_store(tmp: Path) -> Iterator[SqliteStore]:
    yield SqliteStore(Database(tmp / "wiki.db"))


@contextmanager
def local_blobs(tmp: Path) -> Iterator[FsBlobStore]:
    yield FsBlobStore(tmp / "blobs")


@contextmanager
def local_index(tmp: Path) -> Iterator[SqliteIndex]:
    yield SqliteIndex(Database(tmp / "wiki.db", on_connect=load_sqlite_vec))


@contextmanager
def local_auth(tmp: Path) -> Iterator[tuple[LocalAuth, SqliteStore]]:
    db = Database(tmp / "wiki.db")
    store = SqliteStore(db)
    yield LocalAuth(db, store), store


STORES: dict[str, Factory] = {"local": local_store}
BLOBS: dict[str, Factory] = {"local": local_blobs}
INDEXES: dict[str, Factory] = {"local": local_index}

try:  # AWS adapters are tested with moto when they and moto are importable.
    from tests.contract import aws_factories

    STORES["aws"] = aws_factories.dynamo_store
    BLOBS["aws"] = aws_factories.s3_blobs
    INDEXES["aws"] = aws_factories.aws_index
except ImportError:  # pragma: no cover - AWS adapters not present
    pass
