"""Attachments (F7), draw.io diagrams (F8) and comments (F11)."""

from __future__ import annotations

import mimetypes
import re
from dataclasses import dataclass

from app.core.acl import Acl
from app.core.base import ServiceBase, file_key
from app.core.drawio import is_diagram, parse_pages, to_mxfile_xml
from app.core.errors import (
    ForbiddenError,
    NotFoundError,
    PayloadTooLargeError,
    ValidationError,
)
from app.core.ids import new_id
from app.core.models import (
    Attachment,
    Comment,
    IndexJob,
    PresignedUpload,
    Principal,
    Role,
    Scope,
    StoredBlob,
)
from app.core.views import AttachmentView, CommentView, DiagramView

_NAME_RE = re.compile(r"^[\w][\w .()+\-]{0,199}$", re.UNICODE)
SNAPSHOT_SUFFIX = ".preview.svg"
# Content types that are safe to show inline in the browser. Everything else downloads.
INLINE_TYPES = frozenset(
    {"image/png", "image/jpeg", "image/gif", "image/webp", "application/pdf", "text/plain"}
)


def attachment_view(a: Attachment) -> AttachmentView:
    return AttachmentView(
        page_id=a.page_id,
        name=a.name,
        size=a.size,
        content_type=a.content_type,
        version=a.version,
        created_at=a.created_at,
        created_by=a.created_by,
        is_diagram=is_diagram(a.name),
    )


def comment_view(c: Comment) -> CommentView:
    return CommentView(
        **c.model_dump(exclude={"author_name"}), author_name=c.author_name or c.author
    )


def valid_name(name: str) -> str:
    name = name.strip().replace("\\", "/").rsplit("/", 1)[-1]
    if not _NAME_RE.match(name) or ".." in name:
        raise ValidationError("invalid file name (letters, digits, space, . ( ) + - _ only)")
    return name


def guess_type(name: str, given: str | None = None) -> str:
    if name.lower().endswith((".drawio", ".xml")):
        return "application/xml"
    if name.lower().endswith(".svg"):
        return "image/svg+xml"
    return given or mimetypes.guess_type(name)[0] or "application/octet-stream"


@dataclass(frozen=True)
class Download:
    attachment: AttachmentView
    data: bytes | None
    redirect_url: str | None
    inline: bool


