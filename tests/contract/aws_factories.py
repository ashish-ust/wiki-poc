"""moto-backed factories for the AWS adapters (imported by tests/contract/factories.py).

moto 5.2.6 implements S3 Vectors buckets, indexes and put/get/list/delete but not
``query_vectors``; ``FakeQueryVectors`` adds it (exact cosine over ``list_vectors`` with the
``$in`` / ``$eq`` / ``$and`` filter subset the adapter uses).
"""

from __future__ import annotations

import math
import os
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from unittest import mock

import boto3
from moto import mock_aws

from app.adapters.aws.aws_index import AwsIndex
from app.adapters.aws.dynamo_store import DynamoStore
from app.adapters.aws.fts_s3 import FtsS3
from app.adapters.aws.s3_blobs import S3BlobStore
from app.adapters.aws.s3vectors_index import NON_FILTERABLE, S3VectorsIndex

REGION = "ap-south-1"
TABLE = "wiki-test"
CONTENT_BUCKET = "wiki-test-content"
VECTOR_BUCKET = "wiki-test-vectors"
VECTOR_INDEX = "chunks"
QUEUE = "wiki-test-index"

FAKE_ENV = {
    "AWS_ACCESS_KEY_ID": "testing",
    "AWS_SECRET_ACCESS_KEY": "testing",
    "AWS_SESSION_TOKEN": "testing",
    "AWS_DEFAULT_REGION": REGION,
    "AWS_REGION": REGION,
}


@contextmanager
def fake_aws() -> Iterator[None]:
    """moto with fake credentials; hides any real profile (the Makefile exports one)."""
    env = {k: v for k, v in os.environ.items() if k not in {"AWS_PROFILE", "AWS_DEFAULT_PROFILE"}}
    env.update(FAKE_ENV)
    with mock.patch.dict(os.environ, env, clear=True), mock_aws():
        yield


def create_table(name: str = TABLE) -> Any:
    ddb = boto3.resource("dynamodb", region_name=REGION)
    gsi = [
        {
            "IndexName": n,
            "KeySchema": [
                {"AttributeName": f"{n}PK", "KeyType": "HASH"},
                {"AttributeName": f"{n}SK", "KeyType": "RANGE"},
            ],
            "Projection": {"ProjectionType": "ALL"},
        }
        for n in ("GSI1", "GSI2")
    ]
    attrs = ["PK", "SK", "GSI1PK", "GSI1SK", "GSI2PK", "GSI2SK"]
    return ddb.create_table(
        TableName=name,
        KeySchema=[
            {"AttributeName": "PK", "KeyType": "HASH"},
            {"AttributeName": "SK", "KeyType": "RANGE"},
        ],
        AttributeDefinitions=[{"AttributeName": a, "AttributeType": "S"} for a in attrs],
        GlobalSecondaryIndexes=gsi,
        BillingMode="PAY_PER_REQUEST",
    )


def create_bucket(name: str = CONTENT_BUCKET) -> Any:
    s3 = boto3.client("s3", region_name=REGION)
    s3.create_bucket(Bucket=name, CreateBucketConfiguration={"LocationConstraint": REGION})
    s3.put_bucket_versioning(Bucket=name, VersioningConfiguration={"Status": "Enabled"})
    return s3


def create_vector_index(dims: int) -> FakeQueryVectors:
    client = boto3.client("s3vectors", region_name=REGION)
    client.create_vector_bucket(vectorBucketName=VECTOR_BUCKET)
    client.create_index(
        vectorBucketName=VECTOR_BUCKET,
        indexName=VECTOR_INDEX,
        dataType="float32",
        dimension=dims,
        distanceMetric="cosine",
        metadataConfiguration={"nonFilterableMetadataKeys": list(NON_FILTERABLE)},
    )
    return FakeQueryVectors(client)


def _matches(meta: Mapping[str, Any], flt: Mapping[str, Any]) -> bool:
    for key, cond in flt.items():
        if key == "$and":
            if not all(_matches(meta, sub) for sub in cond):
                return False
            continue
        value = meta.get(key)
        values = value if isinstance(value, list) else [value]
        for op, arg in cond.items():
            if op == "$in" and not any(v in arg for v in values):
                return False
            if op == "$eq" and arg not in values:
                return False
    return True


def _cosine_distance(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return 1.0 - dot / (na * nb)


class FakeQueryVectors:
    """Delegates to a moto s3vectors client and adds ``query_vectors``."""

    def __init__(self, client: Any) -> None:
        self._client = client

    def __getattr__(self, name: str) -> Any:
        return getattr(self._client, name)

    def query_vectors(self, **kw: Any) -> dict[str, Any]:
        listed = self._client.list_vectors(
            vectorBucketName=kw["vectorBucketName"],
            indexName=kw["indexName"],
            returnData=True,
            returnMetadata=True,
        )["vectors"]
        query = kw["queryVector"]["float32"]
        hits = []
        for v in listed:
            meta = v.get("metadata") or {}
            if kw.get("filter") and not _matches(meta, kw["filter"]):
                continue
            hits.append(
                {
                    "key": v["key"],
                    "distance": _cosine_distance(query, v["data"]["float32"]),
                    "metadata": meta if kw.get("returnMetadata") else None,
                }
            )
        hits.sort(key=lambda h: h["distance"])
        return {"vectors": hits[: kw["topK"]], "distanceMetric": "cosine"}


@contextmanager
def dynamo_store(tmp: Path) -> Iterator[DynamoStore]:
    with fake_aws():
        yield DynamoStore(create_table())


@contextmanager
def s3_blobs(tmp: Path) -> Iterator[S3BlobStore]:
    with fake_aws():
        yield S3BlobStore(create_bucket(), CONTENT_BUCKET)


@contextmanager
def aws_index(tmp: Path, dims: int = 64) -> Iterator[AwsIndex]:
    with fake_aws():
        s3 = create_bucket()
        fts = FtsS3(s3, CONTENT_BUCKET, cache_dir=str(tmp / "fts"), refresh_seconds=0)
        yield AwsIndex(fts, S3VectorsIndex(create_vector_index(dims), VECTOR_BUCKET, VECTOR_INDEX))
