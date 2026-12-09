"""Embedder port on Amazon Bedrock Titan Text Embeddings V2 (1024 dims, normalized).

Titan V2 embeds one text per call, so a batch fans out over a small thread pool.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from app.config import Settings

MAX_CHARS = 40_000  # Titan V2 accepts up to 8,192 tokens (~50k characters)
WORKERS = 4


class BedrockEmbedder:
    def __init__(self, client: Any, model_id: str, dims: int = 1024) -> None:
        self.client = client
        self.model_id = model_id
        self._dims = dims

    @classmethod
    def from_settings(cls, settings: Settings) -> BedrockEmbedder:
        import boto3
        from botocore.config import Config

        client = boto3.client(
            "bedrock-runtime",
            region_name=settings.aws_region,
            config=Config(retries={"max_attempts": 8, "mode": "adaptive"}),
        )
        return cls(client, settings.bedrock_embed_model, settings.embed_dims)

    @property
    def dims(self) -> int:
        return self._dims

    def _one(self, text: str) -> list[float]:
        body = json.dumps(
            {"inputText": text[:MAX_CHARS] or " ", "dimensions": self._dims, "normalize": True}
        )
        resp = self.client.invoke_model(
            modelId=self.model_id,
            body=body,
            contentType="application/json",
            accept="application/json",
        )
        payload = json.loads(resp["body"].read())
        return [float(x) for x in payload["embedding"]]

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if len(texts) <= 1:
            return [self._one(t) for t in texts]
        with ThreadPoolExecutor(max_workers=min(WORKERS, len(texts))) as pool:
            return list(pool.map(self._one, texts))
