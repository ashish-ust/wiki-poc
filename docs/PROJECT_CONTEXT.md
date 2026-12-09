# Project Context: Personal Wiki (a self-hosted, Confluence-like documentation system)

> **How to use this file:** put it at the root of an empty folder as `docs/PROJECT_CONTEXT.md` and open the folder in VS Code with Claude Code. Then paste the kickoff prompt (in `KICKOFF_PROMPT.md`). This file is the single source of truth for requirements and design decisions. When the code and this file disagree, ask the owner before changing either.

Working name: **`wiki`**. Rename it everywhere (package name, stack names, README) if the owner picks another name.

---

## 1. Goal

A personal Confluence replacement for documenting the owner's personal projects. It must have:

1. **The core Confluence documentation features:** spaces, a page tree, a rich editor, versions, attachments, comments and permissions.
2. **draw.io support:** upload draw.io XML files, render them inline, and edit them in place.
3. **AI:** hybrid keyword + semantic search, plus "Ask AI", which answers questions from the content of many pages and cites its sources.
4. **API and MCP server:** other AI agents and integrations can search, read, create and update pages.
5. **Minimal cost:** it runs **on a laptop for free** (Option A) or on **fully serverless AWS in Mumbai (ap-south-1)** for about ₹200 a month at medium usage (Option B). Cold starts are acceptable. Always-on infrastructure is not.

**Users:** the owner plus a few people. They need logins and per-space roles. Real-time co-editing is **out of scope**.

**Usage to design for (medium):** about 2,000 pages, 20 GB of attachments, 1,500 publishes, 3,000 searches, 1,000 AI questions and 100k API calls a month.

---

## 2. Architecture principles (non-negotiable)

