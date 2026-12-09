"""Builds the AWS adapter set (``WIKI_RUNTIME=aws``). Clients are created lazily by boto3 and
make no network calls until first use, so a cold start only pays for imports."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import boto3
import structlog
from botocore.config import Config

from app.adapters.aws.aws_index import AwsIndex
from app.adapters.aws.bedrock_embed import BedrockEmbedder
from app.adapters.aws.cognito_auth import CognitoAuth, JwtVerifier
from app.adapters.aws.dynamo_store import DynamoStore
from app.adapters.aws.fts_s3 import FtsS3
from app.adapters.aws.s3_blobs import S3BlobStore
from app.adapters.aws.s3vectors_index import S3VectorsIndex
from app.adapters.aws.sqs_queue import SqsQueue
from app.adapters.common.embedders import HashEmbedder
from app.config import Settings
from app.core.base import Deps
from app.core.ids import SystemClock
from app.core.services import build_services
from app.ports import Embedder

if TYPE_CHECKING:
    from app.wiring import Runtime

log = structlog.get_logger(__name__)

REQUIRED = ("table_name", "content_bucket", "vector_bucket", "vector_index", "queue_url")


@dataclass
class AwsClients:
    """Optional overrides (tests inject moto-backed or fake clients)."""

    dynamodb: Any = None  # boto3 DynamoDB *resource*
    s3: Any = None
    s3vectors: Any = None
    sqs: Any = None
    bedrock: Any = None


def _client(name: str, settings: Settings) -> Any:
    config = Config(retries={"max_attempts": 5, "mode": "adaptive"})
    if name == "s3":
        config = config.merge(Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))
    return boto3.client(name, region_name=settings.aws_region, config=config)  # type: ignore[call-overload]


def build_aws(settings: Settings, clients: AwsClients | None = None) -> Runtime:
    """Return an ``app.wiring.Runtime`` wired to DynamoDB, S3, S3 Vectors, SQS, Bedrock and
    Cognito."""
    from app.wiring import Runtime, build_llm

    missing = [name for name in REQUIRED if not getattr(settings, name)]
    if missing:
        raise RuntimeError(
            f"missing settings for the AWS runtime: WIKI_{', WIKI_'.join(missing).upper()}"
        )
    c = clients or AwsClients()
    dynamodb = c.dynamodb or boto3.resource("dynamodb", region_name=settings.aws_region)
    s3 = c.s3 or _client("s3", settings)
    store = DynamoStore(dynamodb.Table(settings.table_name))
    blobs = S3BlobStore(s3, settings.content_bucket)
    fts = FtsS3(s3, settings.content_bucket, refresh_seconds=settings.fts_refresh_seconds)
    vectors = S3VectorsIndex(
        c.s3vectors or _client("s3vectors", settings), settings.vector_bucket, settings.vector_index
    )
    index = AwsIndex(fts, vectors)
    embedder: Embedder
    if settings.resolved_embedder() == "hash":  # tests and zero-cost experiments only
        embedder = HashEmbedder(settings.embed_dims)
    elif c.bedrock is not None:
        embedder = BedrockEmbedder(c.bedrock, settings.bedrock_embed_model, settings.embed_dims)
    else:
        embedder = BedrockEmbedder.from_settings(settings)
    queue = SqsQueue(c.sqs or _client("sqs", settings), settings.queue_url)
    bedrock_factory = (lambda: c.bedrock) if c.bedrock is not None else None
    llm = build_llm(settings, bedrock_factory)
    deps = Deps(store, blobs, index, embedder, llm, queue, SystemClock(), settings.core())
    verifier = None
    if settings.cognito_user_pool_id and settings.cognito_client_id:
        verifier = JwtVerifier(
            settings.aws_region, settings.cognito_user_pool_id, settings.cognito_client_id
        )
    auth = CognitoAuth(store, verifier)
    services = build_services(deps, auth)
    auth.bind(services.users.ensure)
    return Runtime(settings, services, auth)
