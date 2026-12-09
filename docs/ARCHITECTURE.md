# Architecture

`wiki` is one Python codebase with two runtimes. The domain logic in `app/core` talks only to **ports** (Python `Protocol`s in `app/ports.py`). Adapters implement the ports for the laptop (`app/adapters/local`) and for serverless AWS (`app/adapters/aws`). `WIKI_RUNTIME=local|aws` selects the adapters at start-up in `app/wiring.py`.

The requirements and their reasons are in [PROJECT_CONTEXT.md](PROJECT_CONTEXT.md). Decisions are recorded in [adr/](adr/).

## Local runtime

```mermaid
flowchart LR
  browser[Browser<br/>React + TipTap<br/>:5173 dev / :8000 built]
  agent[AI agent<br/>Claude Code / Desktop]
  subgraph proc[uvicorn process: app.main:create_app]
    api[FastAPI /api/v1]
    mcp[MCP /mcp<br/>Streamable HTTP]
    core[app/core services]
    worker[ThreadQueue<br/>single index worker]
  end
  stdio[wiki-mcp<br/>stdio process]
  db[(data/wiki.db<br/>SQLite WAL:<br/>tables + FTS5 + sqlite-vec)]
  files[(data/content, data/files<br/>version folders)]
  ollama[Ollama :11434]
  anthropic[Anthropic API<br/>optional]
  fastembed[fastembed<br/>bge-small 384d]

  browser -- cookie session --> api
  agent -- Bearer PAT --> mcp
  agent -- stdio --> stdio
  stdio --> core
  api --> core
  mcp --> core
  core --> db
  core --> files
  core -- IndexJob --> worker
  worker --> fastembed
  worker --> db
  core --> ollama
  core --> anthropic
```

`make local` runs the API with `--reload` and the Vite dev server, which proxies `/api` and `/mcp` to `:8000`. When `web/dist` exists the API also serves the built app itself.

## AWS runtime (ap-south-1)

```mermaid
flowchart LR
  user[Browser] --> cf[CloudFront<br/>CSP headers policy]
  agent[AI agent] -- Bearer PAT --> cf
  cf -- "/* (OAC)" --> site[(S3 site bucket)]
  cf -- "/api/*, /mcp*" --> httpapi[API Gateway HTTP API<br/>throttle 10 rps / burst 20]
  httpapi --> authz[AuthorizerFunction<br/>Cognito JWT or PAT<br/>300 s cache]
  httpapi --> apifn[ApiFunction<br/>FastAPI + MCP via Mangum<br/>arm64]
  apifn --> ddb[(DynamoDB<br/>single table, on-demand)]
  apifn --> content[(S3 content bucket<br/>versioned)]
  apifn --> vec[(S3 Vectors<br/>cosine, 1024d)]
  apifn --> fts[(index/fts.sqlite in S3<br/>cached in /tmp)]
  apifn --> bedrock[Bedrock<br/>Titan Embed V2, Nova Lite, Claude Haiku]
  apifn -- IndexJob --> sqs[SQS + DLQ]
  sqs --> idx[IndexerFunction<br/>reserved concurrency 1]
  idx --> vec
  idx --> fts
  idx --> bedrock
  user -. login .-> cognito[Cognito managed login<br/>PKCE]
```

There is nothing always-on: no VPC, NAT gateway, database server, search cluster or provisioned concurrency ([ADR 0010](adr/0010-serverless-only.md)). Cold starts are accepted.

## Ports

| Port | Purpose | Local adapter | AWS adapter |
|---|---|---|---|
| `Store` | spaces, members, users, pages, versions, drafts, comments, attachments metadata, locks, links, tokens, templates, counters | `SqliteStore` (`adapters/local/sqlite_store.py`) | DynamoDB single table (`adapters/aws/dynamo_store.py`) |
| `BlobStore` | page Markdown versions and attachment bytes, presigned URLs | `FsBlobStore` (`adapters/local/fs_blobs.py`), presign returns `None` (uploads go through the API) | versioned S3 (`adapters/aws/s3_blobs.py`), presigned PUT/GET |
| `Index` | chunk upsert/delete, `keyword` (BM25), `semantic` (cosine), both filtered by space and label | `SqliteIndex`: FTS5 + sqlite-vec in `wiki.db` (`adapters/local/sqlite_index.py`) | S3 Vectors + FTS5 file in S3 (`adapters/aws/s3vectors_index.py`, `fts_s3.py`, `aws_index.py`) |
| `Embedder` | `embed(texts)`, `dims` | fastembed `BAAI/bge-small-en-v1.5` (384), or `HashEmbedder` for tests | Bedrock Titan Text Embeddings V2 (1024, normalized) |
| `LLM` | `complete(system, messages, model, max_tokens)` | `RouterLLM` → Ollama, Anthropic, extractive (`adapters/common/llm.py`) | `RouterLLM` → Bedrock Converse |
| `Queue` | `enqueue(IndexJob)` | `ThreadQueue` (one worker thread, 3 retries) | SQS → indexer Lambda, DLQ after 3 receives |
| `Auth` / `PasswordAuth` | `verify(credentials)` → `Principal`; login/logout/set_password locally | `LocalAuth` (argon2 + `wiki_session` cookie) | Cognito JWT via the authorizer context (`adapters/aws/cognito_auth.py`) |

