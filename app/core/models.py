"""Domain models shared by services, ports and adapters.

These are plain Pydantic models: no I/O, no framework imports.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Role(StrEnum):
    VIEWER = "viewer"
    EDITOR = "editor"
    ADMIN = "admin"

    @property
    def rank(self) -> int:
        return {"viewer": 1, "editor": 2, "admin": 3}[self.value]


class PrincipalKind(StrEnum):
    USER = "user"
    AGENT = "agent"


class Scope(StrEnum):
    READ = "read"
    WRITE = "write"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=False, extra="ignore")


class Principal(_Model):
    """The authenticated caller. Agents are PAT callers."""

    user_id: str
    kind: PrincipalKind = PrincipalKind.USER
    scopes: frozenset[Scope] = frozenset({Scope.READ, Scope.WRITE})
    # None = all spaces the user is a member of; otherwise a PAT restriction (space ids).
    spaces: frozenset[str] | None = None
    is_admin: bool = False
    display_name: str = ""
    token_name: str | None = None

    @property
    def actor(self) -> str:
        """Attribution string stored on versions, e.g. ``user:01H..`` or ``agent:ci-bot``."""
        if self.kind is PrincipalKind.AGENT:
            return f"agent:{self.token_name or self.user_id}"
        return f"user:{self.user_id}"


class User(_Model):
    id: str
    email: str
    name: str
    is_admin: bool = False
    created_at: datetime


class Space(_Model):
    id: str
    key: str
    name: str
    description: str = ""
    home_page_id: str | None = None
    archived: bool = False
    agent_edits_require_review: bool = False
    default_model: str | None = None
    created_at: datetime
    created_by: str


class Member(_Model):
    space_id: str
    user_id: str
    role: Role


class Page(_Model):
    id: str
    space_id: str
    parent_id: str | None = None
    title: str
    position: str
    version: int = 1
    labels: list[str] = Field(default_factory=list)
    created_at: datetime
    created_by: str
    updated_at: datetime
    updated_by: str


class PageVersion(_Model):
    page_id: str
    version: int
    title: str
    author: str
    message: str = ""
    created_at: datetime
    blob_ref: str
    restored_from: int | None = None


class Draft(_Model):
    page_id: str
    owner: str  # "user:<id>" or "agent:<token-name>"
    title: str
    markdown: str
    base_version: int
    message: str = ""
    updated_at: datetime


class Comment(_Model):
    id: str
    page_id: str
    author: str
    author_name: str = ""
    text: str
    anchor_text: str | None = None
    resolved: bool = False
    created_at: datetime
    updated_at: datetime


class Attachment(_Model):
    page_id: str
    name: str
    size: int
    content_type: str
    version: int = 1
    blob_ref: str
    created_at: datetime
    created_by: str


class Lock(_Model):
    page_id: str
    user_id: str
    user_name: str
    expires_at: datetime


class Template(_Model):
    space_id: str
    name: str
    markdown: str
    created_at: datetime


class Token(_Model):
    """A personal access token. Only ``token_hash`` is stored, never the secret."""

    token_hash: str
    user_id: str
    name: str
    scopes: frozenset[Scope]
    spaces: frozenset[str] | None = None
    expires_at: datetime | None = None
    created_at: datetime
    last_used_at: datetime | None = None
    prefix: str = ""  # first characters of the secret, for display


class Chunk(_Model):
    id: str  # {page_id}:{version}:{n}
    page_id: str
    space_id: str
    version: int
    n: int
    title: str
    path: str
    anchor: str
    text: str
    labels: list[str] = Field(default_factory=list)


class ScoredChunk(_Model):
    chunk: Chunk
    score: float
    snippet: str = ""


class IndexJob(_Model):
    op: Literal["upsert", "delete"] = "upsert"
    page_id: str
    version: int = 0
    force: bool = False  # re-index even if this version is already indexed (diagram edits)


class Message(_Model):
    role: Literal["user", "assistant"]
    content: str


class Usage(_Model):
    input_tokens: int = 0
    output_tokens: int = 0


class Completion(_Model):
    text: str
    model: str
    usage: Usage = Field(default_factory=Usage)


class StoredBlob(_Model):
    key: str
    ref: str  # version id (S3) or local version folder name
    size: int
    content_type: str = "application/octet-stream"
    created_at: datetime | None = None


class PresignedUpload(_Model):
    url: str
    method: Literal["PUT", "POST"] = "PUT"
    headers: dict[str, str] = Field(default_factory=dict)
    fields: dict[str, str] = Field(default_factory=dict)
    key: str
    expires_in: int
