"""SQLite FTS5 keyword index, shared by the local runtime (inside data/wiki.db) and the AWS
runtime (index/fts.sqlite in S3). Works on any ``sqlite3.Connection``.

Schema: ``chunks`` holds chunk metadata and text; ``chunks_fts`` is an external-content FTS5
table kept in sync by triggers; ``index_pages`` records the indexed version per page.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Sequence

from app.core.models import Chunk, ScoredChunk

SCHEMA = """
CREATE TABLE IF NOT EXISTS chunks(
  rowid INTEGER PRIMARY KEY,
  chunk_id TEXT UNIQUE NOT NULL,
  page_id TEXT NOT NULL,
  space_id TEXT NOT NULL,
  version INTEGER NOT NULL,
  n INTEGER NOT NULL,
  title TEXT NOT NULL,
  path TEXT NOT NULL,
  anchor TEXT NOT NULL,
  text TEXT NOT NULL,
  labels TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS chunks_page ON chunks(page_id);
CREATE INDEX IF NOT EXISTS chunks_space ON chunks(space_id);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
  title, path, text, content='chunks', content_rowid='rowid', tokenize='porter unicode61'
);
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
  INSERT INTO chunks_fts(rowid, title, path, text) VALUES (new.rowid, new.title, new.path, new.text);
END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
  INSERT INTO chunks_fts(chunks_fts, rowid, title, path, text)
  VALUES ('delete', old.rowid, old.title, old.path, old.text);
END;
CREATE TABLE IF NOT EXISTS index_pages(page_id TEXT PRIMARY KEY, version INTEGER NOT NULL);
"""

_TERM_RE = re.compile(r"\w+", re.UNICODE)
COLUMNS = (
    "c.chunk_id, c.page_id, c.space_id, c.version, c.n, c.title, c.path, c.anchor, c.text, c.labels"
)


def has_fts5(conn: sqlite3.Connection) -> bool:
    try:
        conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS temp._fts5_probe USING fts5(x)")
        conn.execute("DROP TABLE IF EXISTS temp._fts5_probe")
        return True
    except sqlite3.OperationalError:
        return False


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)


def fts_query(text: str) -> str | None:
    """Turn free text into a safe FTS5 query: quoted terms joined with OR.

    Quoting every term means user input can never inject FTS5 syntax.
    """
    terms = [t for t in _TERM_RE.findall(text.lower()) if len(t) > 1 or t.isdigit()]
    if not terms:
        return None
    unique = list(dict.fromkeys(terms))[:32]
    return " OR ".join(f'"{t}"' for t in unique)


def labels_value(labels: Sequence[str]) -> str:
    return " " + " ".join(labels) + " " if labels else " "


def row_to_chunk(row: Sequence[object]) -> Chunk:
    labels = str(row[9]).split()
    return Chunk(
        id=str(row[0]),
        page_id=str(row[1]),
        space_id=str(row[2]),
        version=int(str(row[3])),
        n=int(str(row[4])),
        title=str(row[5]),
        path=str(row[6]),
        anchor=str(row[7]),
        text=str(row[8]),
        labels=labels,
    )


def replace_page(
    conn: sqlite3.Connection, page_id: str, version: int, chunks: Sequence[Chunk]
) -> list[int]:
    """Delete the page's chunks and insert the new ones. Caller owns the transaction."""
    conn.execute("DELETE FROM chunks WHERE page_id = ?", (page_id,))
    rowids: list[int] = []
    for c in chunks:
        cur = conn.execute(
            "INSERT INTO chunks(chunk_id, page_id, space_id, version, n, title, path, anchor, text, labels)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                c.id,
                c.page_id,
                c.space_id,
                c.version,
                c.n,
                c.title,
                c.path,
                c.anchor,
                c.text,
                labels_value(c.labels),
            ),
        )
        rowids.append(int(cur.lastrowid or 0))
    conn.execute(
        "INSERT INTO index_pages(page_id, version) VALUES (?, ?)"
        " ON CONFLICT(page_id) DO UPDATE SET version = excluded.version",
        (page_id, version),
    )
    return rowids


def chunk_ids(conn: sqlite3.Connection, page_id: str) -> list[str]:
    return [r[0] for r in conn.execute("SELECT chunk_id FROM chunks WHERE page_id = ?", (page_id,))]


def delete_page(conn: sqlite3.Connection, page_id: str) -> None:
    conn.execute("DELETE FROM chunks WHERE page_id = ?", (page_id,))
    conn.execute("DELETE FROM index_pages WHERE page_id = ?", (page_id,))


def indexed_version(conn: sqlite3.Connection, page_id: str) -> int | None:
    row = conn.execute("SELECT version FROM index_pages WHERE page_id = ?", (page_id,)).fetchone()
    return int(row[0]) if row else None


def _filters(space_ids: Sequence[str], label: str | None) -> tuple[str, list[object]]:
    marks = ",".join("?" for _ in space_ids)
    sql = f" AND c.space_id IN ({marks})"
    params: list[object] = list(space_ids)
    if label:
        sql += " AND c.labels LIKE ?"
        params.append(f"% {label.lower()} %")
    return sql, params


def keyword(
    conn: sqlite3.Connection, query: str, space_ids: Sequence[str], k: int, label: str | None = None
) -> list[ScoredChunk]:
    match = fts_query(query)
    if not match or not space_ids:
        return []
    where, params = _filters(space_ids, label)
    sql = (
        f"SELECT {COLUMNS}, bm25(chunks_fts, 5.0, 2.0, 1.0) AS rank,"
        " snippet(chunks_fts, 2, '«', '»', '…', 28)"
        " FROM chunks_fts JOIN chunks c ON c.rowid = chunks_fts.rowid"
        f" WHERE chunks_fts MATCH ?{where} ORDER BY rank LIMIT ?"
    )
    rows = conn.execute(sql, [match, *params, k]).fetchall()
    return [
        ScoredChunk(chunk=row_to_chunk(r), score=-float(r[10]), snippet=str(r[11])) for r in rows
    ]


def chunks_by_ids(conn: sqlite3.Connection, ids: Sequence[str]) -> dict[str, Chunk]:
    if not ids:
        return {}
    marks = ",".join("?" for _ in ids)
    rows = conn.execute(
        f"SELECT {COLUMNS} FROM chunks c WHERE c.chunk_id IN ({marks})", list(ids)
    ).fetchall()
    return {str(r[0]): row_to_chunk(r) for r in rows}


def dumps_labels(labels: Sequence[str]) -> str:
    return json.dumps(list(labels))
