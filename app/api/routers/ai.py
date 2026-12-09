"""Search, Ask AI, personal access tokens, admin."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Query

from app.api.deps import PrincipalDep, RuntimeDep, ServicesDep
from app.api.schemas import AskBody, TokenCreate, UserCreate
from app.core.acl import Acl
from app.core.errors import ValidationError
from app.core.views import AskResult, CreatedToken, SearchResult, TokenView, UserView
from app.ports import PasswordAuth

router = APIRouter(tags=["ai"])


@router.get("/search", response_model=list[SearchResult])
def search(
    principal: PrincipalDep,
    services: ServicesDep,
    q: str = Query(..., min_length=1, max_length=500),
    mode: Literal["hybrid", "keyword", "semantic"] = "hybrid",
    space: str | None = None,
    label: str | None = None,
    limit: int = Query(10, ge=1, le=50),
) -> list[SearchResult]:
    return services.search.search(
        principal, q, mode=mode, space_key=space, label=label, limit=limit
    )


@router.post("/ask", response_model=AskResult)
def ask(body: AskBody, principal: PrincipalDep, services: ServicesDep) -> AskResult:
    return services.ask.ask(
        principal, body.question, space_keys=body.spaces, model=body.model, history=body.history
    )


@router.get("/tokens", response_model=list[TokenView], tags=["tokens"])
def list_tokens(principal: PrincipalDep, services: ServicesDep) -> list[TokenView]:
    return services.tokens.list_tokens(principal)


@router.post("/tokens", response_model=CreatedToken, status_code=201, tags=["tokens"])
def create_token(body: TokenCreate, principal: PrincipalDep, services: ServicesDep) -> CreatedToken:
    return services.tokens.create(
        principal,
        body.name,
        body.scopes,
        space_keys=body.spaces,
        expires_in_days=body.expires_in_days,
    )


@router.delete("/tokens/{token_id}", status_code=204, tags=["tokens"])
def revoke_token(token_id: str, principal: PrincipalDep, services: ServicesDep) -> None:
    services.tokens.revoke(principal, token_id)


@router.get("/admin/users", response_model=list[UserView], tags=["admin"])
def list_users(principal: PrincipalDep, services: ServicesDep) -> list[UserView]:
    return services.users.list_users(principal)


@router.post("/admin/users", response_model=UserView, status_code=201, tags=["admin"])
def create_user(
    body: UserCreate, principal: PrincipalDep, services: ServicesDep, runtime: RuntimeDep
) -> UserView:
    """Local runtime only. On AWS invite users in Cognito (see docs/DEPLOYMENT.md)."""
    Acl.require_admin(principal)
    if not isinstance(runtime.auth, PasswordAuth):
        raise ValidationError("users are managed in Cognito in this runtime")
    if not body.password:
        raise ValidationError("password is required")
    user = services.users.create(body.email, body.name, is_admin=body.is_admin)
    try:
        runtime.auth.set_password(user.id, body.password)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc
    return UserView(id=user.id, email=user.email, name=user.name, is_admin=user.is_admin)


@router.post("/admin/reindex", tags=["admin"])
def reindex_all(principal: PrincipalDep, services: ServicesDep) -> dict[str, int]:
    return {"enqueued": services.indexing.reindex_all(principal)}
