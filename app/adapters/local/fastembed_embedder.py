"""Embedder port with fastembed (ONNX, CPU). Model downloads on first use (~70 MB)."""

from __future__ import annotations

import threading
from collections.abc import Sequence
from typing import Any

from app.core.errors import UpstreamError

KNOWN_DIMS = {"BAAI/bge-small-en-v1.5": 384, "BAAI/bge-base-en-v1.5": 768}


class FastEmbedEmbedder:
    def __init__(
        self, model_name: str = "BAAI/bge-small-en-v1.5", cache_dir: str | None = None
    ) -> None:
        self.model_name = model_name
        self.cache_dir = cache_dir
        self._model: Any = None
        self._lock = threading.Lock()

    @property
    def dims(self) -> int:
        return KNOWN_DIMS.get(self.model_name, 384)

    def _load(self) -> Any:
        with self._lock:
            if self._model is None:
                try:
                    from fastembed import TextEmbedding

                    self._model = TextEmbedding(
                        model_name=self.model_name, cache_dir=self.cache_dir
                    )
                except Exception as exc:
                    raise UpstreamError(
                        f"could not load embedding model {self.model_name}: {exc}"
                    ) from exc
            return self._model

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._load()
        return [[float(x) for x in vec] for vec in model.embed(list(texts))]
