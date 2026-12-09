"""Semantic half of the AWS Index: Amazon S3 Vectors (cosine, 1024 dims).

Vector key = chunk id (``{page_id}:{version}:{n}``). Metadata:

- filterable: ``space_id`` (string), ``page_id`` (string), ``labels`` (list of strings)
- non-filterable (returned only): ``text``, ``title``, ``path``, ``anchor``, plus
  ``version`` and ``n`` (numbers, filterable by default but never filtered on)

Filters: ``{"space_id": {"$in": [...]}}``; a label adds ``{"labels": {"$eq": label}}``, which
on a list value matches when any element equals ``label`` (S3 Vectors array semantics).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from app.core.models import Chunk, ScoredChunk

BATCH = 500  # put_vectors / delete_vectors / get_vectors limit per call
MAX_TOP_K = 100
NON_FILTERABLE = ("text", "title", "path", "anchor")


def _metadata(chunk: Chunk) -> dict[str, Any]:
    return {
        "space_id": chunk.space_id,
        "page_id": chunk.page_id,
        "labels": list(chunk.labels),
        "version": chunk.version,
        "n": chunk.n,
        "text": chunk.text,
        "title": chunk.title,
        "path": chunk.path,
        "anchor": chunk.anchor,
    }


def chunk_from(key: str, meta: dict[str, Any]) -> Chunk:
    return Chunk(
        id=key,
        page_id=str(meta.get("page_id", key.split(":", 1)[0])),
        space_id=str(meta.get("space_id", "")),
        version=int(meta.get("version", 0)),
        n=int(meta.get("n", 0)),
        title=str(meta.get("title", "")),
        path=str(meta.get("path", "")),
        anchor=str(meta.get("anchor", "")),
        text=str(meta.get("text", "")),
        labels=[str(x) for x in meta.get("labels") or []],
    )


class S3VectorsIndex:
    def __init__(self, client: Any, vector_bucket: str, index_name: str) -> None:
        self.client = client
        self.bucket = vector_bucket
        self.index = index_name

    def _target(self) -> dict[str, str]:
        return {"vectorBucketName": self.bucket, "indexName": self.index}

    def put(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        items = [
            {"key": c.id, "data": {"float32": [float(x) for x in v]}, "metadata": _metadata(c)}
            for c, v in zip(chunks, vectors, strict=True)
        ]
        for start in range(0, len(items), BATCH):
            self.client.put_vectors(**self._target(), vectors=items[start : start + BATCH])

    def delete(self, keys: Sequence[str]) -> None:
        keys = list(dict.fromkeys(keys))
        for start in range(0, len(keys), BATCH):
            self.client.delete_vectors(**self._target(), keys=keys[start : start + BATCH])

    def query(
        self, vector: Sequence[float], space_ids: Sequence[str], k: int, label: str | None = None
    ) -> list[ScoredChunk]:
        if not space_ids or k <= 0:
            return []
        flt: dict[str, Any] = {"space_id": {"$in": list(dict.fromkeys(space_ids))}}
        if label:
            flt = {"$and": [flt, {"labels": {"$eq": label}}]}
        resp = self.client.query_vectors(
            **self._target(),
            topK=min(k, MAX_TOP_K),
            queryVector={"float32": [float(x) for x in vector]},
            filter=flt,
            returnMetadata=True,
            returnDistance=True,
        )
        hits: list[ScoredChunk] = []
        for v in resp.get("vectors", []):
            chunk = chunk_from(str(v["key"]), dict(v.get("metadata") or {}))
            hits.append(ScoredChunk(chunk=chunk, score=1.0 - float(v.get("distance", 1.0))))
        return hits
