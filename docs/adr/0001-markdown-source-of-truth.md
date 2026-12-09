# 0001. Markdown is the source of truth for page content

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Pages need a rich editor, but the content must stay portable, diffable, exportable and readable by AI agents. Storing the editor's internal JSON (ProseMirror documents) or HTML would tie the content to one editor and make diffs, exports and agent edits awkward. Search indexes, vectors and backlinks need to be rebuildable after schema or model changes.

## Decision

Store every page version as a Markdown file (GitHub-flavoured Markdown plus a small directive dialect: `:::info|note|warning|tip|expand`, `::drawio[...]`, `::toc`, `::status[...]`, fenced `mermaid`, `[[Page title]]` links). The blob store keeps one object per version (`content/{space}/{page}/page.md`); the store keeps metadata and a reference to the blob of each version. Everything else - FTS rows, vectors, backlinks, diagram text - is derived from the Markdown and can be rebuilt (`wiki-admin reindex`, `make reembed`).

## Consequences

- Exports are just the stored files; imports accept plain Markdown folders.
- Agents read and write Markdown through MCP, and `update_page` can append or replace a section without understanding editor internals.
- Diffs between versions are text diffs.
- The editor must round-trip the dialect losslessly; this is covered by property tests (see [0012](0012-tiptap-single-renderer.md)).
- Features that Markdown cannot express (for example inline comment ranges) are stored as metadata anchored by quoted text, which can drift when text changes.
