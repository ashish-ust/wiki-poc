"""Pages: create, read, update (with optimistic locking), move, copy, tree (F2, F6, F16)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from app.core import ordering
from app.core.acl import Acl
from app.core.base import ServiceBase, content_key
from app.core.errors import (
    AlreadyExistsError,
    ConflictError,
    NotFoundError,
    ValidationError,
)
from app.core.ids import new_id
from app.core.markdown import page_id_links, replace_section, wiki_link_titles
from app.core.models import (
    Draft,
    IndexJob,
    Page,
    PageVersion,
    Principal,
    PrincipalKind,
    Role,
    Scope,
    Space,
)
from app.core.views import Crumb, DraftView, PageDetail, PageSummary, TreeNode, UpdateResult

UpdateMode = Literal["replace", "append", "section"]
MAX_TITLE = 255
REVIEW_PLACEHOLDER = (
    ":::info\nThis page was created by an agent and is waiting for review. "
    "An editor can open **Drafts** to review and publish it.\n:::\n"
)


def summary(page: Page, space: Space) -> PageSummary:
    return PageSummary(
        id=page.id,
        space_id=space.id,
        space_key=space.key,
        parent_id=page.parent_id,
        title=page.title,
        version=page.version,
        labels=page.labels,
        updated_at=page.updated_at,
        updated_by=page.updated_by,
    )


def draft_view(draft: Draft) -> DraftView:
    return DraftView(**draft.model_dump())


def clean_labels(labels: list[str] | None) -> list[str]:
    result = []
    for label in labels or []:
        value = label.strip().lower().replace(" ", "-")
        if value and len(value) <= 64:
            result.append(value)
    return sorted(set(result))


class PageService(ServiceBase):
    # ---------------------------------------------------------------- read

    def get(self, principal: Principal, page_id: str, version: int | None = None) -> PageDetail:
        page, space, role = self._page_for(principal, page_id, Role.VIEWER)
        return self._detail(page, space, role, version)

    def get_by_path(
        self, principal: Principal, path: str, version: int | None = None
    ) -> PageDetail:
        parts = [p for p in path.strip("/").split("/") if p]
        if not parts:
            raise ValidationError("path must look like SPACEKEY/Parent/Child")
        space = self._space_by_key(parts[0])
        role = self._require(principal, space, Role.VIEWER)
        if len(parts) == 1:
            if not space.home_page_id:
                raise NotFoundError("page not found")
            return self._detail(self._page(space.home_page_id), space, role, version)
        pages = self.store.list_pages(space.id)
        parent: str | None = None
        current: Page | None = None
        for title in parts[1:]:
            current = next(
                (p for p in pages if p.parent_id == parent and p.title.lower() == title.lower()),
                None,
            )
            if current is None and parent is None and space.home_page_id:
                # Allow paths that skip the home page.
                current = next(
                    (
                        p
                        for p in pages
                        if p.parent_id == space.home_page_id and p.title.lower() == title.lower()
                    ),
                    None,
                )
            if current is None:
                raise NotFoundError("page not found")
            parent = current.id
        assert current is not None  # noqa: S101 - loop ran at least once
        return self._detail(current, space, role, version)

    def _detail(self, page: Page, space: Space, role: Role, version: int | None) -> PageDetail:
        markdown = self._read_markdown(page, version)
        title = page.title
        if version and version != page.version:
            record = self.store.get_version(page.id, version)
            title = record.title if record else title
        crumbs = self._breadcrumbs(page, self.store.list_pages(space.id))
        base = summary(page, space).model_dump()
        base["title"] = title
        return PageDetail(
            **base,
            markdown=markdown,
            breadcrumbs=crumbs,
            created_at=page.created_at,
            created_by=page.created_by,
            viewing_version=version or page.version,
            can_edit=role.rank >= Role.EDITOR.rank and not space.archived,
            path="/".join([space.key, *[c.title for c in crumbs], page.title]),
        )

    @staticmethod
    def _breadcrumbs(page: Page, pages: list[Page]) -> list[Crumb]:
        by_id = {p.id: p for p in pages}
        crumbs: list[Crumb] = []
        parent_id = page.parent_id
        seen: set[str] = set()
        while parent_id and parent_id in by_id and parent_id not in seen:
            seen.add(parent_id)
            parent = by_id[parent_id]
            crumbs.append(Crumb(id=parent.id, title=parent.title))
            parent_id = parent.parent_id
        return list(reversed(crumbs))

    def tree(
        self, principal: Principal, space_key: str, parent_id: str | None = None, depth: int = 1
    ) -> list[TreeNode]:
        space = self._space_by_key(space_key)
        self._require(principal, space, Role.VIEWER)
        pages = self.store.list_pages(space.id)
        children: dict[str | None, list[Page]] = {}
        for p in pages:
            children.setdefault(p.parent_id, []).append(p)
        for items in children.values():
            items.sort(key=lambda p: p.position)
        if parent_id is not None and parent_id not in {p.id for p in pages}:
            raise NotFoundError("page not found")
        return self._nodes(children, parent_id, max(1, min(depth, 10)))

    def _nodes(
        self, children: dict[str | None, list[Page]], parent_id: str | None, depth: int
    ) -> list[TreeNode]:
        nodes = []
        for p in children.get(parent_id, []):
            has_children = bool(children.get(p.id))
            nested = self._nodes(children, p.id, depth - 1) if depth > 1 and has_children else None
            nodes.append(
                TreeNode(
                    id=p.id,
                    title=p.title,
                    position=p.position,
                    has_children=has_children,
                    children=nested,
                )
            )
        return nodes

    def recent(
        self,
        principal: Principal,
        *,
        since: datetime | None = None,
        space_key: str | None = None,
        limit: int = 20,
    ) -> list[PageSummary]:
        Acl.require_scope(principal, Scope.READ)
        space_ids = self._readable_space_ids(principal)
        if space_key:
            space = self._space_by_key(space_key)
            if space.id not in space_ids:
                raise NotFoundError("space not found")
            space_ids = [space.id]
        spaces = {s.id: s for s in self.store.list_spaces()}
        pages = self.store.list_recent(space_ids, since, max(1, min(limit, 100)))
        return [summary(p, spaces[p.space_id]) for p in pages if p.space_id in spaces]

    def lookup(
        self, principal: Principal, query: str, space_key: str | None = None, limit: int = 10
    ) -> list[PageSummary]:
        """Title search-as-you-type for ``[[`` links."""
        space_ids = self._readable_space_ids(principal)
        if space_key:
            space_ids = [s for s in space_ids if s == self._space_by_key(space_key).id]
        spaces = {s.id: s for s in self.store.list_spaces()}
        q = query.strip().lower()
        hits: list[tuple[int, Page]] = []
        for space_id in space_ids:
            for p in self.store.list_pages(space_id):
                title = p.title.lower()
                if not q or q in title:
                    hits.append((0 if title.startswith(q) else 1, p))
        hits.sort(key=lambda h: (h[0], h[1].title.lower()))
        return [summary(p, spaces[p.space_id]) for _, p in hits[:limit]]

    # ---------------------------------------------------------------- create

    def create(
        self,
        principal: Principal,
        space_key: str,
        title: str,
        markdown: str,
        *,
        parent_id: str | None = None,
        labels: list[str] | None = None,
        message: str = "",
    ) -> UpdateResult:
        space = self._space_by_key(space_key)
        self._require(principal, space, Role.EDITOR)
        Acl.require_scope(principal, Scope.WRITE)
        title = self._valid_title(space, title)
        pages = self.store.list_pages(space.id)
        if parent_id is None:
            parent_id = space.home_page_id
        elif not any(p.id == parent_id for p in pages):
            raise NotFoundError("parent page not found")
        last = max((p.position for p in pages if p.parent_id == parent_id), default=None)
        now = self.clock.now()
        review = self._needs_review(principal, space)
        page = Page(
            id=new_id(),
            space_id=space.id,
            parent_id=parent_id,
            title=title,
            position=ordering.after(last),
            labels=clean_labels(labels),
            created_at=now,
            created_by=principal.actor,
            updated_at=now,
            updated_by=principal.actor,
        )
        body = REVIEW_PLACEHOLDER if review else markdown
        blob = self.deps.blobs.put(content_key(space.id, page.id), body.encode(), "text/markdown")
        version = PageVersion(
            page_id=page.id,
            version=1,
            title=title,
            author=principal.actor,
            message=message or "Created",
            created_at=now,
            blob_ref=blob.ref,
        )
        self.store.create_page(page, version)
        if review:
            draft = self._agent_draft(principal, page, title, markdown, message)
            return UpdateResult(status="pending_review", draft=draft_view(draft))
        self._after_publish(page, space, markdown)
        return UpdateResult(status="published", page=self.get(principal, page.id))

    def _valid_title(self, space: Space, title: str, *, exclude: str | None = None) -> str:
        title = " ".join(title.split())
        if not title:
            raise ValidationError("title is required")
        if len(title) > MAX_TITLE:
            raise ValidationError(f"title is longer than {MAX_TITLE} characters")
        if "/" in title:
            raise ValidationError("title cannot contain '/'")
        for p in self.store.list_pages(space.id):
            if p.id != exclude and p.title.lower() == title.lower():
                raise AlreadyExistsError(f"a page titled {title!r} already exists in {space.key}")
        return title

    @staticmethod
    def _needs_review(principal: Principal, space: Space) -> bool:
        return principal.kind is PrincipalKind.AGENT and space.agent_edits_require_review

    def _agent_draft(
        self, principal: Principal, page: Page, title: str, markdown: str, message: str
    ) -> Draft:
        draft = Draft(
            page_id=page.id,
            owner=principal.actor,
            title=title,
            markdown=markdown,
            base_version=page.version,
            message=message,
            updated_at=self.clock.now(),
        )
        self.store.put_draft(draft)
        return draft

    # ---------------------------------------------------------------- update

    def update(
        self,
        principal: Principal,
        page_id: str,
        markdown: str,
        base_version: int,
        *,
        mode: UpdateMode = "replace",
        section_heading: str | None = None,
        message: str = "",
        title: str | None = None,
    ) -> UpdateResult:
        page, space, _ = self._page_for(principal, page_id, Role.EDITOR)
        Acl.require_scope(principal, Scope.WRITE)
        current = self._read_markdown(page)
        if base_version != page.version:
            raise ConflictError(
                "the page changed since base_version",
                details={
                    "base_version": base_version,
                    "current_version": page.version,
                    "current_title": page.title,
                    "current_markdown": current,
                    "your_markdown": markdown,
                },
            )
        new_markdown = self._apply_mode(current, markdown, mode, section_heading)
        new_title = self._valid_title(space, title, exclude=page.id) if title else page.title
        if self._needs_review(principal, space):
            draft = self._agent_draft(principal, page, new_title, new_markdown, message)
            return UpdateResult(status="pending_review", draft=draft_view(draft))
        self.commit(principal, page, space, new_title, new_markdown, message)
        return UpdateResult(status="published", page=self.get(principal, page.id))

    @staticmethod
    def _apply_mode(
        current: str, markdown: str, mode: UpdateMode, section_heading: str | None
    ) -> str:
        if mode == "replace":
            return markdown
        if mode == "append":
            return current.rstrip("\n") + "\n\n" + markdown.strip("\n") + "\n"
        if not section_heading:
            raise ValidationError("section_heading is required when mode='section'")
        replaced = replace_section(current, section_heading, markdown)
        if replaced is None:
            raise NotFoundError(f"heading {section_heading!r} not found")
        return replaced

    def commit(
        self,
        principal: Principal,
        page: Page,
        space: Space,
        title: str,
        markdown: str,
        message: str,
        *,
        restored_from: int | None = None,
        author: str | None = None,
    ) -> Page:
        """Write a new version (blob first, then the atomic metadata commit)."""
        now = self.clock.now()
        blob = self.deps.blobs.put(
            content_key(space.id, page.id), markdown.encode(), "text/markdown"
        )
        version = PageVersion(
            page_id=page.id,
            version=page.version + 1,
            title=title,
            author=author or principal.actor,
            message=message,
            created_at=now,
            blob_ref=blob.ref,
            restored_from=restored_from,
        )
        updated = page.model_copy(
            update={
                "version": version.version,
                "title": title,
                "updated_at": now,
                "updated_by": version.author,
            }
        )
        try:
            self.store.commit_version(updated, version, expected_version=page.version)
        except ConflictError as exc:
            exc.details.setdefault("your_markdown", markdown)
            raise
        self._after_publish(updated, space, markdown)
        return updated

    def _after_publish(self, page: Page, space: Space, markdown: str) -> None:
        self._update_links(page, space, markdown)
        self.deps.queue.enqueue(IndexJob(page_id=page.id, version=page.version))

    def _update_links(self, page: Page, space: Space, markdown: str) -> None:
        titles = {t.lower() for t in wiki_link_titles(markdown)}
        targets = [p.id for p in self.store.list_pages(space.id) if p.title.lower() in titles]
        targets.extend(page_id_links(markdown))
        self.store.set_links(page.id, [t for t in dict.fromkeys(targets) if t != page.id])

    def set_labels(self, principal: Principal, page_id: str, labels: list[str]) -> PageSummary:
        page, space, _ = self._page_for(principal, page_id, Role.EDITOR)
        Acl.require_scope(principal, Scope.WRITE)
        page.labels = clean_labels(labels)
        self.store.update_page_meta(page)
        self.deps.queue.enqueue(IndexJob(page_id=page.id, version=page.version, force=True))
        return summary(page, space)

    # ---------------------------------------------------------------- move / copy / delete

    def move(
        self,
        principal: Principal,
        page_id: str,
        *,
        parent_id: str | None,
        before_id: str | None = None,
        after_id: str | None = None,
    ) -> PageSummary:
        page, space, _ = self._page_for(principal, page_id, Role.EDITOR)
        Acl.require_scope(principal, Scope.WRITE)
        pages = {p.id: p for p in self.store.list_pages(space.id)}
        if page.id == space.home_page_id:
            raise ValidationError("the space home page cannot be moved")
        target_parent = parent_id or space.home_page_id
        if target_parent is not None and target_parent not in pages:
            raise NotFoundError("parent page not found")
        if self._is_descendant(pages, target_parent, page.id):
            raise ValidationError("a page cannot be moved under itself")
        siblings = sorted(
            (p for p in pages.values() if p.parent_id == target_parent and p.id != page.id),
            key=lambda p: p.position,
        )
        page.parent_id = target_parent
        page.position = self._position(siblings, before_id, after_id)
        self.store.update_page_meta(page)
        return summary(page, space)

    @staticmethod
    def _is_descendant(pages: dict[str, Page], node: str | None, ancestor: str) -> bool:
        seen: set[str] = set()
        while node is not None and node not in seen:
            if node == ancestor:
                return True
            seen.add(node)
            parent = pages.get(node)
            node = parent.parent_id if parent else None
        return False

    @staticmethod
    def _position(siblings: list[Page], before_id: str | None, after_id: str | None) -> str:
        ids = [p.id for p in siblings]
        if after_id is not None:
            if after_id not in ids:
                raise NotFoundError("after_id is not a sibling")
            i = ids.index(after_id)
            nxt = siblings[i + 1].position if i + 1 < len(siblings) else None
            return ordering.between(siblings[i].position, nxt)
        if before_id is not None:
            if before_id not in ids:
                raise NotFoundError("before_id is not a sibling")
            i = ids.index(before_id)
            prev = siblings[i - 1].position if i > 0 else None
            return ordering.between(prev, siblings[i].position)
        return ordering.after(siblings[-1].position if siblings else None)

    def copy(
        self,
        principal: Principal,
        page_id: str,
        *,
        target_space_key: str | None = None,
        parent_id: str | None = None,
        title: str | None = None,
    ) -> UpdateResult:
        source, space, _ = self._page_for(principal, page_id, Role.VIEWER)
        target_space = self._space_by_key(target_space_key) if target_space_key else space
        markdown = self._read_markdown(source)
        new_title = title or self._free_title(target_space, f"Copy of {source.title}")
        return self.create(
            principal,
            target_space.key,
            new_title,
            markdown,
            parent_id=parent_id or source.parent_id if target_space.id == space.id else parent_id,
            labels=source.labels,
            message=f"Copied from {space.key}/{source.title}",
        )

    def _free_title(self, space: Space, wanted: str) -> str:
        titles = {p.title.lower() for p in self.store.list_pages(space.id)}
        candidate, n = wanted, 2
        while candidate.lower() in titles:
            candidate, n = f"{wanted} ({n})", n + 1
        return candidate

    def delete(self, principal: Principal, page_id: str) -> None:
        page, space, _ = self._page_for(principal, page_id, Role.EDITOR)
        Acl.require_scope(principal, Scope.WRITE)
        if page.id == space.home_page_id:
            raise ValidationError("the space home page cannot be deleted")
        if any(p.parent_id == page.id for p in self.store.list_pages(space.id)):
            raise ValidationError("move or delete the child pages first")
        self.store.delete_page(page.id)
        self.deps.queue.enqueue(IndexJob(op="delete", page_id=page.id))

    def backlinks(self, principal: Principal, page_id: str) -> list[PageSummary]:
        self._page_for(principal, page_id, Role.VIEWER)
        readable = set(self._readable_space_ids(principal))
        spaces = {s.id: s for s in self.store.list_spaces()}
        result = []
        for source_id in self.store.list_backlinks(page_id):
            source = self.store.get_page(source_id)
            if source and source.space_id in readable:
                result.append(summary(source, spaces[source.space_id]))
        return sorted(result, key=lambda s: s.title.lower())
