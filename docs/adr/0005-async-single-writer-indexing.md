# 0005. Asynchronous indexing with a single writer

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Indexing (chunking, embedding, vector upserts, FTS updates) is slow compared with saving a page, can fail on provider errors, and the FTS file on AWS cannot tolerate concurrent writers.

## Decision

Publishing stores the page and enqueues an `IndexJob(page_id, version)`. Exactly one writer processes jobs: a single background worker thread locally (`ThreadQueue`, 3 retries) and an SQS-triggered `IndexerFunction` with `ReservedConcurrentExecutions: 1` and a DLQ after 3 receives on AWS. Jobs are idempotent: a job is skipped if the index already holds that version or newer, unless `force` is set (used for diagram changes and re-indexing).

## Consequences

- Saves stay fast and do not fail because of embedding or Bedrock problems.
- Search is eventually consistent (seconds locally; seconds to a minute on AWS).
- A failing job is visible in the DLQ and an alarm; it can be redriven.
- Throughput is limited to one writer, which is ample at the design load.
