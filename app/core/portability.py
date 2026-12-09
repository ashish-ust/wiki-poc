"""Labels index (F12) and export / import as Markdown zip (F13)."""

from __future__ import annotations

import io
import json
import re
import zipfile
from collections import Counter
from dataclasses import dataclass

from app.core.acl import Acl
from app.core.base import Deps, ServiceBase, file_key
from app.core.errors import AlreadyExistsError, NotFoundError, ValidationError
from app.core.markdown import title_from_markdown
from app.core.models import Page, Principal, Role, Scope, Space
from app.core.pages import PageService, summary
from app.core.views import LabelCount, PageSummary

_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
MAX_IMPORT_FILES = 5000


def safe_filename(title: str) -> str:
    return _UNSAFE.sub("_", title).strip(" .") or "untitled"


class LabelService(ServiceBase):
    def labels(self, principal: Principal) -> list[LabelCount]:
        counts: Counter[str] = Counter()
        for space_id in self._readable_space_ids(principal):
            for page in self.store.list_pages(space_id):
                counts.update(page.labels)
        return [LabelCount(label=k, count=v) for k, v in sorted(counts.items())]

    def pages(self, principal: Principal, label: str) -> list[PageSummary]:
        Acl.require_scope(principal, Scope.READ)
        spaces = {s.id: s for s in self.store.list_spaces()}
        pages = self.store.list_by_label(label.strip().lower(), self._readable_space_ids(principal))
        return sorted(
            (summary(p, spaces[p.space_id]) for p in pages), key=lambda s: s.title.lower()
        )


@dataclass(frozen=True)
class ImportReport:
    created: int
    skipped: list[str]


class PortabilityService(ServiceBase):
    def __init__(self, deps: Deps, pages: PageService) -> None:
        super().__init__(deps)
        self.pages = pages

    def export_page(self, principal: Principal, page_id: str) -> bytes:
        page, space, _ = self._page_for(principal, page_id, Role.VIEWER)
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            self._write_page(zf, page, space, safe_filename(page.title))
        return buffer.getvalue()

    def export_space(self, principal: Principal, space_key: str) -> bytes:
        space = self._space_by_key(space_key)
        self._require(principal, space, Role.VIEWER)
        pages = self.store.list_pages(space.id)
        by_id = {p.id: p for p in pages}
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            for page in pages:
                zf_path = "/".join(safe_filename(t) for t in self._title_trail(page, by_id))
                self._write_page(zf, page, space, f"{space.key}/{zf_path}")
            meta = {"key": space.key, "name": space.name, "description": space.description}
            zf.writestr(f"{space.key}/space.json", json.dumps(meta, indent=2))
        return buffer.getvalue()

    @staticmethod
    def _title_trail(page: Page, by_id: dict[str, Page]) -> list[str]:
        trail = [page.title]
        parent = by_id.get(page.parent_id or "")
        while parent is not None and len(trail) < 50:
            trail.append(parent.title)
            parent = by_id.get(parent.parent_id or "")
        return list(reversed(trail))

    def _write_page(self, zf: zipfile.ZipFile, page: Page, space: Space, folder: str) -> None:
        markdown = self._read_markdown(page)
        front = json.dumps(
            {"id": page.id, "title": page.title, "labels": page.labels, "version": page.version}
        )
        zf.writestr(f"{folder}/index.md", f"<!-- wiki:{front} -->\n{markdown}")
        for att in self.store.list_attachments(page.id):
            zf.writestr(
                f"{folder}/_attachments/{att.name}",
                self.deps.blobs.get(file_key(page.id, att.name)),
            )

    def import_markdown(
        self, principal: Principal, space_key: str, files: dict[str, bytes]
    ) -> ImportReport:
        """Import ``path -> bytes`` (``.md`` files; folders become parent pages).

        ``A/B.md`` creates page "B" under page "A" (created empty if it has no ``A.md`` or
        ``A/index.md``). Titles come from the first ``# heading`` or the file name.
        """
        space = self._space_by_key(space_key)
        self._require(principal, space, Role.EDITOR)
        Acl.require_scope(principal, Scope.WRITE)
        if len(files) > MAX_IMPORT_FILES:
            raise ValidationError(f"at most {MAX_IMPORT_FILES} files per import")
        docs = {self._norm(p): b for p, b in files.items() if p.lower().endswith(".md")}
        created_ids: dict[str, str] = {}
        skipped: list[str] = []
        for path in sorted(docs, key=lambda p: (p.count("/"), p)):
            try:
                self._import_one(principal, space, path, docs, created_ids)
            except (AlreadyExistsError, ValidationError, NotFoundError) as exc:
                skipped.append(f"{path}: {exc.message}")
        return ImportReport(created=len(created_ids), skipped=skipped)

    @staticmethod
    def _norm(path: str) -> str:
        path = path.replace("\\", "/").strip("/")
        return re.sub(r"/index\.md$", ".md", path, flags=re.IGNORECASE)

    def _import_one(
        self,
        principal: Principal,
        space: Space,
        path: str,
        docs: dict[str, bytes],
        created: dict[str, str],
    ) -> None:
        folder = path[: -len(".md")]
        parent_folder = folder.rsplit("/", 1)[0] if "/" in folder else None
        parent_id = (
            self._ensure_folder(principal, space, parent_folder, created) if parent_folder else None
        )
        text = docs[path].decode("utf-8-sig")
        text = re.sub(r"^<!-- wiki:.*?-->\n", "", text, count=1)
        title = title_from_markdown(text) or folder.rsplit("/", 1)[-1]
        result = self.pages.create(
            principal, space.key, title, text, parent_id=parent_id, message="Imported"
        )
        if result.page:
            created[folder] = result.page.id

    def _ensure_folder(
        self, principal: Principal, space: Space, folder: str, created: dict[str, str]
    ) -> str:
        if folder in created:
            return created[folder]
        parent = folder.rsplit("/", 1)[0] if "/" in folder else None
        parent_id = self._ensure_folder(principal, space, parent, created) if parent else None
        title = folder.rsplit("/", 1)[-1]
        result = self.pages.create(
            principal, space.key, title, f"# {title}\n\n::toc\n", parent_id=parent_id
        )
        if result.page is None:
            raise ValidationError("folder pages need review in this space")
        created[folder] = result.page.id
        return result.page.id
