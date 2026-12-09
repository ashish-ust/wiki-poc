"""Domain exceptions. Mapped to HTTP status codes in exactly one place (app/api/errors.py)."""

from __future__ import annotations

from typing import Any


class WikiError(Exception):
    code = "error"

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class NotFoundError(WikiError):
    code = "not_found"


class UnauthorizedError(WikiError):
    code = "unauthorized"


class ForbiddenError(WikiError):
    code = "forbidden"


class ValidationError(WikiError):
    code = "validation_error"


class ConflictError(WikiError):
    """Optimistic-lock conflict. ``details`` carries both versions for a merge UI."""

    code = "conflict"


class AlreadyExistsError(WikiError):
    code = "already_exists"


class PayloadTooLargeError(WikiError):
    code = "payload_too_large"


class QuotaExceededError(WikiError):
    code = "quota_exceeded"


class RateLimitedError(WikiError):
    code = "rate_limited"


class UpstreamError(WikiError):
    """An external dependency (LLM, embedder) failed."""

    code = "upstream_error"
