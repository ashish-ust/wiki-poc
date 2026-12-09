"""Shared plumbing for services: dependencies and permission helpers."""

from __future__ import annotations

from dataclasses import dataclass

from app.core.acl import Acl
from app.core.errors import NotFoundError
from app.core.ids import Clock
from app.core.models import Page, Principal, Role, Space
from app.core.settings import CoreSettings
from app.ports import LLM, BlobStore, Embedder, Index, Queue, Store


@dataclass
class Deps:
    store: Store
    blobs: BlobStore
    index: Index
    embedder: Embedder
    llm: LLM
    queue: Queue
    clock: Clock
    settings: CoreSettings


def content_key(space_id: str, page_id: str) -> str:
    return f"content/{space_id}/{page_id}/page.md"


def file_key(page_id: str, name: str) -> str:
    return f"files/{page_id}/{name}"


class ServiceBase:
    def __init__(self, deps: Deps) -> None:
        self.deps = deps
        self.store = deps.store
        self.clock = deps.clock
        self.settings = deps.settings

    # ---------------------------------------------------------------- spaces

    def _space_by_key(self, key: str) -> Space:
        space = self.store.get_space_by_key(key.upper())
        if space is None:
            raise NotFoundError("space not found")
        return space

    def _space_by_id(self, space_id: str) -> Space:
        space = self.store.get_space(space_id)
        if space is None:
            raise NotFoundError("space not found")
        return space

    def _role(self, principal: Principal, space: Space) -> Role | None:
        return Acl.role_in(principal, space, self.store.get_member(space.id, principal.user_id))

    def _require(self, principal: Principal, space: Space, needed: Role) -> Role:
        member = self.store.get_member(space.id, principal.user_id)
        return Acl.require(principal, space, member, needed)

    def _readable_space_ids(self, principal: Principal) -> list[str]:
        return Acl.readable_space_ids(
            principal, self.store.list_spaces(), self.store.list_memberships(principal.user_id)
        )

    # ---------------------------------------------------------------- pages

    def _page(self, page_id: str) -> Page:
        page = self.store.get_page(page_id)
        if page is None:
            raise NotFoundError("page not found")
        return page

    def _page_for(
        self, principal: Principal, page_id: str, needed: Role
    ) -> tuple[Page, Space, Role]:
        page = self._page(page_id)
        space = self._space_by_id(page.space_id)
        try:
            role = self._require(principal, space, needed)
        except NotFoundError:
            raise NotFoundError("page not found") from None
        return page, space, role

    def _read_markdown(self, page: Page, version: int | None = None) -> str:
        record = self.store.get_version(page.id, version or page.version)
        if record is None:
            raise NotFoundError(f"version {version or page.version} not found")
        return self.deps.blobs.get(content_key(page.space_id, page.id), record.blob_ref).decode(
            "utf-8"
        )
