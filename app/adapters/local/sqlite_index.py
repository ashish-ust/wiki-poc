"""Index port on SQLite: FTS5 (BM25) for keywords and sqlite-vec for cosine similarity.

Vectors live in ``chunk_vectors`` keyed by the chunk rowid. The semantic query is a filtered
scan with ``vec_distance_cosine``; at this wiki's scale (~10k chunks) that takes milliseconds
and keeps the space filter exact.
"""

from __future__ import annotations

import sqlite3
import struct
from collections.abc import Sequence

from app.adapters.common import fts5
from app.adapters.local.sqlite_db import Database
from app.core.models import Chunk, ScoredChunk

VECTOR_SCHEMA = """
CREATE TABLE IF NOT EXISTS chunk_vectors(
  rowid INTEGER PRIMARY KEY REFERENCES chunks(rowid) ON DELETE CASCADE,
  space_id TEXT NOT NULL,
  dims INTEGER NOT NULL,
  embedding BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS chunk_vectors_space ON chunk_vectors(space_id);
"""


def load_sqlite_vec(conn: sqlite3.Connection) -> None:
    import sqlite_vec

    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)


def pack(vector: Sequence[float]) -> bytes:
    return struct.pack(f"<{len(vector)}f", *vector)


class SqliteIndex:
    def __init__(self, db: Database) -> None:
        self.db = db
        conn = db.conn()
        fts5.ensure_schema(conn)
        conn.executescript(VECTOR_SCHEMA)

    def upsert(
        self,
        page_id: str,
        version: int,
        chunks: Sequence[Chunk],
        vectors: Sequence[Sequence[float]],
    ) -> None:
        if len(chunks) != len(vectors):
            raise ValueError("chunks and vectors must have the same length")
        with self.db.transaction() as conn:
            conn.execute(
                "DELETE FROM chunk_vectors WHERE rowid IN (SELECT rowid FROM chunks WHERE page_id = ?)",
                (page_id,),
            )
            rowids = fts5.replace_page(conn, page_id, version, chunks)
            conn.executemany(
                "INSERT INTO chunk_vectors(rowid, space_id, dims, embedding) VALUES (?,?,?,?)",
                [
                    (r, c.space_id, len(v), pack(v))
                    for r, c, v in zip(rowids, chunks, vectors, strict=True)
                ],
            )

    def delete(self, page_id: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "DELETE FROM chunk_vectors WHERE rowid IN (SELECT rowid FROM chunks WHERE page_id = ?)",
                (page_id,),
            )
            fts5.delete_page(conn, page_id)

    def indexed_version(self, page_id: str) -> int | None:
        return fts5.indexed_version(self.db.conn(), page_id)

    def keyword(
        self, query: str, space_ids: Sequence[str], k: int, label: str | None = None
    ) -> list[ScoredChunk]:
        return fts5.keyword(self.db.conn(), query, space_ids, k, label)

    def semantic(
        self, vector: Sequence[float], space_ids: Sequence[str], k: int, label: str | None = None
    ) -> list[ScoredChunk]:
        if not space_ids:
            return []
        marks = ",".join("?" for _ in space_ids)
        params: list[object] = [pack(vector), *space_ids, len(vector)]
        label_sql = ""
        if label:
            label_sql = " AND c.labels LIKE ?"
            params.append(f"% {label.lower()} %")
        sql = (
            f"SELECT {fts5.COLUMNS}, vec_distance_cosine(v.embedding, ?) AS d"
            " FROM chunk_vectors v JOIN chunks c ON c.rowid = v.rowid"
            f" WHERE v.space_id IN ({marks}) AND v.dims = ?{label_sql} ORDER BY d LIMIT ?"
        )
        params.append(k)
        rows = self.db.conn().execute(sql, params).fetchall()
        return [ScoredChunk(chunk=fts5.row_to_chunk(r), score=1.0 - float(r[10])) for r in rows]