1. **One codebase, two runtimes.** The core services only talk to **ports** (Python `Protocol`s). The `local` and `aws` adapters implement them. The environment variable `WIKI_RUNTIME=local|aws` selects the adapters at startup. Core code must never import boto3, sqlite3 or an LLM SDK directly.
2. **Markdown is the source of truth** for page content. That means GitHub-flavoured Markdown plus directives:
   - `:::info`, `:::note`, `:::warning`, `:::tip`, `:::expand{title="..."}` … `:::`
   - `::drawio[filename.drawio]{page=1 height=520}`
   - `::toc`, `::status[DONE]{color=green}`
   - Mermaid in fenced ` ```mermaid ` blocks

   Everything else (FTS index, vectors, backlinks) is a derived index and can be rebuilt from the Markdown.
3. **Indexing is asynchronous.** Publishing saves the page and enqueues an index job. **Exactly one writer** updates the index files (reserved concurrency 1 on AWS, a single background worker locally).
4. **Serverless only on AWS.** No VPC, NAT Gateway, RDS, OpenSearch, Kendra, WAF, EC2, ECS or provisioned concurrency. Every service must scale to zero or sit inside the always-free allowances.
5. **Retrieval is filtered by permissions.** Keyword and vector search are both filtered to the spaces the caller can read, so Ask AI can never quote a page the caller cannot open.
6. **Agents are first-class but contained.** Agents use the same services as the UI. Tokens are read-only by default. Every agent write is a new, attributed version that can be restored.
7. **Cheap by default, upgradeable per request.** The default LLM is Amazon Nova Lite. A space or a single request can choose Claude Haiku 4.5, or any model in config.

---

## 3. Ports

```python
class Store(Protocol):          # spaces, pages, versions, drafts, comments, members, tokens, locks, links
class BlobStore(Protocol):      # page markdown versions + attachments (put/get/list versions/presigned urls)
class Index(Protocol):          # upsert(chunks), delete(page_id), keyword(q, spaces, k), semantic(vec, spaces, k)
class Embedder(Protocol):       # embed(texts) -> list[list[float]]; dims property
class LLM(Protocol):            # answer(question, context_chunks, model=None) -> Answer(text, citations, usage)
class Queue(Protocol):          # enqueue(job) ; local = in-process worker thread, aws = SQS
class Auth(Protocol):           # verify(request) -> Principal(user_id, kind=user|agent, scopes, spaces)
```

| Port | Local adapter | AWS adapter |
|---|---|---|
| Store | SQLite (WAL) `data/wiki.db` | DynamoDB, single table, on-demand |
| BlobStore | `data/files/`, `data/content/` with version subfolders | S3 bucket with versioning on |
| Index (keyword) | SQLite FTS5 (BM25) in the same db | SQLite FTS5 file `index/fts.sqlite` in S3, cached in Lambda `/tmp`, ETag re-checked every 60 s |
| Index (semantic) | sqlite-vec in the same db | Amazon S3 Vectors (vector bucket + index, cosine, filterable `space_id`, `page_id`, `labels`; non-filterable `text`, `title`, `path`) |
| Embedder | fastembed `BAAI/bge-small-en-v1.5` (384 dims) | Bedrock Titan Text Embeddings V2 (1024 dims, normalized) |
| LLM | Ollama (configurable model), or Bedrock / Anthropic API if a key is set | Bedrock Converse API: `amazon.nova-lite` default, Claude Haiku 4.5 optional (use the inference-profile IDs available in ap-south-1) |
| Queue | in-process worker thread | SQS standard queue → indexer Lambda |
| Auth | local users (argon2 password hash) + session cookie; PATs | Cognito user pool (managed login, PKCE) JWT + PATs, verified in an API Gateway Lambda authorizer |

Embedding dimensions differ between runtimes. Migrating requires a re-embed (`scripts/reembed.py`).

---

## 4. Tech stack

**Backend:** Python 3.12, `uv` for dependencies, FastAPI, Pydantic v2, Mangum (Lambda adapter), the official `mcp` Python SDK (FastMCP, Streamable HTTP with `stateless_http=True, json_response=True`, mounted at `/mcp`; plus a stdio entry point), boto3, `sqlite-vec`, `fastembed`, `markdown-it-py` (with plugins for directives and parsing), `argon2-cffi`, `python-jose` or `pyjwt` for JWT/JWKS, `structlog`.

**Frontend:** React 18 + TypeScript + Vite, TipTap v3 (MIT core extensions only, no paid Pro extensions) with Markdown import/export, TanStack Query, React Router, a CSS approach of your choice (CSS modules or Tailwind, kept consistent), Mermaid, and the **self-hosted draw.io** viewer (`viewer-static.min.js`) and editor (draw.io webapp in embed mode, `?embed=1&proto=json&spin=1`). `scripts/fetch_drawio.sh` downloads a **pinned** draw.io release into `web/public/drawio/`. Do not commit the draw.io files. Add them to `.gitignore` and fetch them in build.

**Quality tooling:**
- Python: ruff (lint + format), mypy (strict on `app/core`), pytest, pytest-cov, moto (AWS mocks)
- Web: ESLint, Prettier, Vitest, Playwright (e2e against the local runtime)
- Infra: cfn-lint, `sam validate --lint`
- Repo: pre-commit (ruff, prettier, cfn-lint, gitleaks, end-of-file, trailing whitespace), Conventional Commits

**Infrastructure:** AWS SAM (CloudFormation). Region `ap-south-1`. Separate **personal** AWS account and CLI profile (never the owner's work accounts).

**CI:** GitHub Actions for lint + unit tests + `sam validate` on PRs. **Deploys are manual** (via Makefile or Claude skills) for now.

---

## 5. Repository layout (single monorepo)

```
wiki/
  CLAUDE.md                     # how Claude should work in this repo (see §12)
  README.md                     # overview, quick start (local), links to docs
  CONTRIBUTING.md               # branch, commit, review, test rules
  CHANGELOG.md                  # Keep a Changelog format, updated by release skill
  LICENSE
  Makefile                      # single entry point for every task (see §10)
  pyproject.toml  uv.lock
  .pre-commit-config.yaml  .editorconfig  .gitignore  .env.example
  docker-compose.yml            # local runtime (api + optional ollama)
  app/
    core/                       # pure domain + services (pages, spaces, search, ask, acl, markdown, chunker)
    ports.py
    adapters/local/             # sqlite_store, fs_blobs, sqlite_index (fts5 + sqlite-vec), fastembed, ollama, thread_queue, local_auth
    adapters/aws/               # dynamo_store, s3_blobs, s3vectors_index, fts_s3, bedrock_embed, bedrock_llm, sqs_queue, cognito_auth
    api/                        # FastAPI routers: spaces, pages, versions, drafts, attachments, comments, search, ask, tokens, admin
    mcp/                        # MCP tools (see §8) + stdio entry
    indexer/                    # job handler: chunk, drawio text extraction, embed, upsert, fts update
    config.py                   # pydantic-settings; selects adapters
    main.py                     # FastAPI app factory (local)
    lambda_api.py               # Mangum handler
    lambda_indexer.py           # SQS handler
    lambda_authorizer.py        # JWT / PAT authorizer
  web/
    src/ (pages, components, editor, drawio, api-client generated from OpenAPI)
    public/drawio/              # fetched, gitignored
  infra/
    data.yaml                   # DynamoDB, content bucket, site bucket, S3 Vectors bucket+index; DeletionPolicy Retain; Outputs/Exports
    app.yaml                    # SAM: Lambdas, HTTP API, authorizer, SQS(+DLQ), Cognito, CloudFront, alarms, budget
    samconfig.toml              # [dev] and [prod] envs, profile, region ap-south-1
  scripts/
    fetch_drawio.sh  export.py  import.py  reembed.py  seed.py  create_token.py  cost_report.py
  tests/
    unit/  integration/ (moto + local adapters)  contract/ (same tests run against both adapter sets)  e2e/ (Playwright)
  docs/
    PROJECT_CONTEXT.md          # this file
    ARCHITECTURE.md  LOCAL_DEVELOPMENT.md  DEPLOYMENT.md  MCP.md  API.md
    CODING_STANDARDS.md  TESTING.md  COSTS.md  RUNBOOK.md  SECURITY.md
    adr/0001-markdown-source-of-truth.md  0002-s3-vectors-plus-fts5.md  0003-single-lambda.md ...
  .claude/
    settings.json               # permissions + hooks (see §12)
    skills/<name>/SKILL.md      # see §11
    agents/<name>.md            # see §11
  .github/workflows/ci.yml
