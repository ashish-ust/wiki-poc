---
name: data-ops
description: Use when the user wants to export, back up, import or re-embed wiki content - "export everything", "import my notes folder", "re-embed after changing the embedder", /data-ops. Always backs up first and asks for confirmation before changing data.
---

# Data operations

Environment: `local` (default), `dev` or `prod`. For `dev`/`prod` the `wiki-personal` profile is used. Always confirm before any write; for `prod`, confirm twice.

## Export (read-only)

`make export ENV=<env>` writes one Markdown zip per space into `./exports/` (gitignored). Each page is `{KEY}/{path}/index.md` with a `<!-- wiki:{...} -->` metadata header, attachments under `_attachments/`, and `space.json`.

## Import

1. **Back up first:** `make export ENV=<env>` and tell the user where the zips are.
2. Inspect the source (folder or zip): count `.md` files, folders become parent pages, check for duplicate titles in the target space.
3. Confirm the target space key exists (`list_spaces`) and ask the user to approve.
4. `make import ENV=<env> SPACE=<KEY> SRC=<path>`.
5. Pages are indexed asynchronously; for `local` check search after a few seconds.

## Re-embed

Needed after changing the embedder or its dimensions (for example moving content from local fastembed 384-d to AWS Titan 1024-d), or after an index corruption.

1. Back up (`make export`).
2. Explain the cost: on AWS every chunk is a Titan embedding call (cheap but not free) and an S3 Vectors write.
3. Confirm, then `make reembed ENV=<env>`. Locally, `uv run wiki-admin reindex` does the same synchronously.

## Restore a single page

Prefer the product feature: version history → restore (creates a new version). Bucket/table point-in-time restores are in docs/RUNBOOK.md and docs/DEPLOYMENT.md; never run them without explicit approval.

## Report

What ran, counts (spaces, pages, attachments), backup location, and any errors.
