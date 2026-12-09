# Coding standards

These rules keep the two runtimes honest and the code easy to change. `make lint` enforces most of them; reviewers (and `/review`) check the rest.

## Architecture rules

1. **Core is pure.** `app/core/**` and `app/ports.py` must not import `app.adapters`, `app.api`, `app.mcp`, `boto3`, `sqlite3`, `anthropic`, `fastapi` or `httpx`. `lint-imports` enforces this (contracts in `pyproject.toml`). Need something external? Add or extend a port.
2. **Adapters stay in their lane.** `app/adapters/local` and `app/adapters/aws` never import each other. Shared adapter code goes in `app/adapters/common`.
3. **Thin edges.** Routers (`app/api/routers`), MCP tools (`app/mcp/server.py`) and Lambda handlers (`app/lambda_*.py`) parse input, call one service method and shape the output. No business rules, no permission logic, no storage calls.
4. **Authorization happens in services** through `app/core/acl.py`, even if a route also checks it. Every read path that returns content filters by readable spaces.
5. **Errors are domain exceptions** from `app/core/errors.py` (`NotFoundError`, `ConflictError`, ...). They become HTTP responses in exactly one place, `app/api/errors.py`, and MCP tool errors in `app/mcp/server.py`.
6. **Derived data goes through the queue.** Search chunks, vectors and FTS rows are written only by `IndexingService` from an `IndexJob`.
7. **Configuration** comes from `app/config.py` (`WIKI_*` variables). Core receives a `CoreSettings` value object, never environment variables.

## Python

- Python 3.12. Type hints on every function, including return types. `from __future__ import annotations` at the top of modules.
- **mypy:** strict for `app/core/*` and `app/ports.py`; the rest is checked with the defaults in `pyproject.toml`. Avoid `Any` in core; use `cast` with a comment when a library is untyped.
- **ruff:** rules `E, F, W, I, B, UP, S, SIM, N, RUF, C90` (max complexity 12) plus `ruff format` (line length 100). Do not add `noqa` without a reason after it (`# noqa: S603 - fixed argv`).
- **Size:** functions about 40 lines or less; split by intent, not by line count.
- **Models:** Pydantic v2 for entities (`app/core/models.py`) and responses (`app/core/views.py`); request bodies in `app/api/schemas.py`. Use `datetime` with UTC (`datetime.now(UTC)` through the injected `Clock`), never naive datetimes.
- **IDs:** `new_id()` (lowercase ULID) from `app/core/ids.py`.
- **Logging:** `structlog.get_logger(__name__)`; log events as `noun.verb` (`index.skip`, `request.done`) with structured fields. Never log page content, Markdown, comment text, diagram XML, tokens, passwords or cookies. The logging setup redacts fields named `authorization`, `cookie`, `password`, `secret`, `token`, `markdown`, `text` and `xml`, but do not rely on it. No `print` in `app/` except the CLI.
- **Blocking calls** stay in sync functions; FastAPI runs them in a thread pool. MCP tools call services through `_call` (`anyio.to_thread`).
- **Security lint (`S`)** findings are fixed, not silenced. SQL is built only from constants and placeholders (S608 is allowed only in the SQL adapter files).
- **Dependencies** are pinned in `pyproject.toml` and locked in `uv.lock`. Add them with `uv add`; runtime-only extras go in `local` or `aws`.

## TypeScript / React

- `strict: true`; no `any` (use `unknown` and narrow). ESLint and Prettier are the authority on style (`npm run lint`, `npm run format`).
- **API access only through the generated client** (`web/src/api`, generated from `openapi.json` by `make gen-api`). Never hand-write `fetch` calls to `/api`.
- **Server state through TanStack Query only** (queries and mutations with stable query keys). Local UI state with React state; no global store for server data.
- **Components** about 200 lines or less. Split editor extensions, panels and dialogs into their own files.
- Styling with CSS Modules, one module per component.
- Any HTML built from user content (Markdown rendering, draw.io labels, SVG snapshots, Mermaid output) passes through DOMPurify. No `dangerouslySetInnerHTML` without it.
- Editor nodes for the wiki Markdown dialect must round-trip losslessly; add a property test for every new node.

## Tests

- At least 80% line coverage for `app/core` (`make coverage` fails below it).
- Every port has a contract suite in `tests/contract/` that runs against every adapter (local and AWS via moto).
- Property tests (Hypothesis, fast-check) for the Markdown ↔ editor round-trip, the chunker and ordering keys.
- e2e (Playwright) covers: create space → page → edit → publish → search → ask → draw.io upload and render.
- A bug fix comes with a test that fails without the fix.

Details: [TESTING.md](TESTING.md).

## Infrastructure

- CloudFormation/SAM only (`infra/*.yaml`); `cfn-lint` and `sam validate --lint` must pass.
- Serverless only: no VPC, NAT gateway, RDS, OpenSearch, Kendra, WAF, EC2, ECS or provisioned concurrency.
- Least-privilege IAM per function; no `Resource: "*"` except for services that do not support resource-level permissions (for example `cloudwatch:PutMetricData`).
- Stateful resources (`DynamoDB`, buckets, vector bucket) have `DeletionPolicy: Retain` and `UpdateReplacePolicy: Retain`.
- Log groups have 7-day retention. No secrets in templates or `samconfig.toml`.

## Commits and branches

- Conventional Commits (`feat(api): ...`, `fix(editor): ...`), small and focused.
- Branches `feat/...`, `fix/...`, `chore/...`.
- See [CONTRIBUTING.md](../CONTRIBUTING.md).
