"""FastAPI dependencies: the runtime, the services and the authenticated principal."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import Depends, Request

from app.core.errors import ForbiddenError
from app.core.models import Principal
from app.core.services import Services
from app.ports import Credentials
from app.wiring import Runtime

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
CSRF_HEADER = "x-requested-with"


def get_runtime(request: Request) -> Runtime:
    runtime: Runtime = request.app.state.runtime
    return runtime


def get_services(runtime: Annotated[Runtime, Depends(get_runtime)]) -> Services:
    return runtime.services


def credentials_from(request: Request) -> Credentials:
    authorizer: dict[str, Any] | None = None
    event = request.scope.get("aws.event")
    if isinstance(event, dict):
        lambda_ctx = event.get("requestContext", {}).get("authorizer", {}).get("lambda")
        if isinstance(lambda_ctx, dict):
            authorizer = {k: str(v) for k, v in lambda_ctx.items()}
    return Credentials(
        authorization=request.headers.get("authorization"),
        cookies=dict(request.cookies),
        authorizer_context=authorizer,
    )


def get_principal(
    request: Request, services: Annotated[Services, Depends(get_services)]
) -> Principal:
    credentials = credentials_from(request)
    principal = services.auth.authenticate(credentials)
    uses_cookie = not credentials.authorization and bool(request.cookies)
    if uses_cookie and request.method not in SAFE_METHODS and not request.headers.get(CSRF_HEADER):
        # Cookie sessions need a custom header on writes: browsers cannot add one cross-site.
        raise ForbiddenError("missing X-Requested-With header")
    request.state.principal = principal
    return principal


ServicesDep = Annotated[Services, Depends(get_services)]
PrincipalDep = Annotated[Principal, Depends(get_principal)]
RuntimeDep = Annotated[Runtime, Depends(get_runtime)]
