"""The three Lambda handlers end to end on moto: API (REST + MCP via Mangum), indexer and
authorizer. Bedrock is not called: the hash embedder and the extractive model stand in."""

from __future__ import annotations

import base64
import json
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import boto3
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app import lambda_authorizer, lambda_indexer
from app.adapters.aws.cognito_auth import JwtVerifier
from app.adapters.aws.factory import AwsClients, build_aws
from app.core.models import Principal, Scope
from app.lambda_api import make_handler
from app.main import create_app
from app.wiring import Runtime
from tests.conftest import make_settings
from tests.contract import aws_factories as aws

pytestmark = pytest.mark.aws

POOL, CLIENT = "ap-south-1_TEST", "test-client"


@dataclass
class Env:
    rt: Runtime
    api: Any
    queue_url: str
    pat: str
    user: Principal


def http_event(
    method: str,
    path: str,
    *,
    body: Any = None,
    token: str | None = None,
    authorizer: dict[str, str] | None = None,
) -> dict[str, Any]:
    headers = {"host": "example.cloudfront.net", "content-type": "application/json"}
    if token:
        headers["authorization"] = f"Bearer {token}"
    if path.startswith("/mcp"):
        headers["accept"] = "application/json, text/event-stream"
    raw = json.dumps(body).encode() if body is not None else b""
    ctx: dict[str, Any] = {
        "http": {"method": method, "path": path, "sourceIp": "203.0.113.1", "protocol": "HTTP/1.1"},
        "requestId": "r1",
        "stage": "$default",
    }
    if authorizer:
        ctx["authorizer"] = {"lambda": authorizer}
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": path,
        "rawQueryString": "",
        "headers": headers,
        "requestContext": ctx,
        "body": base64.b64encode(raw).decode(),
        "isBase64Encoded": True,
    }


def drain_queue(env: Env) -> list[dict[str, Any]]:
    sqs = boto3.client("sqs", region_name=aws.REGION)
    records: list[dict[str, Any]] = []
    while True:
        msgs = sqs.receive_message(QueueUrl=env.queue_url, MaxNumberOfMessages=10).get(
            "Messages", []
        )
        if not msgs:
            return records
        for m in msgs:
            records.append({"messageId": m["MessageId"], "body": m["Body"]})
            sqs.delete_message(QueueUrl=env.queue_url, ReceiptHandle=m["ReceiptHandle"])


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Env]:
    with aws.fake_aws():
        aws.create_table()
        aws.create_bucket()
        vectors = aws.create_vector_index(64)
        queue_url = boto3.client("sqs", region_name=aws.REGION).create_queue(QueueName=aws.QUEUE)[
            "QueueUrl"
        ]
        settings = make_settings(
            tmp_path,
            runtime="aws",
            table_name=aws.TABLE,
            content_bucket=aws.CONTENT_BUCKET,
            vector_bucket=aws.VECTOR_BUCKET,
            vector_index=aws.VECTOR_INDEX,
            queue_url=queue_url,
            cognito_user_pool_id=POOL,
            cognito_client_id=CLIENT,
            embed_dims=64,
            models={"extractive": "extractive:"},
            fts_refresh_seconds=0,
        )
        rt = build_aws(settings, AwsClients(s3vectors=vectors))
        user = rt.services.users.create("owner@example.com", "Owner")
        principal = Principal(user_id=user.id, display_name=user.name)
        pat = rt.services.tokens.create(principal, "bot", [Scope.READ, Scope.WRITE]).secret
        monkeypatch.setattr(lambda_indexer, "_runtime", rt)
        monkeypatch.setattr(lambda_authorizer, "_runtime", rt)
        api = make_handler(create_app(settings, runtime=rt))
        yield Env(rt, api, queue_url, pat, principal)


def mcp(env: Env, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    resp = env.api(http_event("POST", "/mcp", body=body, token=env.pat), None)
    assert resp["statusCode"] == 200, resp
    payload = base64.b64decode(resp["body"]) if resp.get("isBase64Encoded") else resp["body"]
    result: dict[str, Any] = json.loads(payload)
    return result


def test_api_health_and_mcp_across_invocations(env: Env) -> None:
    resp = env.api(http_event("GET", "/api/v1/health"), None)
    assert resp["statusCode"] == 200
    assert json.loads(resp["body"])["runtime"] == "aws"
    for _ in range(2):  # the MCP session manager must survive more than one invocation
        tools = mcp(env, "tools/list")["result"]["tools"]
        assert {"search", "create_page", "put_diagram"} <= {t["name"] for t in tools}


def test_write_index_search_round_trip(env: Env) -> None:
    space = env.rt.services.spaces.create(env.user, "ENG", "Engineering")
    created = mcp(
        env,
        "tools/call",
        {
            "name": "create_page",
            "arguments": {
                "space": space.key,
                "title": "Runbook",
                "markdown": "# Deploy\n\nRun the zebra pipeline.",
            },
        },
    )
    assert not created["result"].get("isError"), created
    records = drain_queue(env)
    assert records
    records.append({"messageId": "bad", "body": "not json"})
    out = lambda_indexer.handler({"Records": records}, None)
    assert out == {"batchItemFailures": [{"itemIdentifier": "bad"}]}
    hits = env.rt.services.search.search(env.user, "zebra", mode="hybrid")
    assert hits and hits[0].title == "Runbook"
    again = lambda_indexer.handler({"Records": records[:-1]}, None)  # idempotent
    assert again == {"batchItemFailures": []}


class StaticJwks:
    def __init__(self, key: Any) -> None:
        self.key = key

    def get_signing_key_from_jwt(self, token: str) -> Any:
        return self


def id_token(key: Any, **claims: Any) -> str:
    now = int(time.time())
    base = {
        "sub": "cognito-sub-1",
        "email": "new@example.com",
        "name": "New Person",
        "token_use": "id",
        "aud": CLIENT,
        "iss": f"https://cognito-idp.ap-south-1.amazonaws.com/{POOL}",
        "iat": now,
        "exp": now + 3600,
    }
    base.update(claims)
    return jwt.encode(base, key, algorithm="RS256")


def test_authorizer_allows_pats_and_cognito_jwts(env: Env, monkeypatch: pytest.MonkeyPatch) -> None:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    verifier = JwtVerifier("ap-south-1", POOL, CLIENT, jwks_client=StaticJwks(key.public_key()))  # type: ignore[arg-type]
    monkeypatch.setattr(lambda_authorizer, "_verifier", verifier)

    def authorize(token: str | None) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return lambda_authorizer.handler({"headers": headers}, None)

    allowed = authorize(env.pat)
    assert allowed["isAuthorized"] and allowed["context"]["kind"] == "agent"
    assert authorize("wiki_pat_forged") == {"isAuthorized": False}
    assert authorize(None) == {"isAuthorized": False}
    assert authorize(id_token(key, aud="other-client")) == {"isAuthorized": False}
    assert authorize(id_token(key, exp=int(time.time()) - 600)) == {"isAuthorized": False}

    token = id_token(key)
    decision = authorize(token)
    assert decision["isAuthorized"] and decision["context"]["email"] == "new@example.com"
    # The API trusts the authorizer context and provisions the user just in time.
    resp = env.api(
        http_event("GET", "/api/v1/auth/me", token=token, authorizer=decision["context"]), None
    )
    assert resp["statusCode"] == 200, resp
    assert json.loads(resp["body"])["email"] == "new@example.com"
