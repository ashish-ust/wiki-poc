"""The single place where domain exceptions become HTTP responses."""

from __future__ import annotations

import structlog
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core import errors as e

log = structlog.get_logger(__name__)

STATUS: dict[type[e.WikiError], int] = {
    e.ValidationError: 422,
    e.UnauthorizedError: 401,
    e.ForbiddenError: 403,
    e.NotFoundError: 404,
    e.AlreadyExistsError: 409,
    e.ConflictError: 409,
    e.PayloadTooLargeError: 413,
    e.QuotaExceededError: 429,
    e.RateLimitedError: 429,
    e.UpstreamError: 502,
}


def status_for(exc: e.WikiError) -> int:
    for cls in type(exc).__mro__:
        if cls in STATUS:
            return STATUS[cls]
    return 500


def error_body(exc: e.WikiError) -> dict[str, object]:
    return {"error": {"code": exc.code, "message": exc.message, "details": exc.details}}


async def wiki_error_handler(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, e.WikiError)  # noqa: S101
    status = status_for(exc)
    if status >= 500:
        log.error("request.upstream_error", code=exc.code, error=exc.message)
    headers = {"Retry-After": "60"} if status == 429 else None
    return JSONResponse(error_body(exc), status_code=status, headers=headers)


def install(app: FastAPI) -> None:
    app.add_exception_handler(e.WikiError, wiki_error_handler)