class AttachmentService(ServiceBase):
    def list_attachments(self, principal: Principal, page_id: str) -> list[AttachmentView]:
        self._page_for(principal, page_id, Role.VIEWER)
        items = sorted(self.store.list_attachments(page_id), key=lambda a: a.name.lower())
        return [attachment_view(a) for a in items if not a.name.endswith(SNAPSHOT_SUFFIX)]

    def upload(
        self,
        principal: Principal,
        page_id: str,
        name: str,
        data: bytes,
        content_type: str | None = None,
    ) -> AttachmentView:
        self._page_for(principal, page_id, Role.EDITOR)
        Acl.require_scope(principal, Scope.WRITE)
        name = valid_name(name)
        self._check_size(len(data))
        if is_diagram(name):
            parse_pages(to_mxfile_xml(name, data))  # reject broken diagrams early
        blob = self.deps.blobs.put(file_key(page_id, name), data, guess_type(name, content_type))
        return attachment_view(self._record(principal, page_id, name, blob))

    def presign(
        self, principal: Principal, page_id: str, name: str, content_type: str | None, size: int
    ) -> PresignedUpload | None:
        """Direct-to-storage upload (AWS). None means: use the multipart upload endpoint."""
        self._page_for(principal, page_id, Role.EDITOR)
        Acl.require_scope(principal, Scope.WRITE)
        name = valid_name(name)
        self._check_size(size)
        return self.deps.blobs.presign_put(
            file_key(page_id, name), guess_type(name, content_type), size
        )

    def complete(self, principal: Principal, page_id: str, name: str) -> AttachmentView:
        """Record an attachment after a presigned upload finished."""
        self._page_for(principal, page_id, Role.EDITOR)
        Acl.require_scope(principal, Scope.WRITE)
        name = valid_name(name)
        blob = self.deps.blobs.head(file_key(page_id, name))
        if blob is None:
            raise NotFoundError("upload not found")
        if blob.size > self.settings.max_attachment_bytes:
            self.deps.blobs.delete(file_key(page_id, name))
            raise PayloadTooLargeError("attachment is larger than the configured limit")
        return attachment_view(self._record(principal, page_id, name, blob))

    def _check_size(self, size: int) -> None:
        if size > self.settings.max_attachment_bytes:
            limit = self.settings.max_attachment_bytes // (1024 * 1024)
            raise PayloadTooLargeError(f"attachments are limited to {limit} MB")

    def _record(
        self, principal: Principal, page_id: str, name: str, blob: StoredBlob
    ) -> Attachment:
        previous = self.store.get_attachment(page_id, name)
        attachment = Attachment(
            page_id=page_id,
            name=name,
            size=blob.size,
            content_type=blob.content_type,
            version=(previous.version + 1) if previous else 1,
            blob_ref=blob.ref,
            created_at=self.clock.now(),
            created_by=principal.actor,
        )
        self.store.put_attachment(attachment)
        return attachment

    def download(
        self, principal: Principal, page_id: str, name: str, version_ref: str | None = None
    ) -> Download:
        self._page_for(principal, page_id, Role.VIEWER)
        attachment = self.store.get_attachment(page_id, name)
        if attachment is None:
            raise NotFoundError("attachment not found")
        inline = attachment.content_type in INLINE_TYPES
        key = file_key(page_id, name)
        url = self.deps.blobs.presign_get(key, version_ref, None if inline else name)
        data = None if url else self.deps.blobs.get(key, version_ref)
        return Download(attachment_view(attachment), data, url, inline)

    def versions(self, principal: Principal, page_id: str, name: str) -> list[StoredBlob]:
        self._page_for(principal, page_id, Role.VIEWER)
        return self.deps.blobs.list_versions(file_key(page_id, name))

    def delete(self, principal: Principal, page_id: str, name: str) -> None:
        self._page_for(principal, page_id, Role.EDITOR)
        Acl.require_scope(principal, Scope.WRITE)
        if self.store.get_attachment(page_id, name) is None:
            raise NotFoundError("attachment not found")
        self.store.delete_attachment(page_id, name)
        self.deps.blobs.delete(file_key(page_id, name))

    # ---------------------------------------------------------------- diagrams

    def get_diagram(self, principal: Principal, page_id: str, filename: str) -> DiagramView:
        self._page_for(principal, page_id, Role.VIEWER)
        attachment = self.store.get_attachment(page_id, filename)
        if attachment is None or not is_diagram(filename):
            raise NotFoundError("diagram not found")
        xml = to_mxfile_xml(filename, self.deps.blobs.get(file_key(page_id, filename)))
        pages = parse_pages(xml)
        return DiagramView(
            page_id=page_id,
            filename=filename,
            version=attachment.version,
            xml=xml,
            text="\n\n".join(f"## {p.name}\n{p.text}" for p in pages),
            pages=[p.name for p in pages],
        )

    def put_diagram(
        self, principal: Principal, page_id: str, filename: str, xml: str, svg: str | None = None
    ) -> DiagramView:
        """Save edited diagram XML (+ optional SVG snapshot) as new attachment versions."""
        page, _, _ = self._page_for(principal, page_id, Role.EDITOR)
        Acl.require_scope(principal, Scope.WRITE)
        filename = valid_name(filename)
        if not is_diagram(filename):
            raise ValidationError(
                "diagram files must end in .drawio, .xml, .drawio.svg or .drawio.png"
            )
        if filename.lower().endswith(".png"):
            raise ValidationError("save edited .drawio.png diagrams under a .drawio name")
        data = (svg if filename.lower().endswith(".svg") and svg else xml).encode("utf-8")
        parse_pages(to_mxfile_xml(filename, data))
        self._check_size(len(data))
        blob = self.deps.blobs.put(file_key(page_id, filename), data, guess_type(filename))
        self._record(principal, page_id, filename, blob)
        if svg and not filename.lower().endswith(".svg"):
            snap = self.deps.blobs.put(
                file_key(page_id, filename + SNAPSHOT_SUFFIX), svg.encode("utf-8"), "image/svg+xml"
            )
            self._record(principal, page_id, filename + SNAPSHOT_SUFFIX, snap)
        self.deps.queue.enqueue(IndexJob(page_id=page_id, version=page.version, force=True))
        return self.get_diagram(principal, page_id, filename)


class CommentService(ServiceBase):
    def list_comments(self, principal: Principal, page_id: str) -> list[CommentView]:
        self._page_for(principal, page_id, Role.VIEWER)
        return [comment_view(c) for c in self.store.list_comments(page_id)]

    def add(
        self, principal: Principal, page_id: str, text: str, anchor_text: str | None = None
    ) -> CommentView:
        self._page_for(principal, page_id, Role.VIEWER)
        Acl.require_scope(principal, Scope.WRITE)
        text = text.strip()
        if not text:
            raise ValidationError("comment text is required")
        if len(text) > 10_000:
            raise ValidationError("comment is too long")
        now = self.clock.now()
        comment = Comment(
            id=new_id(),
            page_id=page_id,
            author=principal.actor,
            author_name=principal.display_name or principal.actor,
            text=text,
            anchor_text=(anchor_text or "").strip()[:500] or None,
            created_at=now,
            updated_at=now,
        )
        self.store.put_comment(comment)
        return comment_view(comment)

    def set_resolved(
        self, principal: Principal, page_id: str, comment_id: str, resolved: bool
    ) -> CommentView:
        _, _, role = self._page_for(principal, page_id, Role.VIEWER)
        Acl.require_scope(principal, Scope.WRITE)
        comment = self._comment(page_id, comment_id)
        if comment.author != principal.actor and role.rank < Role.EDITOR.rank:
            raise ForbiddenError("only the author or an editor can resolve a comment")
        comment.resolved = resolved
        comment.updated_at = self.clock.now()
        self.store.put_comment(comment)
        return comment_view(comment)

    def delete(self, principal: Principal, page_id: str, comment_id: str) -> None:
        _, _, role = self._page_for(principal, page_id, Role.VIEWER)
        Acl.require_scope(principal, Scope.WRITE)
        comment = self._comment(page_id, comment_id)
        if comment.author != principal.actor and role is not Role.ADMIN:
            raise ForbiddenError("only the author or a space admin can delete a comment")
        self.store.delete_comment(page_id, comment_id)

    def _comment(self, page_id: str, comment_id: str) -> Comment:
        comment = self.store.get_comment(page_id, comment_id)
        if comment is None:
            raise NotFoundError("comment not found")
        return comment
