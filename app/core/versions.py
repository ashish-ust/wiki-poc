"""Version history, restore (F5), drafts and publish (F4), editing locks (F6)."""

from __future__ import annotations

from datetime import timedelta

from app.core.acl import Acl
from app.core.base import Deps, ServiceBase
from app.core.errors import ForbiddenError, NotFoundError
from app.core.models import Draft, Lock, PageVersion, Principal, PrincipalKind, Role, Scope
from app.core.pages import PageService, draft_view
from app.core.views import DraftView, LockStatus, PageDetail, VersionDetail, VersionView

LOCK_TTL = timedelta(seconds=60)


def version_view(v: PageVersion) -> VersionView:
    return VersionView(
        version=v.version,
        title=v.title,
        author=v.author,
        message=v.message,
        created_at=v.created_at,
        restored_from=v.restored_from,
    )


class VersionService(ServiceBase):
    def __init__(self, deps: Deps, pages: PageService) -> None:
        super().__init__(deps)
        self.pages = pages

    def history(self, principal: Principal, page_id: str) -> list[VersionView]:
        page, _, _ = self._page_for(principal, page_id, Role.VIEWER)
        return [version_view(v) for v in self.store.list_versions(page.id)]

    def get(self, principal: Principal, page_id: str, version: int) -> VersionDetail:
        page, _, _ = self._page_for(principal, page_id, Role.VIEWER)
        record = self.store.get_version(page.id, version)
        if record is None:
            raise NotFoundError(f"version {version} not found")
        markdown = self._read_markdown(page, version)
        return VersionDetail(
            **version_view(record).model_dump(), page_id=page.id, markdown=markdown
        )

    def restore(
        self, principal: Principal, page_id: str, version: int, message: str = ""
    ) -> PageDetail:
        page, space, _ = self._page_for(principal, page_id, Role.EDITOR)
        Acl.require_scope(principal, Scope.WRITE)
        record = self.store.get_version(page.id, version)
        if record is None:
            raise NotFoundError(f"version {version} not found")
        markdown = self._read_markdown(page, version)
        self.pages.commit(
            principal,
            page,
            space,
            record.title,
            markdown,
            message or f"Restored version {version}",
            restored_from=version,
        )
        return self.pages.get(principal, page.id)


class DraftService(ServiceBase):
    def __init__(self, deps: Deps, pages: PageService) -> None:
        super().__init__(deps)
        self.pages = pages

    def get(self, principal: Principal, page_id: str) -> DraftView | None:
        self._page_for(principal, page_id, Role.EDITOR)
        draft = self.store.get_draft(page_id, principal.actor)
        return draft_view(draft) if draft else None

    def list_drafts(self, principal: Principal, page_id: str) -> list[DraftView]:
        """All drafts on a page: editors see agent drafts awaiting review plus their own."""
        self._page_for(principal, page_id, Role.EDITOR)
        return [
            draft_view(d)
            for d in self.store.list_drafts(page_id)
            if d.owner == principal.actor or d.owner.startswith("agent:")
        ]

    def save(
        self,
        principal: Principal,
        page_id: str,
        title: str,
        markdown: str,
        base_version: int,
        message: str = "",
    ) -> DraftView:
        self._page_for(principal, page_id, Role.EDITOR)
        Acl.require_scope(principal, Scope.WRITE)
        draft = Draft(
            page_id=page_id,
            owner=principal.actor,
            title=title,
            markdown=markdown,
            base_version=base_version,
            message=message,
            updated_at=self.clock.now(),
        )
        self.store.put_draft(draft)
        return draft_view(draft)

    def discard(self, principal: Principal, page_id: str, owner: str | None = None) -> None:
        self._page_for(principal, page_id, Role.EDITOR)
        owner = self._owner(principal, owner)
        self.store.delete_draft(page_id, owner)

    def publish(
        self, principal: Principal, page_id: str, message: str = "", owner: str | None = None
    ) -> PageDetail:
        """Publish your own draft, or (editors) approve an agent draft awaiting review."""
        page, space, _ = self._page_for(principal, page_id, Role.EDITOR)
        Acl.require_scope(principal, Scope.WRITE)
        owner = self._owner(principal, owner)
        draft = self.store.get_draft(page_id, owner)
        if draft is None:
            raise NotFoundError("draft not found")
        result = self.pages.update(
            principal,
            page_id,
            draft.markdown,
            draft.base_version,
            message=message
            or draft.message
            or ("Approved " + owner if owner != principal.actor else ""),
            title=draft.title if draft.title != page.title else None,
        )
        self.store.delete_draft(page_id, owner)
        if result.page is None:  # an agent publishing in review mode keeps a draft
            raise ForbiddenError(f"space {space.key} requires review for agent edits")
        return result.page

    @staticmethod
    def _owner(principal: Principal, owner: str | None) -> str:
        if owner is None or owner == principal.actor:
            return principal.actor
        if principal.kind is PrincipalKind.AGENT or not owner.startswith("agent:"):
            raise ForbiddenError("you can only act on your own drafts or on agent drafts")
        return owner


class LockService(ServiceBase):
    def heartbeat(self, principal: Principal, page_id: str) -> LockStatus:
        self._page_for(principal, page_id, Role.EDITOR)
        now = self.clock.now()
        wanted = Lock(
            page_id=page_id,
            user_id=principal.user_id,
            user_name=principal.display_name or principal.user_id,
            expires_at=now + LOCK_TTL,
        )
        lock = self.store.acquire_lock(wanted, now)
        return self._status(principal, page_id, lock)

    def status(self, principal: Principal, page_id: str) -> LockStatus:
        self._page_for(principal, page_id, Role.VIEWER)
        return self._status(principal, page_id, self.store.get_lock(page_id, self.clock.now()))

    def release(self, principal: Principal, page_id: str) -> None:
        self._page_for(principal, page_id, Role.EDITOR)
        self.store.release_lock(page_id, principal.user_id)

    @staticmethod
    def _status(principal: Principal, page_id: str, lock: Lock | None) -> LockStatus:
        if lock is None:
            return LockStatus(
                page_id=page_id, held_by_me=False, holder_id=None, holder_name=None, expires_at=None
            )
        return LockStatus(
            page_id=page_id,
            held_by_me=lock.user_id == principal.user_id,
            holder_id=lock.user_id,
            holder_name=lock.user_name,
            expires_at=lock.expires_at,
        )
