"""Split a page into retrieval chunks.

Rules (docs/PROJECT_CONTEXT.md §7): split by heading, ~500 tokens per chunk, 50 tokens of
overlap. Tokens are approximated as 0.75 words. Every chunk carries the citation path
``Space › Page › Heading`` and the heading anchor.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.core.drawio import DiagramPage
from app.core.markdown import split_sections, to_plain_text
from app.core.models import Chunk

WORDS_PER_TOKEN = 0.75
CHUNK_TOKENS = 500
OVERLAP_TOKENS = 50
SEP = " › "


def approx_tokens(text: str) -> int:
    return round(len(text.split()) / WORDS_PER_TOKEN)


@dataclass(frozen=True)
class PageContext:
    page_id: str
    space_id: str
    space_name: str
    title: str
    version: int
    labels: Sequence[str] = ()


def _windows(words: list[str], size: int, overlap: int) -> list[list[str]]:
    if len(words) <= size:
        return [words]
    step = max(1, size - overlap)
    result = []
    for start in range(0, len(words), step):
        result.append(words[start : start + size])
        if start + size >= len(words):
            break
    return result


def chunk_page(
    ctx: PageContext,
    markdown: str,
    diagrams: Sequence[tuple[str, DiagramPage]] = (),
    *,
    chunk_tokens: int = CHUNK_TOKENS,
    overlap_tokens: int = OVERLAP_TOKENS,
) -> list[Chunk]:
    size = max(1, int(chunk_tokens * WORDS_PER_TOKEN))
    overlap = int(overlap_tokens * WORDS_PER_TOKEN)
    pieces: list[tuple[str, str, str]] = []  # (heading trail, anchor, text)
    trail: list[tuple[int, str]] = []
    for section in split_sections(markdown):
        anchor = ""
        if section.heading is not None:
            level = section.heading.level
            trail = [t for t in trail if t[0] < level] + [(level, section.heading.text)]
            anchor = section.heading.slug
        text = to_plain_text("\n".join(section.lines))
        if not text.strip():
            continue
        heading_path = SEP.join(t[1] for t in trail)
        for window in _windows(text.split(), size, overlap):
            pieces.append((heading_path, anchor, " ".join(window)))
    for filename, diagram in diagrams:
        if diagram.text.strip():
            title = f"Diagram: {filename} / {diagram.name}"
            pieces.append((title, "", f"{title}\n{diagram.text}"))
    return [_chunk(ctx, n, *piece) for n, piece in enumerate(pieces)]


def _chunk(ctx: PageContext, n: int, heading_path: str, anchor: str, text: str) -> Chunk:
    path = SEP.join(p for p in (ctx.space_name, ctx.title, heading_path) if p)
    return Chunk(
        id=f"{ctx.page_id}:{ctx.version}:{n}",
        page_id=ctx.page_id,
        space_id=ctx.space_id,
        version=ctx.version,
        n=n,
        title=ctx.title,
        path=path,
        anchor=anchor,
        text=text,
        labels=list(ctx.labels),
    )
