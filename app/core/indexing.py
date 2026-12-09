"""The index job: chunk → embed → upsert (principle 3: one writer, async).

Idempotent per (page_id, version): a job for a version that is already indexed is a no-op
unless ``force`` is set (diagram or label edits).
"""

from __future__ import annotations

import structlog

from app.core.acl import Acl
from app.core.base import ServiceBase, file_key
from app.core.chunker import PageContext, chunk_page
from app.core.drawio import DiagramPage, extract_text
from app.core.errors import WikiError
from app.core.markdown import drawio_refs
from app.core.models import IndexJob, Principal

log = structlog.get_logger(__name__)


class IndexingService(ServiceBase):
    def handle(self, job: IndexJob) -> None:
        index = self.deps.index
        if job.op == "delete":
            index.delete(job.page_id)
            log.info("index.deleted", page_id=job.page_id)
            return
        page = self.store.get_page(job.page_id)
        if page is None:
            index.delete(job.page_id)
            return
        indexed = index.indexed_version(page.id)
        if indexed is not None and indexed >= page.version and not job.force:
            log.info("index.skip", page_id=page.id, version=page.version)
            return
        space = self._space_by_id(page.space_id)
        markdown = self._read_markdown(page)
        ctx = PageContext(page.id, space.id, space.name, page.title, page.version, page.labels)
        chunks = chunk_page(ctx, markdown, self._diagrams(page.id, markdown))
        vectors: list[list[float]] = []
        batch = self.settings.embed_batch_size
        for start in range(0, len(chunks), batch):
            vectors.extend(
                self.deps.embedder.embed([c.text for c in chunks[start : start + batch]])
            )
        index.upsert(page.id, page.version, chunks, vectors)
        log.info("index.upserted", page_id=page.id, version=page.version, chunks=len(chunks))

    def _diagrams(self, page_id: str, markdown: str) -> list[tuple[str, DiagramPage]]:
        result: list[tuple[str, DiagramPage]] = []
        for ref in drawio_refs(markdown):
            if self.store.get_attachment(page_id, ref.filename) is None:
                continue
            try:
                data = self.deps.blobs.get(file_key(page_id, ref.filename))
                result.extend((ref.filename, p) for p in extract_text(ref.filename, data))
            except WikiError as exc:
                log.warning(
                    "index.diagram_unreadable",
                    page_id=page_id,
                    file=ref.filename,
                    error=exc.message,
                )
        return result

    def reindex_all(self, principal: Principal) -> int:
        """Enqueue a forced job for every page (admin). Used after a model/dims change."""
        Acl.require_admin(principal)
        count = 0
        for space in self.store.list_spaces():
            for page in self.store.list_pages(space.id):
                self.deps.queue.enqueue(IndexJob(page_id=page.id, version=page.version, force=True))
                count += 1
        return count
