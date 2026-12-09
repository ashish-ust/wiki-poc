"""Ports: the only interfaces the core services talk to.

The ``local`` and ``aws`` adapter packages implement these. ``WIKI_RUNTIME`` selects the
adapter set at startup (see ``app/wiring.py``). Every port has a contract test suite in
``tests/contract`` that runs against every adapter.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol, runtime_checkable

from app.core.models import (
    Attachment,
    Chunk,
    Comment,
    Completion,
    Draft,
    IndexJob,
    Lock,
    Member,
    Message,
    Page,
    PageVersion,
    PresignedUpload,
    Principal,
    ScoredChunk,
    Space,
    StoredBlob,
    Template,
    Token,
    User,
)

# --------------------------------------------------------------------------- Store


class SpaceRepo(Protocol):
    def create_space(self, space: Space) -> None:
        """Insert. Raises AlreadyExistsError if the key or id exists."""

    def get_space(self, space_id: str) -> Space | None: ...
    def get_space_by_key(self, key: str) -> Space | None: ...
    def list_spaces(self) -> list[Space]: ...
    def update_space(self, space: Space) -> None: ...


class MemberRepo(Protocol):
    def put_member(self, member: Member) -> None: ...
    def get_member(self, space_id: str, user_id: str) -> Member | None: ...
    def remove_member(self, space_id: str, user_id: str) -> None: ...
    def list_members(self, space_id: str) -> list[Member]: ...
    def list_memberships(self, user_id: str) -> list[Member]: ...


class UserRepo(Protocol):
    def put_user(self, user: User) -> None: ...
    def get_user(self, user_id: str) -> User | None: ...
    def get_user_by_email(self, email: str) -> User | None: ...
    def list_users(self) -> list[User]: ...


class PageRepo(Protocol):
    def create_page(self, page: Page, version: PageVersion) -> None:
        """Atomically insert the page and its first version record.
        Raises AlreadyExistsError if the page id exists."""

    def get_page(self, page_id: str) -> Page | None: ...

    def commit_version(self, page: Page, version: PageVersion, *, expected_version: int) -> None:
        """Atomically write ``version`` and set the page's ``version``, ``title``,
        ``updated_at`` and ``updated_by`` (only those fields) — but only if the stored page
        version equals ``expected_version``. Otherwise raise ConflictError."""

    def update_page_meta(self, page: Page) -> None:
        """Write only ``parent_id``, ``position`` and ``labels`` (moves, reorders, labels)."""

    def delete_page(self, page_id: str) -> None:
        """Delete the page with its versions, drafts, comments, attachments, lock and links."""

    def list_pages(self, space_id: str) -> list[Page]: ...

    def list_children(self, space_id: str, parent_id: str | None) -> list[Page]:
        """Children ordered by ``position``."""

    def list_recent(
        self, space_ids: Sequence[str], since: datetime | None, limit: int
    ) -> list[Page]:
        """Pages ordered by ``updated_at`` descending."""

    def list_by_label(self, label: str, space_ids: Sequence[str]) -> list[Page]: ...


class VersionRepo(Protocol):
    def get_version(self, page_id: str, version: int) -> PageVersion | None: ...
    def list_versions(self, page_id: str) -> list[PageVersion]:
        """Newest first."""


class DraftRepo(Protocol):
    def put_draft(self, draft: Draft) -> None: ...
    def get_draft(self, page_id: str, owner: str) -> Draft | None: ...
    def delete_draft(self, page_id: str, owner: str) -> None: ...
    def list_drafts(self, page_id: str) -> list[Draft]: ...


class CommentRepo(Protocol):
    def put_comment(self, comment: Comment) -> None: ...
    def get_comment(self, page_id: str, comment_id: str) -> Comment | None: ...
    def list_comments(self, page_id: str) -> list[Comment]:
        """Oldest first."""

    def delete_comment(self, page_id: str, comment_id: str) -> None: ...


class AttachmentRepo(Protocol):
    def put_attachment(self, attachment: Attachment) -> None: ...
    def get_attachment(self, page_id: str, name: str) -> Attachment | None: ...
    def list_attachments(self, page_id: str) -> list[Attachment]: ...
    def delete_attachment(self, page_id: str, name: str) -> None: ...


class LockRepo(Protocol):
    def acquire_lock(self, lock: Lock, now: datetime) -> Lock:
        """Take or refresh the lock if free, expired or already held by ``lock.user_id``.
        Returns the lock that is in force afterwards (which may be someone else's)."""

    def get_lock(self, page_id: str, now: datetime) -> Lock | None: ...
    def release_lock(self, page_id: str, user_id: str) -> None: ...


class LinkRepo(Protocol):
    def set_links(self, source_page_id: str, target_page_ids: Sequence[str]) -> None: ...
    def list_backlinks(self, target_page_id: str) -> list[str]: ...


class TokenRepo(Protocol):
    def put_token(self, token: Token) -> None: ...
    def get_token(self, token_hash: str) -> Token | None: ...
    def list_tokens(self, user_id: str) -> list[Token]: ...
    def delete_token(self, user_id: str, token_hash: str) -> None: ...


class TemplateRepo(Protocol):
    def put_template(self, template: Template) -> None: ...
    def list_templates(self, space_id: str) -> list[Template]: ...
    def delete_template(self, space_id: str, name: str) -> None: ...


class CounterRepo(Protocol):
    def incr_counter(self, key: str, *, ttl_seconds: int) -> int:
        """Atomically increment and return a counter that expires after ``ttl_seconds``."""


@runtime_checkable
class Store(
    SpaceRepo,
    MemberRepo,
    UserRepo,
    PageRepo,
    VersionRepo,
    DraftRepo,
    CommentRepo,
    AttachmentRepo,
    LockRepo,
    LinkRepo,
    TokenRepo,
    TemplateRepo,
    CounterRepo,
    Protocol,
):
    """Everything persistent except blobs and the derived search index."""


# --------------------------------------------------------------------------- BlobStore


class BlobStore(Protocol):
    def put(
        self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> StoredBlob:
        """Store a new version of ``key``; returns its ref."""

    def get(self, key: str, ref: str | None = None) -> bytes:
        """Latest version, or the version named by ``ref``. Raises NotFoundError."""

    def head(self, key: str) -> StoredBlob | None: ...
    def list_versions(self, key: str) -> list[StoredBlob]:
        """Newest first."""

    def delete(self, key: str) -> None: ...

    def presign_put(self, key: str, content_type: str, size: int) -> PresignedUpload | None:
        """A direct-upload URL, or None if the adapter only supports proxied uploads."""

    def presign_get(
        self, key: str, ref: str | None = None, filename: str | None = None
    ) -> str | None:
        """A direct-download URL, or None if downloads go through the API."""


# --------------------------------------------------------------------------- Index


class Index(Protocol):
    def upsert(
        self,
        page_id: str,
        version: int,
        chunks: Sequence[Chunk],
        vectors: Sequence[Sequence[float]],
    ) -> None:
        """Replace every chunk of ``page_id`` with ``chunks`` and record ``version`` as indexed."""

    def delete(self, page_id: str) -> None: ...
    def indexed_version(self, page_id: str) -> int | None: ...

    def keyword(
        self, query: str, space_ids: Sequence[str], k: int, label: str | None = None
    ) -> list[ScoredChunk]:
        """BM25 over the readable spaces. ``snippet`` holds «highlighted» matches."""

    def semantic(
        self, vector: Sequence[float], space_ids: Sequence[str], k: int, label: str | None = None
    ) -> list[ScoredChunk]:
        """Cosine similarity over the readable spaces (higher score = closer)."""


class Embedder(Protocol):
    @property
    def dims(self) -> int: ...

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class LLM(Protocol):
    def complete(
        self, system: str, messages: Sequence[Message], *, model: str | None, max_tokens: int
    ) -> Completion: ...


class Queue(Protocol):
    def enqueue(self, job: IndexJob) -> None: ...


@dataclass(frozen=True)
class Credentials:
    """Transport-neutral request credentials handed to Auth adapters."""

    authorization: str | None = None
    cookies: Mapping[str, str] = field(default_factory=dict)
    # Context set by an upstream authorizer (API Gateway). Trusted only on AWS.
    authorizer_context: Mapping[str, str] | None = None


class Auth(Protocol):
    """Verifies *user* sessions (cookies or JWTs). PATs are verified by the core TokenService."""

    def verify(self, credentials: Credentials) -> Principal | None: ...


@runtime_checkable
class PasswordAuth(Auth, Protocol):
    """Optional capability of an Auth adapter: built-in username/password sessions (local)."""

    def login(self, email: str, password: str) -> str | None:
        """Return a session secret for valid credentials, else None."""

    def logout(self, secret: str) -> None: ...
    def set_password(self, user_id: str, password: str) -> None: ...


JobHandler = Callable[[IndexJob], None]
