# 0012. TipTap as the single Markdown renderer

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Pages are written in a TipTap editor and also displayed read-only. A separate server-side or client-side Markdown-to-HTML renderer would have to reproduce every directive exactly as the editor does, and two renderers drift.

## Decision

The web app renders pages with the same TipTap schema as the editor, in read-only mode, using `@tiptap/markdown` with custom extensions for each directive (panels, expand, status, TOC, draw.io, Mermaid, wiki links). The server never renders Markdown to HTML; it only parses Markdown for indexing, links and sections (`app/core/markdown.py`). HTML produced by Mermaid, draw.io or pasted content is sanitised with DOMPurify.

## Consequences

- What you see while editing is what readers see.
- The Markdown round-trip is tested with property tests on the web side.
- Pages are not readable without JavaScript; export to Markdown or print to PDF covers offline needs.
- Server-side features that need structure (sections, headings, anchors) must stay consistent with the editor's slugging, which is covered by tests on both sides.
