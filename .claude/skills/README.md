# Claude Code skills for this repo

Each skill lives in `.claude/skills/<name>/SKILL.md`. Skills call `make` targets rather than repeating commands, stop and ask before anything destructive or anything touching `prod`, and finish with a short report of what they did.

| Skill | What it does | Example invocations |
|---|---|---|
| `commit` | Inspects the diff, runs lint and the relevant tests, writes Conventional Commits. Never pushes unless asked | `/commit`, "commit the search changes" |
| `review` | Reviews a diff or branch against the standards, the architecture principles, security and tests (uses the `code-reviewer` agent) | `/review`, "review branch feat/labels" |
| `test` | Runs the right test level, explains failures, adds missing tests | `/test`, "run the tests for the indexer", "why does test_conflict fail?" |
| `standards` | Format, lint, mypy and the import-boundary check; fixes what is safe | `/standards`, "fix lint" |
| `deploy` | Guided AWS deploy: preflight, change sets, confirmation, data → app → web, smoke test, first-time bootstrap | `/deploy dev`, `/deploy prod`, "first-time AWS setup" |
| `local-run` | Starts the local stack, seeds data, prints the URLs and MCP config | `/local-run`, "run the wiki on my laptop" |
| `add-mcp-tool` | Scaffolds a tool end to end: service, route, MCP tool, scope check, tests, docs | `/add-mcp-tool list_labels`, "let agents move pages" |
| `add-adapter` | Scaffolds a port adapter and registers it in the contract tests | `/add-adapter LLM openrouter`, "add a Postgres store" |
| `release` | Bumps the version, updates CHANGELOG.md, tags locally | `/release minor` |
| `troubleshoot` | Reads logs and metrics, checks the DLQ, diagnoses errors in an environment | `/troubleshoot dev`, "Ask AI returns 502 in prod" |
| `cost-check` | Checks templates for always-on resources, compares spend with docs/COSTS.md | `/cost-check`, "am I within budget?" |
| `security-check` | gitleaks, dependency audits, IAM and bucket checks, PAT handling review | `/security-check` |
| `docs-update` | Syncs README, docs and ADRs with code changes | `/docs-update`, "Check docs/DEPLOYMENT.md against infra/*.yaml" |
| `data-ops` | Export, import and re-embed, with a backup first | "export everything", "import ~/notes into PROJ", "re-embed after switching embedder" |

## Agents

`.claude/agents/` holds the subagents the skills delegate to:

| Agent | Used by | Tools |
|---|---|---|
| `code-reviewer` | `review` | read-only (Read, Grep, Glob) |
| `security-reviewer` | `review`, `security-check` | read-only (Read, Grep, Glob) |
| `test-writer` | `test`, `add-mcp-tool`, `add-adapter` | read, edit, run tests |
| `docs-writer` | `docs-update` | read, edit |

## Guard rails

`.claude/settings.json` allows lint/test/format targets, asks before deploys, commits, pushes and any `aws` command, and denies stack/bucket deletion and reading `.env` or `*.pem` files. Two hooks run automatically:

- `hooks/guard_aws_profile.py` (before every Bash call) blocks any AWS profile other than `wiki-personal` (override with `WIKI_AWS_PROFILE`).
- `hooks/format_on_edit.py` (after every edit) runs ruff on Python files and Prettier on `web/` files.

Hook tests: `uv run pytest .claude/hooks -q`.

## GitHub Copilot

Copilot uses this same setup: it loads these skills from `.claude/skills/` directly, and `make ai-sync` generates its agents, hooks, instructions and terminal auto-approve list from `.claude/` and `CLAUDE.md`. Copilot has no deny list, so its hooks also run `hooks/guard_denied.py`, which enforces the `deny` rules of `settings.json`. Hook scripts must accept both payload shapes (use `hooks/_payload.py`) and filter by tool themselves, because Copilot hooks have no matcher. Details: [docs/AI_ASSISTANTS.md](../../docs/AI_ASSISTANTS.md).
