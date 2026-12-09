"""draw.io file handling: unwrap any supported container to mxfile XML and extract text.

Supported inputs: ``.drawio`` / ``.xml`` (mxfile or bare mxGraphModel, plain or compressed),
``.drawio.svg`` (mxfile in the root ``content`` attribute) and ``.drawio.png`` (mxfile in a
``tEXt``/``zTXt``/``iTXt`` chunk with keyword ``mxfile``).
"""

from __future__ import annotations

import base64
import html
import re
import struct
import zlib
from dataclasses import dataclass
from urllib.parse import quote, unquote
from xml.etree.ElementTree import Element

from defusedxml import ElementTree as SafeET

from app.core.errors import ValidationError

DIAGRAM_EXTENSIONS = (".drawio", ".xml", ".drawio.svg", ".drawio.png")
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def is_diagram(filename: str) -> bool:
    return filename.lower().endswith(DIAGRAM_EXTENSIONS)


def strip_html(value: str) -> str:
    text = _TAG_RE.sub(" ", value.replace("<br>", "\n"))
    return _WS_RE.sub(" ", html.unescape(text)).strip()


MAX_INFLATED_BYTES = 8 * 1024 * 1024


def _bounded_decompress(data: bytes, wbits: int = zlib.MAX_WBITS) -> bytes:
    """Decompress at most MAX_INFLATED_BYTES; larger output is a decompression bomb."""
    try:
        decompressor = zlib.decompressobj(wbits)
        out = decompressor.decompress(data, MAX_INFLATED_BYTES)
    except zlib.error as exc:
        raise ValidationError("diagram data is not valid deflate data") from exc
    if decompressor.unconsumed_tail:
        raise ValidationError("diagram is too large once decompressed")
    return out


def inflate(data: str) -> str:
    """Decode a compressed draw.io diagram body: base64 → raw deflate → URI-decode."""
    raw = _bounded_decompress(base64.b64decode(data), -15)
    return unquote(raw.decode("utf-8"))


def deflate(xml: str) -> str:
    """Inverse of :func:`inflate` (used by tests and for compact storage)."""
    compressor = zlib.compressobj(9, zlib.DEFLATED, -15)
    raw = compressor.compress(quote(xml, safe="~()*!.'").encode("utf-8")) + compressor.flush()
    return base64.b64encode(raw).decode("ascii")


def to_mxfile_xml(filename: str, data: bytes) -> str:
    """Return the mxfile (or mxGraphModel) XML stored in any supported container."""
    name = filename.lower()
    if name.endswith(".png"):
        return _xml_from_png(data)
    text = data.decode("utf-8-sig")
    if name.endswith(".svg") or text.lstrip().startswith("<svg"):
        root = SafeET.fromstring(text)
        content = root.get("content")
        if not content:
            raise ValidationError("SVG has no embedded draw.io diagram")
        return str(content)
    return text


def _xml_from_png(data: bytes) -> str:
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValidationError("not a PNG file")
    pos = 8
    while pos + 8 <= len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        ctype = data[pos + 4 : pos + 8]
        body = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype not in (b"tEXt", b"zTXt", b"iTXt"):
            continue
        keyword, _, rest = body.partition(b"\x00")
        if keyword != b"mxfile":
            continue
        if ctype == b"zTXt":
            rest = _bounded_decompress(rest[1:])
        elif ctype == b"iTXt":
            flag, _method = rest[0], rest[1]
            rest = rest[2:].split(b"\x00", 2)[2]
            if flag:
                rest = _bounded_decompress(rest)
        return unquote(rest.decode("utf-8"))
    raise ValidationError("PNG has no embedded draw.io diagram")


@dataclass(frozen=True)
class DiagramPage:
    name: str
    labels: list[str]
    edges: list[str]

    @property
    def text(self) -> str:
        parts = [*self.labels]
        if self.edges:
            parts.append("Connections: " + "; ".join(self.edges))
        return "\n".join(parts)


def parse_pages(xml: str) -> list[DiagramPage]:
    """Parse mxfile/mxGraphModel XML into pages of labels and edges."""
    try:
        root = SafeET.fromstring(xml)
    except Exception as exc:  # defusedxml raises several types
        raise ValidationError(f"invalid draw.io XML: {exc}") from exc
    if root.tag == "mxGraphModel":
        return [_page("Page-1", root)]
    if root.tag != "mxfile":
        raise ValidationError(f"unexpected root element <{root.tag}>")
    pages: list[DiagramPage] = []
    for index, diagram in enumerate(root.findall("diagram"), start=1):
        name = diagram.get("name") or f"Page-{index}"
        model = diagram.find("mxGraphModel")
        if model is None and (diagram.text or "").strip():
            model = SafeET.fromstring(inflate((diagram.text or "").strip()))
        if model is not None:
            pages.append(_page(name, model))
    return pages


def _page(name: str, model: Element) -> DiagramPage:
    labels: dict[str, str] = {}
    edges: list[tuple[str, str, str]] = []
    for element in model.iter():
        cell, label = _cell_and_label(element)
        if cell is None:
            continue
        cell_id = element.get("id") or cell.get("id") or ""
        if cell.get("edge") == "1":
            edges.append((cell.get("source", ""), cell.get("target", ""), label))
        elif label:
            labels[cell_id] = label
    rendered = []
    for source, target, label in edges:
        if not (source or target):
            continue
        text = f"{labels.get(source, '?')} → {labels.get(target, '?')}"
        rendered.append(f"{text} ({label})" if label else text)
    return DiagramPage(name, list(dict.fromkeys(labels.values())), rendered)


def _cell_and_label(element: Element) -> tuple[Element | None, str]:
    if element.tag == "mxCell":
        return element, strip_html(element.get("value", ""))
    if element.tag in {"UserObject", "object"}:
        inner = element.find("mxCell")
        return inner, strip_html(element.get("label", ""))
    return None, ""


def extract_text(filename: str, data: bytes) -> list[DiagramPage]:
    return parse_pages(to_mxfile_xml(filename, data))
