"""API Gateway HTTP API Lambda authorizer (REQUEST, payload 2.0, simple responses).

Identity source: ``$request.header.Authorization`` (cached 300 s per header value). Accepts
``Bearer wiki_pat_...`` (verified by the core TokenService against DynamoDB) or a Cognito JWT
(verified against the user pool JWKS). The context it returns is read by the API Lambda
(``app/api/deps.py``). PATs are re-verified by the API on every call, so a revoked token stops
working immediately even while the authorizer cache still holds it.
"""

from __future__ import annotations

import os
from typing import Any

import structlog

from app.adapters.aws.cognito_auth import JwtVerifier, identity_context
from app.config import Settings, get_settings
from app.core.ids import PAT_PREFIX
from app.core.models import PrincipalKind
from app.logging_setup import configure_logging
from app.wiring import Runtime, build_runtime

log = structlog.get_logger(__name__)
_runtime: Runtime | None = None
_verifier: JwtVerifier | None = None

DENY: dict[str, Any] = {"isAuthorized": False}


def _settings() -> Settings:
    return get_settings()


def runtime() -> Runtime:
    global _runtime
    if _runtime is None:
        settings = _settings()
        configure_logging(settings.log_level, settings.log_json)
        _runtime = build_runtime(settings)
    return _runtime


def _client_id(settings: Settings) -> str:
    """The app client id: from settings, or (on AWS) from the SSM parameter the app stack
    writes. It cannot be an env var there without a CloudFormation dependency cycle."""
    if settings.cognito_client_id:
        return settings.cognito_client_id
    name = os.environ.get("WIKI_COGNITO_CLIENT_ID_PARAM")
    if not name:
        return ""
    import boto3

    ssm = boto3.client("ssm", region_name=settings.aws_region)
    return str(ssm.get_parameter(Name=name)["Parameter"]["Value"])


def verifier() -> JwtVerifier | None:
    global _verifier
    if _verifier is None:
        settings = _settings()
        client_id = _client_id(settings)
        if settings.cognito_user_pool_id and client_id:
            _verifier = JwtVerifier(settings.aws_region, settings.cognito_user_pool_id, client_id)
    return _verifier


def _token(event: dict[str, Any]) -> str | None:
    headers = {str(k).lower(): str(v) for k, v in (event.get("headers") or {}).items()}
    header = headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        return None
    return header[7:].strip() or None


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    token = _token(event)
    if token is None:
        return DENY
    if token.startswith(PAT_PREFIX):
        principal = runtime().services.tokens.verify(token)
        if principal is None:
            log.info("authorizer.deny", kind="pat")
            return DENY
        return {
            "isAuthorized": True,
            "context": {
                "kind": PrincipalKind.AGENT.value,
                "user_id": principal.user_id,
                "token_name": principal.token_name or "",
            },
        }
    jwt_verifier = verifier()
    claims = jwt_verifier.verify(token) if jwt_verifier else None
    if claims is None:
        log.info("authorizer.deny", kind="jwt")
        return DENY
    return {"isAuthorized": True, "context": identity_context(claims)}
