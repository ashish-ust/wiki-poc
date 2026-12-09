<!-- GENERATED from CLAUDE.md by scripts/sync_ai_config.py. Do not edit: change CLAUDE.md, then run `make ai-sync`. -->
# Copilot instructions

These are the same instructions Claude Code reads from `CLAUDE.md`; follow them exactly.
Copilot notes:

- **Skills** in `.claude/skills/*/SKILL.md` are loaded by Copilot too: type `/commit`,
  `/review`, `/deploy dev` ... in Copilot Chat, or describe the task and the matching skill
  loads. **Agents** are in `.github/agents/` (generated from `.claude/agents/`).
- **Guard rails** are the same hook scripts (`.github/hooks/wiki.json` runs
  `.claude/hooks/*.py`): other AWS profiles and the `deny` rules of `.claude/settings.json`
  are blocked; edited files are formatted. Terminal auto-approval mirrors Claude's
  allow/ask lists (`.vscode/settings.json`).
- **The AI tooling is shared and generated.** To change instructions, skills, agents,
  hooks or permissions edit `CLAUDE.md` or `.claude/`, never the generated Copilot files,
  then run `make ai-sync`. Path-specific instructions go in `.claude/rules/*.md`
  (`paths:` frontmatter); both assistants read them.

---

`wiki` is a self-hosted, Confluence-like documentation system for personal projects: spaces, a page tree, a rich Markdown editor, versions, attachments, draw.io diagrams, comments, hybrid search, Ask AI with citations, a REST API and an MCP server. It runs free on a laptop (`WIKI_RUNTIME=local`) or on serverless AWS in ap-south-1 (`WIKI_RUNTIME=aws`).

The full design is in [docs/PROJECT_CONTEXT.md](../docs/PROJECT_CONTEXT.md). When the code and that file disagree, ask the owner before changing either.

## Architecture principles (short form)

1. **One codebase, two runtimes.** `app/core` talks only to ports (`app/ports.py`). Adapters in `app/adapters/local` and `app/adapters/aws` implement them; `app/wiring.py` picks them. Core never imports adapters, boto3, sqlite3, LLM SDKs, fastapi or httpx (`lint-imports` enforces this).
2. **Markdown is the source of truth.** FTS, vectors and backlinks are derived and can be rebuilt.
3. **Indexing is asynchronous** with exactly one writer (queue → indexer).
4. **Serverless only on AWS.** Never add VPC, NAT, RDS, OpenSearch, Kendra, WAF, EC2, ECS or provisioned concurrency.
5. **Retrieval is filtered by permissions.** Search and Ask only see spaces the caller can read.
6. **Agents are first-class but contained.** Same services as the UI, read-only tokens by default, every write is an attributed, restorable version; review mode turns agent writes into drafts.
7. **Cheap by default.** Nova Lite on AWS; Haiku or other models per space or request.

## Repo map

```
app/core/          domain + services (pages, spaces, versions, search/ask, acl, markdown, chunker, drawio, prompts)
app/ports.py       Protocols: Store, BlobStore, Index, Embedder, LLM, Queue, Auth
app/adapters/      local/ (SQLite, files, FTS5+sqlite-vec, fastembed, thread queue, local auth)
                   aws/ (DynamoDB, S3, S3 Vectors + FTS-in-S3, Bedrock, SQS, Cognito)
                   common/ (LLM router + providers, FTS5 helpers, hash embedder)
app/api/           FastAPI routers (/api/v1), deps (auth, CSRF), error mapping
app/mcp/           MCP server (11 tools) + stdio entry (wiki-mcp)
app/wiring.py      builds the runtime from app/config.py (WIKI_* settings)
app/main.py        FastAPI factory (uvicorn app.main:create_app --factory)
app/lambda_*.py    Lambda handlers (api, indexer, authorizer)
web/               React + TypeScript + Vite + TipTap; API client generated from OpenAPI
infra/             SAM templates: data.yaml, app.yaml, samconfig.toml
scripts/           deploy, token, export/import, reembed, seed, cost report, security check, draw.io fetch
tests/             unit/, integration/, contract/ (per-port suites run against every adapter)
docs/              architecture, local dev, deployment, MCP, API, testing, standards, security, costs, runbook, adr/
.claude/           settings, hooks, skills, agents (shared with GitHub Copilot)
.github/           CI; Copilot files generated from CLAUDE.md and .claude/ (copilot-instructions.md, agents/, hooks/)
```

