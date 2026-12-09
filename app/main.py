"""FastAPI app factory. ``uvicorn app.main:app`` (local) or Mangum (app/lambda_api.py)."""

from __future__ import annotations

import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import structlog
from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import FileResponse
from fastapi.routing import APIRoute
from mcp.server.transport_security import TransportSecuritySettings
from starlette.types import ASGIApp, Receive, Scope, Send

from app import __version__
from app.api import errors
from app.api.routers import ai, auth, files, pages, spaces
from app.config import Settings, get_settings
from app.logging_setup import configure_logging
from app.mcp.server import build_mcp
from app.wiring import Runtime, build_runtime

log = structlog.get_logger(__name__)
API_PREFIX = "/api/v1"
WEB_DIST = Path(__file__).resolve().parent.parent / "web" / "dist"

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "X-Frame-Options": "SAMEORIGIN",
}


def _operation_id(route: APIRoute) -> str:
    return route.name


def _transport_security(settings: Settings) -> TransportSecuritySettings:
    if settings.runtime == "aws":
        # Behind CloudFront + API Gateway; every call carries a bearer token.
        return TransportSecuritySettings(enable_dns_rebinding_protection=False)
    hosts = ["localhost", "localhost:*", "127.0.0.1", "127.0.0.1:*"]
    hosts += [h.strip() for h in settings.mcp_allowed_hosts.split(",") if h.strip()]
    return TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=hosts)


def create_app(settings: Settings | None = None, runtime: Runtime | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_json)
    runtime = runtime or build_runtime(settings)
    mcp = build_mcp(lambda: runtime.services)
    mcp_app = mcp.streamable_http_app(
        streamable_http_path="/",
        stateless_http=True,
        json_response=True,
        transport_security=_transport_security(settings),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if settings.run_indexer:
            runtime.start()
        async with mcp.session_manager.run():
            yield
        runtime.stop()

    app = FastAPI(
        title="wiki",
        version=__version__,
        lifespan=lifespan,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
        generate_unique_id_function=_operation_id,
    )
    app.state.runtime = runtime
    errors.install(app)
    api = APIRouter(prefix=API_PREFIX)
    for module in (auth, spaces, pages, files, ai):
        api.include_router(module.router)
    app.include_router(api)
    app.mount("/mcp", mcp_app)
    _add_middleware(app)
    if WEB_DIST.is_dir() and settings.runtime == "local":
        _serve_spa(app)
    return app


class McpPathFix:
    """Route ``/mcp`` (no trailing slash) to the mounted MCP app instead of redirecting:
    some MCP clients do not follow a 307 on POST."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["path"] == "/mcp":
            scope = dict(scope, path="/mcp/", raw_path=b"/mcp/")
        await self.app(scope, receive, send)


def _add_middleware(app: FastAPI) -> None:
    app.add_middleware(McpPathFix)

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
        structlog.contextvars.bind_contextvars(request_id=request_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            structlog.contextvars.clear_contextvars()
        response.headers["X-Request-ID"] = request_id
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        log.info(
            "request",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            ms=round((time.perf_counter() - start) * 1000, 1),
            request_id=request_id,
        )
        return response


def _serve_spa(app: FastAPI) -> None:
    """Serve the built web app (``make build-web``) with an SPA fallback to index.html."""

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        candidate = (WEB_DIST / path).resolve()
        if path and WEB_DIST in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(WEB_DIST / "index.html")