PATs (`wiki_pat_...`) are verified in core by `TokenService` for both runtimes, so the token logic is shared ([ADR 0006](adr/0006-pats-and-agent-attribution.md)).

The LLM port is a plain completion call: prompts live in `app/core/prompts.py`, not in adapters ([ADR 0007](adr/0007-llm-port-takes-prompts-from-core.md)).

Every port has a contract test suite in `tests/contract/` that runs against every adapter ([TESTING.md](TESTING.md)).

## Ask AI sequence

```mermaid
sequenceDiagram
  participant C as Client (UI / REST / MCP)
  participant A as AskService (core)
  participant S as Store
  participant E as Embedder
  participant I as Index
  participant L as LLM
  C->>A: ask(question, spaces?, model?, history)
  A->>S: memberships + spaces → readable space ids
  A->>A: validate model alias, then charge daily quota (ask:{user}:{day})
  A->>E: embed(query built from question + recent history)
  par keyword
    A->>I: keyword(query, readable spaces, k=20)
  and semantic
    A->>I: semantic(vector, readable spaces, k=20)
  end
  A->>A: reciprocal rank fusion (k=60), keep 8, trim to MAX_CONTEXT_TOKENS
  alt no passages
    A-->>C: "not in the docs" (no LLM call)
  else
    A->>L: complete(SYSTEM_PROMPT, numbered passages + question, max_tokens=800)
    L-->>A: text with [n] markers
    A-->>C: answer + citations (page, anchor, path) + usage + prompt_version
  end
```

## Index sequence

```mermaid
sequenceDiagram
  participant P as PageService.commit
  participant B as BlobStore
  participant S as Store
  participant Q as Queue
  participant W as IndexingService (single writer)
  participant E as Embedder
  participant I as Index
  P->>B: put content/{space}/{page}/page.md → blob ref
  P->>S: commit_version(page, version, expected_version) (atomic)
  P->>S: set_links(page, targets)
  P->>Q: enqueue IndexJob(page_id, version)
  Q->>W: handle(job)
  W->>S: get_page (skip if already indexed at >= version, unless force)
  W->>B: read Markdown + draw.io attachments
  W->>W: chunk_page (≈500 tokens, 50 overlap, heading paths) + diagram chunks
  W->>E: embed in batches of 16
  W->>I: upsert(page_id, version, chunks, vectors) (replaces old chunks)
```

Jobs are idempotent per `(page_id, version)`. Locally the worker retries 3 times; on AWS SQS redrives 3 times and then moves the message to the DLQ ([ADR 0005](adr/0005-async-single-writer-indexing.md)).

## Data model

Core entities are Pydantic models in `app/core/models.py`: `Space`, `Member` (role viewer/editor/admin), `User`, `Page` (`parent_id`, `position`, `version`, `labels`), `PageVersion` (`blob_ref`, `message`, `restored_from`), `Draft` (`owner` = `user:<id>` or `agent:<token-name>`), `Comment`, `Attachment`, `Lock`, `Template`, `Token`, and search types `Chunk`, `ScoredChunk`, `IndexJob`.

- **Sibling order** uses fractional index keys in `Page.position` ([ADR 0008](adr/0008-fractional-index-ordering.md)).
- **Content** is stored as blobs; the store keeps metadata and the blob reference for each version ([ADR 0001](adr/0001-markdown-source-of-truth.md)).
- **Writes** are atomic: `create_page(page, version)` and `commit_version(page, version, expected_version)` write the page row and its version together, and fail with a conflict if the page moved on ([ADR 0009](adr/0009-atomic-version-commits.md)).

### SQLite (local)

`data/wiki.db` (WAL). Each table keeps its record as JSON in a `data` column plus the columns it is queried by.

| Table | Holds |
|---|---|
| `spaces`, `members`, `users` | spaces, roles per space, user profiles |
| `pages`, `versions`, `drafts` | page metadata, version history, per-owner drafts |
| `comments`, `attachments`, `templates`, `links` | comments, attachment metadata, templates, backlinks |
| `locks`, `tokens`, `counters` | edit locks with expiry, PAT hashes, quota and rate-limit counters |
| `credentials`, `sessions` | argon2 password hashes, hashed session ids |
| `chunks`, `chunks_fts`, `index_pages` | search chunks, FTS5 external-content index (BM25), last indexed version per page |
| `chunk_vectors` | sqlite-vec embeddings per chunk |

