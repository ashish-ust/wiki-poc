# Testing

## Levels

| Level | Where | Command | What it covers |
|---|---|---|---|
| Unit | `tests/unit/` | `make test-unit` | pure core logic (`test_pure.py`: ordering, Markdown, chunker, draw.io, RRF, prompts, ACL) and services against the local runtime (`test_services.py`) |
| Contract | `tests/contract/` | `make test-contract` | the same tests against every adapter of a port |
| Integration | `tests/integration/` | `make test-integration` | FastAPI routes, auth and CSRF, error mapping, MCP over HTTP |
| Web unit | `web/src/**/*.test.ts(x)` | `npm --prefix web run test` | editor Markdown round-trip (fast-check), components, hooks |
| End to end | `web/e2e/` | `make e2e` | Playwright against a real local runtime |
| Hooks | `.claude/hooks/test_hooks.py` | `uv run pytest .claude/hooks -q` | the Claude Code hooks |

`make test` runs unit, integration and contract tests plus the web unit tests. `make coverage` runs the Python suites with coverage and fails if `app/core` is below 80%. CI runs all of these plus the hook tests.

Run one test: `uv run pytest tests/unit/test_services.py -k conflict -q`. Stop at the first failure with details: `-x -vv`.

## Test setup

`tests/conftest.py` builds a complete local runtime in a temporary folder per test:

- `make_settings(tmp_path, **overrides)`: the hash embedder (no model download), the `extractive` model (no LLM), rate limiting off, `admin@example.com` as wiki admin, `testserver` allowed for MCP.
- Fixtures: `runtime`, `services`, users `alice`, `bob`, `admin`; helpers `make_user(...)` and `as_agent(...)` (a token principal with chosen scopes and spaces); `FakeClock` for TTLs, quotas and locks.
- Indexing runs inline, so search results are available immediately after a publish.

Tests never touch the network or real AWS.

## Contract suites

Each port has one suite that every adapter must pass:

- `tests/contract/test_store_contract.py`: spaces, members, users, pages and versions (including atomic commits and conflicts), children ordering, recent, labels, cascading deletes, drafts, comments, attachments, templates, locks with TTL, tokens and counters.
- `tests/contract/test_blob_index_auth_contract.py`: blob versions, missing keys and presign shape; index keyword/semantic search with space and label filters, replace and delete, inert query syntax; local password auth sessions.

Adapters are registered in `tests/contract/factories.py` in the `STORES`, `BLOBS` and `INDEXES` dictionaries, as context-manager factories keyed by name. The `local` adapters are always registered. The AWS adapters are registered from `tests/contract/aws_factories.py`, which uses moto (`mock_aws`) for DynamoDB, S3 and SQS. moto does not implement S3 Vectors `query_vectors`, so that module provides a small in-memory fake for the vector calls.

### Adding an adapter

1. Implement the protocol from `app/ports.py`.
2. Add a factory to the right dictionary in `tests/contract/factories.py` (or `aws_factories.py`):

   ```python
   @contextmanager
   def my_store(tmp_path: Path) -> Iterator[Store]:
       store = MyStore(...)
       try:
           yield store
       finally:
           store.close()

   STORES["mine"] = my_store
   ```
3. `make test-contract`. Every contract test now runs for `mine` as well (pytest parametrises the fixture over the dictionary keys).

The `/add-adapter` skill does this for you.

## Property tests

- **Python (Hypothesis):** ordering keys stay strictly ordered under random inserts and never end in `"0"`; the chunker respects chunk size limits and loses no words.
- **Web (fast-check):** Markdown → TipTap document → Markdown is lossless for every supported construct (headings, lists, task lists, tables, code, panels, expand, status, TOC, draw.io, Mermaid, wiki links), and documents generated as editor JSON survive a save and reload.

When a property test finds a counterexample, Hypothesis prints it; add it as an explicit `@example(...)` once fixed.

## End-to-end tests

`make e2e` runs Playwright (`web/e2e/`). The Playwright config starts the API with a throwaway data folder (`web/.e2e-data`, the hash embedder and the extractive model) and the web app, creates a user, then covers:

create space → create page → edit (panels, table, link) → publish → search → ask → upload a draw.io file and see it render.

Install browsers once with `npm --prefix web exec playwright install chromium`. Reports land in `web/playwright-report/` (gitignored).

## AWS-specific tests

Tests that need moto are marked `@pytest.mark.aws`; `uv run pytest -m "not aws"` skips them. Nothing in the suite calls real AWS. Validate templates with `make lint` (cfn-lint) and `sam validate --lint`; check a real deployment with `make smoke ENV=dev`.

## Coverage gate

```bash
make coverage
```

prints per-file coverage and fails if `app/core/*` is below 80% lines. Adapters and edges are covered by the contract and integration suites but are not part of the gate.

## Hook tests

The Claude Code hooks in `.claude/hooks/` have their own tests. They are outside `tests/` (pytest's `testpaths`), so `make test` does not run them:

```bash
uv run pytest .claude/hooks -q
```
