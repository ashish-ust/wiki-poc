"""Markdown helpers for the source-of-truth format: GFM plus wiki directives.

Directives (see docs/ARCHITECTURE.md#markdown-dialect):

* container: ``:::info`` / ``:::note`` / ``:::warning`` / ``:::tip`` /
  ``:::expand{title="…"}`` … ``:::``
* leaf: ``::drawio[file.drawio]{page=1 height=520}``, ``::toc``
* inline: ``::status[DONE]{color=green}``
* wiki links: ``[[Page title]]`` or ``[[Page title|label]]``

This module is a line scanner that understands fenced code blocks. It never renders HTML.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field

from markdown_it import MarkdownIt

from app.core.ids import slugify

FENCE_RE = re.compile(r"^(\s{0,3})(`{3,}|~{3,})(.*)$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
CONTAINER_OPEN_RE = re.compile(r"^:::(\w+)(\{.*\})?\s*$")
CONTAINER_CLOSE_RE = re.compile(r"^:::\s*$")
LEAF_DIRECTIVE_RE = re.compile(r"^::(\w+)(?:\[([^\]]*)\])?(\{.*\})?\s*$")
INLINE_STATUS_RE = re.compile(r"::status\[([^\]]*)\](\{[^}]*\})?")
WIKI_LINK_RE = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]")
PAGE_HREF_RE = re.compile(r"\]\((?:/wiki)?/pages/([0-9a-z]{26})(?:#[^)]*)?\)")
ATTR_RE = re.compile(r'(\w+)=(?:"([^"]*)"|(\S+))')

CONTAINER_KINDS = frozenset({"info", "note", "warning", "tip", "expand"})


def parse_attrs(raw: str | None) -> dict[str, str]:
    """Parse ``{a=1 b="two words"}`` into a dict."""
    if not raw:
        return {}
    inner = raw.strip()[1:-1]
    return {
        m.group(1): m.group(2) if m.group(2) is not None else m.group(3)
        for m in ATTR_RE.finditer(inner)
    }


@dataclass(frozen=True)
class Line:
    number: int
    text: str
    in_code: bool


def iter_lines(markdown: str) -> Iterator[Line]:
    """Yield lines with a flag telling whether they sit inside a fenced code block."""
    fence: str | None = None
    for number, text in enumerate(markdown.splitlines()):
        match = FENCE_RE.match(text)
        if fence is None and match:
            fence = match.group(2)[0] * len(match.group(2))
            yield Line(number, text, True)
            continue
        if fence is not None:
            stripped = text.strip()
            if stripped.startswith(fence) and set(stripped) <= {fence[0]}:
                fence = None
            yield Line(number, text, True)
            continue
        yield Line(number, text, False)


@dataclass(frozen=True)
class Heading:
    level: int
    text: str
    slug: str
    line: int


def headings(markdown: str) -> list[Heading]:
    """Headings with GitHub-style unique slugs (``a``, ``a-1``, ``a-2``)."""
    seen: dict[str, int] = {}
    result: list[Heading] = []
    for line in iter_lines(markdown):
        if line.in_code:
            continue
        match = HEADING_RE.match(line.text)
        if not match:
            continue
        text = inline_to_text(match.group(2))
        base = slugify(text)
        count = seen.get(base, 0)
        seen[base] = count + 1
        slug = base if count == 0 else f"{base}-{count}"
        result.append(Heading(len(match.group(1)), text, slug, line.number))
    return result


@dataclass
class Section:
    heading: Heading | None
    lines: list[str] = field(default_factory=list)


def split_sections(markdown: str) -> list[Section]:
    """Split at every heading. The first section (before any heading) has ``heading=None``."""
    heads = {h.line: h for h in headings(markdown)}
    sections: list[Section] = [Section(None)]
    for number, text in enumerate(markdown.splitlines()):
        if number in heads:
            sections.append(Section(heads[number]))
        sections[-1].lines.append(text)
    return sections


def replace_section(markdown: str, heading_text: str, new_body: str) -> str | None:
    """Replace the body under ``heading_text`` (up to the next heading of the same or a
    higher level). Returns None if the heading is not found."""
    lines = markdown.splitlines()
    heads = headings(markdown)
    target = next(
        (h for h in heads if h.text.strip().lower() == heading_text.strip().lower()), None
    )
    if target is None:
        return None
    end = len(lines)
    for h in heads:
        if h.line > target.line and h.level <= target.level:
            end = h.line
            break
    body = new_body.strip("\n").splitlines()
    new_lines = [*lines[: target.line + 1], "", *body, "", *lines[end:]]
    return _normalise_blank_lines("\n".join(new_lines)) + "\n"


def _normalise_blank_lines(text: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", text).strip("\n")


def wiki_link_titles(markdown: str) -> list[str]:
    titles: list[str] = []
    for line in iter_lines(markdown):
        if line.in_code:
            continue
        titles.extend(m.group(1).strip() for m in WIKI_LINK_RE.finditer(line.text))
    return list(dict.fromkeys(titles))


def page_id_links(markdown: str) -> list[str]:
    ids: list[str] = []
    for line in iter_lines(markdown):
        if not line.in_code:
            ids.extend(PAGE_HREF_RE.findall(line.text))
    return list(dict.fromkeys(ids))


@dataclass(frozen=True)
class DiagramRef:
    filename: str
    attrs: dict[str, str]


def drawio_refs(markdown: str) -> list[DiagramRef]:
    refs: list[DiagramRef] = []
    for line in iter_lines(markdown):
        if line.in_code:
            continue
        match = LEAF_DIRECTIVE_RE.match(line.text.strip())
        if match and match.group(1) == "drawio" and match.group(2):
            refs.append(DiagramRef(match.group(2).strip(), parse_attrs(match.group(3))))
    return refs


_md = MarkdownIt("commonmark").enable("strikethrough")


def inline_to_text(text: str) -> str:
    """Strip inline Markdown (emphasis, links, code) to plain text."""
    text = INLINE_STATUS_RE.sub(lambda m: m.group(1), text)
    text = WIKI_LINK_RE.sub(lambda m: m.group(2) or m.group(1), text)
    tokens = _md.parseInline(text)
    parts: list[str] = []
    for token in tokens:
        for child in token.children or []:
            if child.type in {"text", "code_inline"}:
                parts.append(child.content)
            elif child.type in {"softbreak", "hardbreak"}:
                parts.append(" ")
            elif child.type == "image":
                parts.append(child.content)
    return "".join(parts).strip()


def to_plain_text(markdown: str) -> str:
    """Readable plain text for indexing: syntax removed, code kept, directives explained."""
    out: list[str] = []
    for line in iter_lines(markdown):
        text = line.text
        if line.in_code:
            if not FENCE_RE.match(text):
                out.append(text)
            continue
        out.append(_plain_line(text))
    return _normalise_blank_lines("\n".join(out))


def _plain_line(text: str) -> str:
    stripped = text.strip()
    if CONTAINER_CLOSE_RE.match(stripped):
        return ""
    container = CONTAINER_OPEN_RE.match(stripped)
    if container:
        title = parse_attrs(container.group(2)).get("title")
        return f"{container.group(1).capitalize()}: {title}" if title else ""
    leaf = LEAF_DIRECTIVE_RE.match(stripped)
    if leaf:
        if leaf.group(1) == "drawio":
            return f"Diagram: {leaf.group(2) or ''}"
        return ""
    heading = HEADING_RE.match(stripped)
    if heading:
        return inline_to_text(heading.group(2))
    if re.match(r"^\|?\s*:?-{3,}", stripped):
        return ""
    stripped = re.sub(r"^(\s*[-*+]|\s*\d+[.)])\s+(\[[ xX]\]\s+)?", "", stripped)
    stripped = re.sub(r"^>\s?", "", stripped)
    if stripped.startswith("|"):
        cells = [inline_to_text(c) for c in stripped.strip("|").split("|")]
        return " | ".join(c for c in cells if c)
    return inline_to_text(stripped)


def title_from_markdown(markdown: str) -> str | None:
    """The first level-1 heading, if any (used by imports)."""
    for h in headings(markdown):
        if h.level == 1:
            return h.text
    return None
