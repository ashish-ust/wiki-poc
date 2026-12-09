"""Index port on AWS: FTS5-in-S3 for keywords and bookkeeping, S3 Vectors for semantics.

The FTS file is the system of record for which chunk ids exist per page and which version
is indexed, so replacing a page deletes exactly the vectors it wrote before.

Order of an upsert (docs/ARCHITECTURE.md): read old chunk ids → delete stale vectors → put new
vectors → replace the FTS rows and upload. A failure anywhere leaves the job retryable: the
FTS file still names the old chunks until the final upload succeeds.
"""

from __future__ import annotations

import contextlib
import sqlite3
from collections.abc import Iterator, Sequence

from app.adapters.aws.fts_s3 import FtsS3
from app.adapters.aws.s3vectors_index import S3VectorsIndex
from app.adapters.common import fts5
from app.core.models import Chunk, ScoredChunk


class AwsIndex:
    def __init__(self, fts: FtsS3, vectors: S3VectorsIndex) -> None:
        self.fts = fts
        self.vectors = vectors

    @contextlib.contextmanager
    def batch(self) -> Iterator[None]:
        """Upload the FTS file once for many upserts (used by the indexer per SQS batch)."""
        with self.fts.batch():
            yield

    def upsert(
        self,
        page_id: str,
        version: int,
        chunks: Sequence[Chunk],
        vectors: Sequence[Sequence[float]],
    ) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("chunks and vectors must have the same length")
        old = set(self.fts.query(lambda c: fts5.chunk_ids(c, page_id)))
        new = {c.id for c in chunks}
        if old - new:
            self.vectors.delete(sorted(old - new))
        if chunks:
            self.vectors.put(chunks, vectors)
        chunk_list = list(chunks)

        def change(conn: sqlite3.Connection) -> None:
            fts5.replace_page(conn, page_id, version, chunk_list)

        self.fts.write(change)

    def delete(self, page_id: str) -> None:
        old = self.fts.query(lambda c: fts5.chunk_ids(c, page_id))
        if old:
            self.vectors.delete(old)
        self.fts.write(lambda conn: fts5.delete_page(conn, page_id))

    def indexed_version(self, page_id: str) -> int | None:
        return self.fts.query(lambda c: fts5.indexed_version(c, page_id))

    def keyword(
        self, query: str, space_ids: Sequence[str], k: int, label: str | None = None
    ) -> list[ScoredChunk]:
        return self.fts.query(lambda c: fts5.keyword(c, query, space_ids, k, label))

    def semantic(
        self, vector: Sequence[float], space_ids: Sequence[str], k: int, label: str | None = None
    ) -> list[ScoredChunk]:
        return self.vectors.query(vector, space_ids, k, label)
