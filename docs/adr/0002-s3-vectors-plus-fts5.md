# 0002. S3 Vectors plus an FTS5 file in S3 for search on AWS

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Hybrid search needs BM25 keyword search and vector similarity, filtered by space, at about 2,000 pages and 3,000 searches a month, for a budget of about ₹200 a month. OpenSearch (Serverless or managed), Kendra and RDS with pgvector all have a monthly floor far above the budget. Principle 4 forbids always-on resources.

## Decision

- **Semantic:** Amazon S3 Vectors (a vector bucket and an index with 1024 dimensions, cosine distance, filterable `space_id`, `page_id`, `labels`; non-filterable `text`, `title`, `path`). Queries pass a `space_id $in [...]` filter built from the caller's readable spaces.
- **Keyword:** an SQLite FTS5 database stored as one object, `index/fts.sqlite`, in the content bucket. The API Lambda downloads it to `/tmp`, re-checks its ETag at most every 60 s (`WIKI_FTS_REFRESH_SECONDS`) and queries it locally. Only the indexer writes it, with a conditional put (`If-Match` on the ETag) so a concurrent writer cannot overwrite a newer file.
- Results from both are merged with reciprocal rank fusion (k = 60) in core.
- Locally the same `Index` port is implemented with FTS5 and sqlite-vec inside `wiki.db`.

## Consequences

- Pay-per-use cost of cents per month at the design load.
- Keyword results can lag writes by up to the refresh interval plus indexing time.
- The FTS file grows with content; at around a few hundred MB the download on cold start becomes noticeable and a different keyword store would be needed.
- The Lambda Python runtime's `sqlite3` must support FTS5; the adapter checks at start-up and falls back to a bundled SQLite build if it does not.
- S3 Vectors CloudFormation support and moto support are newer than the rest of the stack; contract tests use a fake for `query_vectors`.
