"""BlobStore on the local file system with version folders.

``content/{space}/{page}/page.md`` is stored as ``<root>/content/{space}/{page}/page.md/<ref>``
where ``<ref>`` is ``{seq:06d}-{id}``; the highest ref is the latest version.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
from datetime import UTC, datetime
from pathlib import Path

from app.core.errors import NotFoundError, ValidationError
from app.core.ids import new_id
from app.core.models import PresignedUpload, StoredBlob

_SAFE_PART = re.compile(r"^[\w .()+\-]+$", re.UNICODE)
META = ".meta.json"


class FsBlobStore:
    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _dir(self, key: str) -> Path:
        parts = key.split("/")
        if not parts or any(p in {"", ".", ".."} or not _SAFE_PART.match(p) for p in parts):
            raise ValidationError(f"invalid blob key {key!r}")
        path = self.root.joinpath(*parts).resolve()
        if self.root not in path.parents:
            raise ValidationError("blob key escapes the storage root")
        return path

    def _refs(self, folder: Path) -> list[str]:
        if not folder.is_dir():
            return []
        return sorted(
            (p.name for p in folder.iterdir() if p.is_file() and p.name != META), reverse=True
        )

    def put(
        self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> StoredBlob:
        folder = self._dir(key)
        with self._lock:
            folder.mkdir(parents=True, exist_ok=True)
            refs = self._refs(folder)
            seq = int(refs[0].split("-", 1)[0]) + 1 if refs else 1
            ref = f"{seq:06d}-{new_id()}"
            (folder / ref).write_bytes(data)
            meta = self._meta(folder)
            meta[ref] = content_type
            (folder / META).write_text(json.dumps(meta), encoding="utf-8")
        return StoredBlob(
            key=key,
            ref=ref,
            size=len(data),
            content_type=content_type,
            created_at=datetime.now(UTC),
        )

    @staticmethod
    def _meta(folder: Path) -> dict[str, str]:
        path = folder / META
        return dict(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else {}

    def get(self, key: str, ref: str | None = None) -> bytes:
        folder = self._dir(key)
        refs = self._refs(folder)
        if not refs:
            raise NotFoundError(f"blob {key} not found")
        name = ref or refs[0]
        if name not in refs:
            raise NotFoundError(f"blob {key}@{ref} not found")
        return (folder / name).read_bytes()

    def _stored(self, key: str, folder: Path, ref: str, meta: dict[str, str]) -> StoredBlob:
        path = folder / ref
        stat = path.stat()
        return StoredBlob(
            key=key,
            ref=ref,
            size=stat.st_size,
            content_type=meta.get(ref, "application/octet-stream"),
            created_at=datetime.fromtimestamp(stat.st_mtime, UTC),
        )

    def head(self, key: str) -> StoredBlob | None:
        folder = self._dir(key)
        refs = self._refs(folder)
        return self._stored(key, folder, refs[0], self._meta(folder)) if refs else None

    def list_versions(self, key: str) -> list[StoredBlob]:
        folder = self._dir(key)
        meta = self._meta(folder)
        return [self._stored(key, folder, ref, meta) for ref in self._refs(folder)]

    def delete(self, key: str) -> None:
        folder = self._dir(key)
        with self._lock:
            if folder.is_dir():
                shutil.rmtree(folder)

    def presign_put(self, key: str, content_type: str, size: int) -> PresignedUpload | None:
        return None  # uploads go through the API locally

    def presign_get(
        self, key: str, ref: str | None = None, filename: str | None = None
    ) -> str | None:
        return None  # downloads are streamed by the API locally