Blobs live in `data/content/...` and `data/files/...`, one folder per version.

### DynamoDB (AWS)

One on-demand table with `PK`/`SK`, two GSIs, TTL attribute `ttl` and point-in-time recovery. GSI1 is an overloaded list index (labels, children in position order, spaces, users, memberships); GSI2 holds recent changes per space. Every list is a Query; nothing Scans.

| PK | SK | Item |
|---|---|---|
| `SPACE#id` | `META` | space (GSI1: `SPACES` / key) |
| `SPACEKEY#KEY` | `META` | key -> space id (uniqueness) |
| `SPACE#id` | `PAGE#id` | page metadata, as attributes (GSI1: `CHILDREN#space#parent` / position) (GSI2: `RECENT#space` / updatedAt#id) |
| `SPACE#id` | `MEMBER#user` | role (GSI1: `MEMBERSHIPS#user` / space) |
| `SPACE#id` | `TEMPLATE#name` | template |
| `PAGE#id` | `META` | page -> space id pointer |
| `PAGE#id` | `VER#000042` | version record (S3 version id, author, ...) |
| `PAGE#id` | `DRAFT#owner` | draft markdown |
| `PAGE#id` | `COMMENT#ts#id` | comment |
| `PAGE#id` | `ATT#name` | attachment metadata |
| `PAGE#id` | `LOCK` | editing lock (`ttl`) |
| `PAGE#id` | `LABEL#label` | label marker (GSI1: `LABEL#label` / sp#pg) |
| `PAGE#id` | `LINKTO#target` | forward link (to rewrite backlinks) |
| `LINK#target` | `FROM#source` | backlink |
| `USER#id` | `PROFILE` | user profile (GSI1: `USERS` / email) |
| `EMAIL#email` | `USER` | email -> user id (uniqueness, lookups) |
| `USER#id` | `TOKEN#hash` | PAT (hash only) |
| `TOKENHASH#hash` | `TOKEN` | PAT lookup by hash |
| `COUNTER#key` | `COUNTER` | rate-limit / quota counter (`ttl`) |

The attribute layout and the transactions (`create_page` and `commit_version` use TransactWriteItems) are in `app/adapters/aws/dynamo_store.py`.

S3 layout: `content/{space}/{page}/page.md` (versioned), `files/{page}/{name}`, `index/fts.sqlite`.

## Markdown dialect

Markdown is the source of truth ([ADR 0001](adr/0001-markdown-source-of-truth.md)). The dialect is GitHub-flavoured Markdown (tables, task lists, strikethrough, fenced code) plus:

| Syntax | Meaning |
|---|---|
| `:::info` / `:::note` / `:::warning` / `:::tip` … `:::` | panels |
| `:::expand{title="Details"}` … `:::` | collapsible section |
| `::drawio[arch.drawio]{page=1 height=520}` | inline draw.io diagram from a page attachment |
| `::toc` | table of contents |
| `::status[DONE]{color=green}` | status lozenge (inline) |
| ` ```mermaid ` fenced block | Mermaid diagram |
| `[[Page title]]` or `[[Page title\|label]]` | internal page link (backlinks are derived from these and from `/pages/<id>` links) |

Server side, `app/core/markdown.py` parses this dialect for headings and anchors (GitHub-style slugs), sections (`update_page mode=section`), links, diagram references and plain text for indexing; directives inside code fences are ignored. The web editor (`web/src/editor/`) has a TipTap node for each directive and round-trips the dialect losslessly; the same TipTap schema renders pages read-only, so there is one renderer ([ADR 0012](adr/0012-tiptap-single-renderer.md)).

## Module map

| Path | Role |
|---|---|
| `app/core/models.py`, `views.py`, `errors.py`, `ids.py`, `settings.py` | entities, response views, domain errors, ids/clock, core settings |
| `app/core/acl.py` | roles, scopes, readable spaces |
| `app/core/spaces.py`, `pages.py`, `versions.py`, `attachments.py`, `portability.py`, `identity.py` | services |
| `app/core/search.py`, `prompts.py`, `chunker.py`, `indexing.py`, `drawio.py`, `markdown.py`, `ordering.py` | search, Ask AI, indexing and pure helpers |
| `app/core/services.py`, `base.py` | `Services` container and `Deps` |
| `app/ports.py` | ports |
| `app/adapters/{local,aws,common}/` | adapters |
| `app/wiring.py`, `app/config.py` | adapter selection and settings |
| `app/api/` | FastAPI routers, dependencies (auth, CSRF), error mapping, schemas |
| `app/mcp/server.py`, `app/mcp/stdio.py` | MCP tools and stdio entry |
| `app/main.py` | app factory: API, MCP mount, middleware, security headers, SPA |
| `app/lambda_api.py`, `lambda_indexer.py`, `lambda_authorizer.py` | Lambda entry points |
| `app/cli.py` | `wiki-admin` |
