"""Composition root: picks the adapter set from ``WIKI_RUNTIME`` and builds the services.

Adapter modules are imported lazily so the local runtime never imports boto3-only code
paths it does not need, and the Lambda package never imports fastembed or sqlite-vec.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import structlog

from app.config import Settings
from app.core.base import Deps
from app.core.ids import SystemClock
from app.core.services import Services, build_services
from app.ports import LLM, Auth, BlobStore, Embedder, Index, Store

log = structlog.get_logger(__name__)


@dataclass
class Runtime:
    settings: Settings
    services: Services
    auth: Auth
    start: Callable[[], None] = field(default=lambda: None)
    stop: Callable[[], None] = field(default=lambda: None)
    drain: Callable[[float], None] = field(default=lambda _timeout: None)


def build_llm(
    settings: Settings, bedrock_client_factory: Callable[[], object] | None = None
) -> LLM:
    from app.adapters.common.llm import (
        AnthropicLLM,
        BedrockLLM,
        ExtractiveLLM,
        OllamaLLM,
        ProviderFactory,
        RouterLLM,
    )

    def bedrock() -> BedrockLLM:
        if bedrock_client_factory is not None:
            return BedrockLLM(bedrock_client_factory())
        import boto3

        return BedrockLLM(boto3.client("bedrock-runtime", region_name=settings.aws_region))

    def anthropic() -> AnthropicLLM:
        if settings.anthropic_api_key is None:
            from app.core.errors import ValidationError

            raise ValidationError("set ANTHROPIC_API_KEY to use Anthropic models")
        return AnthropicLLM(settings.anthropic_api_key.get_secret_value())

    factories: dict[str, ProviderFactory] = {
        "extractive": ExtractiveLLM,
        "bedrock": bedrock,
        "anthropic": anthropic,
        "ollama": lambda: OllamaLLM(settings.ollama_url),
    }
    return RouterLLM(settings.resolved_models(), settings.resolved_default_model(), factories)


def build_local(settings: Settings, *, inline_queue: bool = False) -> Runtime:
    from app.adapters.common.embedders import HashEmbedder
    from app.adapters.local.fs_blobs import FsBlobStore
    from app.adapters.local.local_auth import LocalAuth
    from app.adapters.local.sqlite_db import Database
    from app.adapters.local.sqlite_index import SqliteIndex, load_sqlite_vec
    from app.adapters.local.sqlite_store import SqliteStore
    from app.adapters.local.thread_queue import InlineQueue, ThreadQueue

    if settings.use_system_certs:
        _use_system_certs()
    data = settings.data_dir
    db = Database(data / "wiki.db", on_connect=load_sqlite_vec)
    store: Store = SqliteStore(db)
    blobs: BlobStore = FsBlobStore(data)
    index: Index = SqliteIndex(db)
    embedder: Embedder
    if settings.resolved_embedder() == "hash":
        embedder = HashEmbedder()
    elif settings.resolved_embedder() == "bedrock":
        from app.adapters.aws.bedrock_embed import BedrockEmbedder

        embedder = BedrockEmbedder.from_settings(settings)
    else:
        from app.adapters.local.fastembed_embedder import FastEmbedEmbedder

        embedder = FastEmbedEmbedder(settings.embed_model, cache_dir=str(data / "models"))
    queue = InlineQueue() if inline_queue else ThreadQueue()
    deps = Deps(
        store, blobs, index, embedder, build_llm(settings), queue, SystemClock(), settings.core()
    )
    auth = LocalAuth(db, store)
    services = build_services(deps, auth)
    queue.set_handler(services.indexing.handle)
    if isinstance(queue, ThreadQueue):
        return Runtime(
            settings, services, auth, start=queue.start, stop=queue.stop, drain=queue.drain
        )
    return Runtime(settings, services, auth)


def _use_system_certs() -> None:
    """Trust the OS certificate store (corporate TLS proxies) for model downloads."""
    try:
        import truststore

        truststore.inject_into_ssl()
    except ImportError:  # pragma: no cover - optional dependency
        pass


def build_runtime(settings: Settings) -> Runtime:
    if settings.runtime == "aws":
        from app.adapters.aws.factory import build_aws

        return build_aws(settings)
    return build_local(settings)