## Working rules

- **`make` targets are the only way to build, test and deploy.** `make help` lists them. Common ones: `make setup`, `make local`, `make lint`, `make format`, `make test`, `make test-unit|test-integration|test-contract`, `make coverage`, `make e2e`, `make gen-api`, `make build`.
- After changing routes or schemas run `make gen-api` so the web client stays generated (never hand-write fetch calls).
- Run `make lint` and the relevant tests before saying work is done.
- **Never deploy to prod or delete stacks without explicit confirmation** in the current message. Never run `sam deploy`, `make deploy*` or any `aws` command that changes resources unless the user asked for it in that message.
- **Never touch work AWS profiles.** Only `wiki-personal` (region `ap-south-1`). A hook blocks other `--profile` values and `AWS_PROFILE=` assignments.
- Never commit secrets or `.env`; placeholders go in `.env.example`. Do not commit unless asked; never push unless asked.
- **Claude Code and GitHub Copilot share one AI config.** `CLAUDE.md` and `.claude/` are the source; `.github/copilot-instructions.md`, `.github/agents/`, `.github/hooks/` and `.vscode/settings.json` are generated from them. Change only the source, then run `make ai-sync` (`make lint`, pre-commit and CI fail when they drift). See [docs/AI_ASSISTANTS.md](../docs/AI_ASSISTANTS.md).
- Keep [docs/DEPLOYMENT.md](../docs/DEPLOYMENT.md) a real first-timer guide with both the `/deploy` skill path and the manual `make` path.

## Coding standards (summary; full version in docs/CODING_STANDARDS.md)

- **Python 3.12:** type hints everywhere, mypy strict on `app/core` and `app/ports.py`, ruff (E, F, W, I, B, UP, S, SIM, N, RUF, C90). Functions about 40 lines or less.
- No business logic in routers, MCP tools or Lambda handlers: they parse, call a service, return.
- Authorization is checked in services (`app/core/acl.py`), not only in routes.
- Errors are domain exceptions (`app/core/errors.py`) mapped to HTTP in one place (`app/api/errors.py`).
- structlog JSON logs with a request ID. Never log page content, tokens or passwords.
- **TypeScript:** `strict`, no `any`, server state through TanStack Query only, components about 200 lines or less, generated API client.
- **Tests:** at least 80% coverage on `app/core`; every port has a contract suite; property tests for the Markdown round-trip and the chunker; e2e covers space → page → edit → publish → search → ask → draw.io.
- **Commits:** Conventional Commits, small and focused; branches `feat/…`, `fix/…`, `chore/…`.

## Windows notes

- `make` runs recipes with Git Bash (the Makefile finds `C:/Program Files/Git/bin/bash.exe`; override with `GIT_BASH=`). It works from PowerShell and Git Bash.
- `make` itself can come from `uv tool install gnumake` if it is not installed.
- Behind a TLS-inspecting proxy set `UV_SYSTEM_CERTS=1` (the Makefile exports it on Windows). The app uses the OS certificate store through truststore (`WIKI_USE_SYSTEM_CERTS=true`).

## Skills and agents

Skills in `.claude/skills/` (`/commit`, `/review`, `/test`, `/standards`, `/deploy dev`, `/local-run`, `/add-mcp-tool`, `/add-adapter`, `/release`, `/troubleshoot`, `/cost-check`, `/security-check`, `/docs-update`, `/data-ops`) wrap the `make` targets. See [.claude/skills/README.md](../.claude/skills/README.md). Agents in `.claude/agents/`: `code-reviewer`, `test-writer`, `security-reviewer`, `docs-writer`. GitHub Copilot loads the same skills from `.claude/skills/` and the agents from their generated copies in `.github/agents/`.
