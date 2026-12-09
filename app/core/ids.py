"""Identifiers and clocks. Injected into services so tests are deterministic."""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import UTC, datetime
from typing import Protocol

from ulid import ULID


def new_id() -> str:
    """A sortable, URL-safe id (ULID, lower-case)."""
    return str(ULID()).lower()


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


PAT_PREFIX = "wiki_pat_"


def new_pat_secret() -> str:
    return PAT_PREFIX + secrets.token_urlsafe(32)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


_SLUG_STRIP = re.compile(r"[^\w\s-]", re.UNICODE)
_SLUG_SPACE = re.compile(r"[\s_]+")


def slugify(text: str) -> str:
    """GitHub-style heading slug: lower-case, punctuation removed, spaces to dashes."""
    value = _SLUG_STRIP.sub("", text.strip().lower())
    value = _SLUG_SPACE.sub("-", value)
    return value.strip("-") or "section"


SPACE_KEY_RE = re.compile(r"^[A-Z][A-Z0-9]{1,15}$")