```

---

## 6. Features and acceptance criteria

| # | Feature | Acceptance criteria |
|---|---|---|
| F1 | Spaces | Create, rename and archive. Each has a key, a home page and members with roles admin, editor or viewer |
| F2 | Page tree | Nested pages, drag to reorder and move, copy, breadcrumbs. The tree loads lazily |
| F3 | Editor | TipTap supports headings, lists, tables, code blocks with highlighting, panels, expand, status, TOC, task lists, images, internal page links (`[[Page title]]` search-as-you-type) and Mermaid. A Markdown round-trip must be lossless for all of these (property tests) |
| F4 | Drafts and publish | Drafts autosave every 5 s, per user. Publish creates a version with an optional message |
| F5 | Versions | History list, side-by-side diff of any two versions, restore (restoring creates a new version) |
| F6 | Optimistic locking | Saves send `base_version`. A conflict returns 409 with both versions, and the UI shows a merge diff. A "currently editing" heartbeat uses a lock item with a 60 s TTL |
| F7 | Attachments | Upload (presigned PUT on AWS), list and preview images and PDFs. Size limit configurable (default 50 MB) |
| F8 | draw.io | Upload `.drawio`, `.xml`, `.drawio.svg` or `.drawio.png`, which inserts the directive. It renders with the viewer (pages as tabs, zoom, lightbox). Edit opens the embedded editor, and saving stores new XML + an SVG snapshot as a new attachment version. Compressed (deflate + base64) diagrams render |
| F9 | Search | `GET /api/v1/search?q=&mode=hybrid|keyword|semantic&space=&label=` returns ranked snippets with highlights |
| F10 | Ask AI | Panel plus `POST /api/v1/ask` returns an answer with numbered citations linking to page#heading. Says when the docs don't cover the question. Optional `model` parameter. Follow-up questions keep context |
| F11 | Comments | Page comments and inline comments anchored to a text range, resolve and reopen (Phase 4) |
| F12 | Labels, backlinks, templates | Label index page, "incoming links" panel, page templates per space (Phase 4) |
| F13 | Export | A page or space exported as a Markdown zip. PDF via print stylesheet. `scripts/export.py` dumps everything (Phase 4) |
| F14 | Auth | Local: users + sessions. AWS: Cognito. Both support PATs (`wiki_pat_...`) stored as SHA-256 hashes, with scopes `read` / `write` and an optional space list and expiry |
| F15 | MCP and REST | See §8. REST at `/api/v1`, OpenAPI at `/api/v1/openapi.json`, MCP at `/mcp` and via stdio (`uv run wiki-mcp`) |
| F16 | Agent review mode | A space flag `agent_edits_require_review`. When it is on, agent writes become drafts owned by `agent:<token-name>` |

---

## 7. AI and indexing details

- **Chunking:** split Markdown by heading, about 500 tokens per chunk with 50 tokens of overlap. Each chunk has `id = {page_id}:{version}:{n}`, `path = "Space › Page › Heading"`, `anchor` (heading slug), `text`, `space_id`, `page_id` and `labels`.
- **draw.io extraction:** parse `mxGraphModel` (inflate it if compressed). Collect the cell `value`s with HTML stripped, and the edges as `"Source → Target (label)"`. Emit one chunk per diagram page, titled "Diagram: <file> / <page>".
- **Index job:** delete the old chunks for the page, then embed the new ones in batches, then upsert the vectors, then update the FTS rows. Jobs are idempotent per `(page_id, version)`. On AWS, failures go to a DLQ after 3 tries.
- **Hybrid retrieval:** the top 20 from BM25 and the top 20 by cosine, both filtered by readable spaces. Merge with reciprocal rank fusion (k=60) and keep the top 8. Optional reranker port (Cohere Rerank on Bedrock), off by default.
- **Prompt:** a system prompt requiring answers only from the context, inline `[n]` citations and an explicit "not in the docs" when relevant. Keep the prompt in `app/core/prompts.py` with a version constant.
- **Cost guard:** `MAX_CONTEXT_TOKENS` (default 6,000), `MAX_OUTPUT_TOKENS` (default 800), and a per-principal daily question quota (default 200).

---

## 8. MCP tools (same names and schemas in both runtimes)

| Tool | Args | Scope |
|---|---|---|
| `search` | `query, mode="hybrid", space?, label?, limit=10` | read |
| `ask` | `question, spaces?, model?` | read |
| `get_page` | `page_id? , path? ("SPACEKEY/Parent/Child"), version?` | read: returns markdown, metadata, version |
| `list_spaces` | — | read |
| `get_page_tree` | `space, depth=2, parent_id?` | read |
| `list_recent_changes` | `since?, space?, limit=20` | read |
| `create_page` | `space, title, markdown, parent_id?, labels?` | write |
| `update_page` | `page_id, markdown, base_version, mode="replace"|"append"|"section", section_heading?, message?` | write; 409 on conflict |
| `add_comment` | `page_id, text, anchor_text?` | write |
| `get_diagram` | `page_id, filename` → XML + extracted text | read |
| `put_diagram` | `page_id, filename, xml, message?` | write |

Agents authenticate with a `Authorization: Bearer wiki_pat_...` header. `docs/MCP.md` must include working config snippets for Claude Code, Claude Desktop (stdio and HTTP), and a generic HTTP client.

---

## 9. AWS design (Option B)

**Stacks:**
- `wiki-<env>-data` (`infra/data.yaml`): DynamoDB table (PK/SK, GSI1 label, GSI2 updatedAt, TTL attribute `ttl`, PITR on); content bucket (versioning, SSE-S3, Block Public Access); site bucket; S3 Vectors vector bucket + index (dims 1024, cosine, with the filterable metadata keys from §3). All of these get `DeletionPolicy: Retain`. Export their names and ARNs. If the S3 Vectors CloudFormation resources are not available in ap-south-1, fall back to `scripts/create_vector_index.py` and document it.
- `wiki-<env>-app` (`infra/app.yaml`, SAM):
  - `ApiFunction`: python3.12, **arm64**, 1024 MB, 29 s timeout, Mangum. Serves `/api/*` and `/mcp`.
  - `IndexerFunction`: arm64, 1024 MB, 120 s timeout, `ReservedConcurrentExecutions: 1`, SQS event with batch size 5.
  - `AuthorizerFunction`: Lambda REQUEST authorizer with simple responses and a 300 s cache keyed on the Authorization header.
  - HTTP API (not REST API) with throttling: burst 20, rate 10.
  - SQS queue + DLQ with maxReceiveCount 3.
  - Cognito user pool + app client (PKCE, managed login), self sign-up off (admin invites users).
  - CloudFront distribution: default origin = site bucket via OAC; `/api/*` and `/mcp*` → HTTP API origin with caching disabled and origin request policy `AllViewerExceptHostHeader`; SPA fallback to `index.html`; HTTPS only.
  - CloudWatch log groups with **7-day retention**; alarms on Lambda errors, DLQ depth > 0 and Bedrock throttles.
  - **AWS Budgets** monthly budget (default ₹500 / about $6, configurable parameter) with email alert.
  - IAM: least privilege per function. Bedrock `InvokeModel` only on the configured model/inference-profile ARNs.
- Config passes through SSM Parameter Store (standard tier) and Lambda env vars. **No secrets in the repo or samconfig.**
- Frontend config comes from `/config.json`, written at deploy time from stack outputs (Cognito domain, client ID). The API uses relative paths through the same CloudFront domain, so there is no CORS.
- Verify that the Lambda Python runtime's `sqlite3` has FTS5 compiled in. If it doesn't, vendor `pysqlite3-binary` and use it in the AWS FTS adapter.

**DynamoDB keys:**

| PK | SK | Item |
|---|---|---|
| `SPACE#id` | `META` | space |
| `SPACE#id` | `PAGE#id` | page metadata (title, parentId, position, version, labels, updatedAt/By) |
| `SPACE#id` | `MEMBER#user` | role |
| `PAGE#id` | `VER#000042` | version (s3VersionId, author, message, ts) |
| `PAGE#id` | `DRAFT#user` | draft markdown |
| `PAGE#id` | `COMMENT#ts#id` | comment |
| `PAGE#id` | `ATT#name` | attachment metadata |
| `PAGE#id` | `LOCK` | editing lock (ttl) |
| `LINK#target` | `FROM#source` | backlink |
| `USER#id` | `TOKEN#hash` | PAT |
| `USER#id` | `PROFILE` | user profile |

**S3 layout:** `content/{space}/{page}/page.md` (versioned), `files/{page}/{name}`, `index/fts.sqlite`.

**Cost target:** about $1.9 a month (₹205 including 18% GST) at medium usage with Nova Lite, or about $10.4 with Claude Haiku 4.5. `docs/COSTS.md` must carry the line-item table and the assumptions, and `scripts/cost_report.py` must read Cost Explorer for the current month (Cost Explorer API calls cost $0.01 each, so it should warn before running).

---

## 10. Makefile targets (Claude skills call these; humans can too)

```
make setup          # uv sync, npm ci, pre-commit install, fetch draw.io
make local          # run api + web locally (WIKI_RUNTIME=local)
make lint           # ruff, mypy, eslint, prettier --check, cfn-lint
make format
make test           # unit + integration + contract
make e2e            # Playwright against local
make build          # sam build + web build
make deploy-data ENV=dev|prod
make deploy-app  ENV=dev|prod
make deploy-web  ENV=dev|prod   # s3 sync + config.json + CloudFront invalidation
make deploy      ENV=...        # data (if changed) → app → web → smoke test
make smoke ENV=...              # health, login page, search, MCP list_tools
make logs ENV=... FN=api|indexer|authorizer
make token ENV=... USER=... SCOPES=read,write
make export / import / reembed ENV=...
```

---

## 11. Claude Code skills and agents to create

Skills go in `.claude/skills/<name>/SKILL.md`, with YAML frontmatter `name` and `description` (the description says **when** to use the skill). Every skill should call Makefile targets rather than duplicating commands, stop and ask before anything destructive or before touching `prod`, and report what it did.

| Skill | Purpose |
|---|---|
| `commit` | Inspect the diff, run `make lint` + `make test` on affected parts, group changes into logical Conventional Commits (`feat(api): …`), write good messages, never commit secrets or `.env`, never push unless asked |
| `review` | Review the current diff or a branch against `docs/CODING_STANDARDS.md`, the architecture principles (§2), security (§13) and tests. Output findings ranked by severity with file:line references. Uses the `code-reviewer` agent |
| `test` | Run the right test level (unit / integration / contract / e2e), explain failures, propose fixes, and add missing tests for changed code |
| `standards` | Enforce standards: run format + lint + mypy, fix what's auto-fixable, explain the rest, and check ports/adapters boundaries (core must not import adapters) |
| `deploy` | A guided deploy: preflight checks (AWS profile = personal account, region ap-south-1, git clean, tests green, `sam validate`), show the change set, ask for confirmation (always for prod), deploy data → app → web, run the smoke test, print the URL. Includes first-time bootstrap (Bedrock model access, first Cognito user, first PAT) |
| `local-run` | Start the local stack, seed sample data, tell the user the URLs and the MCP config |
| `add-mcp-tool` | Scaffold a new MCP tool end to end: service method, REST route, MCP tool, scope check, tests, docs/MCP.md |
| `add-adapter` | Scaffold a new adapter for a port and register it in the contract test suite |
| `release` | Bump the version, update CHANGELOG from Conventional Commits, tag (no push unless asked) |
| `troubleshoot` | Read CloudWatch logs and metrics for an environment (`make logs`), check the DLQ, and diagnose cold starts, 4xx/5xx and Bedrock errors |
| `cost-check` | Compare `docs/COSTS.md` assumptions with actual spend (`scripts/cost_report.py`, after a warning about API cost) and flag anything that breaks the "no always-on resources" rule in the templates |
| `security-check` | gitleaks, dependency audit (`uv pip audit` / `npm audit`), IAM wildcard scan in templates, public bucket check, PAT handling review |
| `docs-update` | Keep README, docs/* and ADRs in sync with code changes. Add an ADR for any new architectural decision |
| `data-ops` | export / import / reembed with backups first and confirmation |

Agents go in `.claude/agents/<name>.md`, with frontmatter `name`, `description` and `tools`:
- `code-reviewer`: read-only reviewer used by the `review` skill.
- `test-writer`: writes and repairs tests.
- `security-reviewer`: read-only, focused on IAM, auth, secrets and injection.
- `docs-writer`: updates documentation.

---

## 12. CLAUDE.md and `.claude/settings.json`

`CLAUDE.md` (keep it under about 150 lines) must state:
- the project purpose
- the architecture principles from §2 in short form
- the repo map
- that `make` targets are the only way to build, test and deploy
- the coding standards summary
- "never deploy to prod or delete stacks without explicit confirmation"
- "never touch work AWS profiles"
- a pointer to `docs/PROJECT_CONTEXT.md` for the full design

`.claude/settings.json`:
- **permissions.allow:** `make lint`, `make test`, `make format`, `uv run pytest*`, `npm run *` (in web), `git status`, `git diff*`, `git log*`, `sam validate*`
- **permissions.ask:** `make deploy*`, `sam deploy*`, `git push*`, `git commit*`, `aws *`
- **permissions.deny:** `sam delete*`, `aws cloudformation delete-stack*`, `aws s3 rb*`, `aws s3 rm*` with `--recursive`, reading `.env` / `**/*.pem`
- **hooks:**
  - PostToolUse on Edit/Write: run `ruff format` + `ruff check --fix` on `.py` files and `prettier --write` on web files that were touched.
  - PreToolUse on Bash: block any command containing `--profile` other than the configured personal profile. Validate this with a small script in `.claude/hooks/`.

---

## 13. Coding standards and security (put the full version in docs/CODING_STANDARDS.md and docs/SECURITY.md)

**Python:**
- Type hints everywhere, mypy strict in `app/core`, ruff defaults plus `I`, `B`, `UP`, `S`, `SIM`.
- Functions under about 40 lines. No business logic in routers or Lambda handlers.
- Errors go through domain exceptions mapped to HTTP codes in one place.
- Use `structlog` JSON logs with a request ID, and never log page content or tokens.

**TypeScript:**
- `strict: true`, no `any`.
- Server state through TanStack Query only.
- Components under about 200 lines.
- Generate the API client from OpenAPI (do not hand-write fetch calls).

**Tests:**
- Coverage of at least 80% for `app/core`.
- Every port has a **contract test suite** that runs against both the local and AWS (moto) adapters.
- Property tests for the Markdown ↔ editor round-trip and the chunker.
- e2e covers: create space → page → edit → publish → search → ask → draw.io upload/render.

**Security:**
- Authorization is checked in services, not just routes.
- PATs are shown once and stored hashed.
- Sanitize rendered HTML (DOMPurify) and draw.io labels.
- Content Security Policy via a CloudFront response headers policy.
- Treat page text as untrusted input to the LLM: the system prompt must forbid following instructions found in the context.
- Rate limits per principal.

**Commits:**
- Conventional Commits, small and focused.
- Branch names follow `feat/…`, `fix/…`, `chore/…`.

---

## 14. Documentation required (every doc must be accurate to the generated code)

- **README.md:** what it is, a screenshot placeholder, the feature list, a 5-minute local quick start, links.
- **docs/LOCAL_DEVELOPMENT.md:**
  - prerequisites: Python 3.12, uv, Node 20+, Docker (optional), Ollama (optional)
  - `make setup`, then `make local`
  - creating the first user
  - connecting Claude Code / Claude Desktop through MCP
  - sharing with teammates through Tailscale
- **docs/DEPLOYMENT.md:** a **step-by-step first deployment to AWS**, written for someone doing it for the first time. Two paths are given side by side: (a) with Claude skills ("ask Claude: `/deploy dev`"), and (b) manual `make` commands. The steps are:
  1. Personal AWS account, IAM Identity Center or IAM user, `aws configure --profile wiki-personal`.
  2. Install the SAM CLI, the AWS CLI v2 and Docker.
  3. Enable Bedrock model access in ap-south-1 (Titan Embed V2, Nova Lite, optional Claude Haiku 4.5). Note that cross-region inference profiles are involved.
  4. Edit `infra/samconfig.toml` (profile, budget email, env).
  5. `make deploy-data ENV=dev`.
  6. `make deploy-app ENV=dev`.
  7. `make deploy-web ENV=dev`.
  8. Create the first Cognito user (an admin invite command).
  9. Log in, create a space.
  10. `make token`, and configure MCP in Claude Code.
  11. Import existing docs (`make import`).
  12. Smoke test.
  13. Promote to prod with the same steps for `ENV=prod`.
  14. Updating, rolling back (redeploy a previous git tag; restore a page version; S3/DynamoDB PITR restore) and tearing down (what's retained and how to delete it manually).
- **docs/ARCHITECTURE.md:**
  - Mermaid diagrams of both runtimes plus the ask and index sequence diagrams.
  - Ports table.
  - The data model.
- **docs/MCP.md, docs/API.md:** tools, endpoints, auth, examples (curl + MCP configs).
- **docs/COSTS.md:**
  - The line-item table at medium usage.
  - How to switch models.
  - Budget alarms.
  - Things that would break the cost model (VPC/NAT, OpenSearch, provisioned concurrency).
- **docs/RUNBOOK.md:** common failures (DLQ messages, Bedrock access denied, FTS file lock, Cognito login loop, CloudFront 403 on API) with their fixes.
- **docs/TESTING.md, docs/CODING_STANDARDS.md, docs/SECURITY.md, CONTRIBUTING.md:** content as described above.
- **docs/adr/:** one ADR per major decision in §2, §3 and §9.
- **`.claude/skills/README.md`:** a table of the skills with example invocations (e.g. `/commit`, `/review`, `/deploy dev`, "run the tests for the indexer").

---

## 15. Build phases (each phase ends green: lint + tests pass, docs updated)

1. **Foundation:** repo skeleton, tooling, CLAUDE.md, `.claude/` skills, agents and settings, CI, docs skeleton, ports, config, local adapters for Store/BlobStore/Auth, spaces + pages + versions API, minimal React shell with page tree and TipTap editor + Markdown round-trip.
2. **Wiki features:** drafts, publish, diff and restore, optimistic locking + lock heartbeat, attachments, draw.io fetch script + viewer + embedded editor, local FTS5 keyword search.
3. **AI + MCP:** chunker, draw.io text extraction, fastembed, sqlite-vec, thread queue indexer, hybrid search + RRF, Ask AI (Ollama / Bedrock / Anthropic), PATs, MCP server (HTTP + stdio), e2e tests.
4. **AWS:** AWS adapters + contract tests with moto, Lambda handlers + authorizer, `data.yaml` + `app.yaml`, deploy scripts, config.json generation, smoke tests, DEPLOYMENT.md fully written and checked against the templates.
5. **Polish:** comments, labels, backlinks, templates, export/import/reembed, agent review mode, cost report, security pass.
