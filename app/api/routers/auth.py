"""Session login/logout (local runtime), current user, client config, health."""

from __future__ import annotations

from fastapi import APIRouter, Request, Response

from app import __version__
from app.adapters.local.local_auth import SESSION_COOKIE, SESSION_TTL
from app.api.deps import PrincipalDep, RuntimeDep, ServicesDep
from app.api.schemas import ClientConfig, Health, LoginBody
from app.core.errors import NotFoundError, UnauthorizedError
from app.core.views import UserView
from app.ports import PasswordAuth

router = APIRouter(tags=["auth"])


@router.get("/health", response_model=Health)
def health(runtime: RuntimeDep) -> Health:
    return Health(runtime=runtime.settings.runtime, version=__version__)


@router.get("/config", response_model=ClientConfig)
def client_config(runtime: RuntimeDep) -> ClientConfig:
    s = runtime.settings
    return ClientConfig(
        auth="cognito" if s.runtime == "aws" else "local",
        models=list(s.resolved_models()),
        default_model=s.resolved_default_model(),
        max_attachment_mb=s.max_attachment_mb,
    )


@router.post("/auth/login", response_model=UserView)
def login(
    body: LoginBody, response: Response, runtime: RuntimeDep, services: ServicesDep
) -> UserView:
    auth = runtime.auth
    if not isinstance(auth, PasswordAuth):
        raise NotFoundError("password login is not available in this runtime")
    secret = auth.login(body.email, body.password)
    if secret is None:
        raise UnauthorizedError("wrong email or password")
    response.set_cookie(
        SESSION_COOKIE,
        secret,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=runtime.settings.cookie_secure,
        path="/",
    )
    user = services.deps.store.get_user_by_email(body.email.strip().lower())
    assert user is not None  # noqa: S101 - login succeeded
    return UserView(id=user.id, email=user.email, name=user.name, is_admin=user.is_admin)


@router.post("/auth/logout", status_code=204)
def logout(request: Request, response: Response, runtime: RuntimeDep) -> Response:
    secret = request.cookies.get(SESSION_COOKIE)
    if secret and isinstance(runtime.auth, PasswordAuth):
        runtime.auth.logout(secret)
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.status_code = 204
    return response


@router.get("/auth/me", response_model=UserView)
def me(principal: PrincipalDep, services: ServicesDep) -> UserView:
    return services.users.me(principal)
