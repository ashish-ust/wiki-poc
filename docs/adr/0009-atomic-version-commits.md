# 0009. Atomic version commits with optimistic locking

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

A publish changes the page metadata (title, version, updated time) and adds a version record. If these were written separately, a crash or a concurrent save could leave a page pointing at a version that does not exist or silently overwrite someone else's edit (F6).

## Decision

The `Store` port has `create_page(page, version)` and `commit_version(page, version, expected_version)`, which write the page and its version record together and fail with `ConflictError` if the stored version is not `expected_version`. Locally this is one SQLite `BEGIN IMMEDIATE` transaction; on AWS a DynamoDB `TransactWriteItems` with a condition on the page's version. The Markdown blob is written first (an orphaned blob is harmless); links and the index job follow the commit. Metadata-only changes (`parent_id`, `position`, `labels`) use `update_page_meta`.

## Consequences

- Clients send `base_version`; a stale one gets 409 with both versions so the UI can show a merge.
- No lost updates, without long-held locks; the editing lock (60 s heartbeat) is only advisory.
- Every adapter must pass the same conflict tests in the contract suite.
