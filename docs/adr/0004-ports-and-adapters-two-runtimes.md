# 0004. Ports and adapters with two runtimes

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

The wiki must run free on a laptop and serverless on AWS, with the same behaviour. Maintaining two applications would let them drift; abstracting at the framework level would leak infrastructure details into business logic.

## Decision

The domain logic in `app/core` depends only on `Protocol`s in `app/ports.py` (`Store`, `BlobStore`, `Index`, `Embedder`, `LLM`, `Queue`, `Auth`). `app/adapters/local` (SQLite, files, FTS5 + sqlite-vec, fastembed, a worker thread, argon2 sessions) and `app/adapters/aws` (DynamoDB, S3, S3 Vectors + FTS-in-S3, Bedrock, SQS, Cognito) implement them. `WIKI_RUNTIME=local|aws` selects the adapters in `app/wiring.py`. `import-linter` forbids core from importing adapters, boto3, sqlite3, LLM SDKs, FastAPI or httpx, and forbids the two adapter packages from importing each other.

## Consequences

- Every port has a contract test suite run against all adapters, so the runtimes cannot silently diverge.
- Core is fast to test with local adapters in a temp folder.
- Some features must be expressed in the lowest common denominator of both backends (for example atomic page commits are a SQLite transaction locally and a DynamoDB transaction on AWS).
- Embedding dimensions differ (384 locally, 1024 on AWS); moving content between runtimes needs a re-embed.
