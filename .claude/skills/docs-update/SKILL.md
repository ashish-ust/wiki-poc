---
name: docs-update
description: Use after code changes that affect behaviour, configuration, endpoints, MCP tools, infra or the developer workflow, or when the user asks /docs-update or "check the docs". Keeps README.md, docs/* and ADRs in sync with the code and adds an ADR for any new architectural decision.
---

# Docs update

## Steps

1. **Find what changed:** `git diff --stat` (or `git diff main...HEAD --stat`).
2. **Map changes to docs:**

| Code | Doc |
|---|---|
| `app/api/routers/*`, `app/api/schemas.py` | docs/API.md (and `make gen-api`) |
| `app/mcp/server.py` | docs/MCP.md |
| `app/config.py` | `.env.example`, docs/LOCAL_DEVELOPMENT.md, docs/DEPLOYMENT.md |
| `app/ports.py`, `app/adapters/**`, `app/wiring.py` | docs/ARCHITECTURE.md (ports table, diagrams) |
| `infra/*.yaml`, `infra/samconfig.toml`, `scripts/deploy.py` | docs/DEPLOYMENT.md, docs/COSTS.md, docs/RUNBOOK.md |
| `Makefile` | README.md, CLAUDE.md, CONTRIBUTING.md, skills that call the target |
| auth, tokens, CSP, uploads | docs/SECURITY.md |
| tests layout, fixtures | docs/TESTING.md |
| `.claude/**`, `CLAUDE.md` | `.claude/skills/README.md`, CLAUDE.md, docs/AI_ASSISTANTS.md; then `make ai-sync` (never edit the generated Copilot files) |

3. **Check claims against code**, not memory: every endpoint, variable, target and file path mentioned must exist (`grep` for it). Delegate long rewrites to the `docs-writer` agent.
4. **ADRs:** a new architectural decision (new port or adapter type, storage, auth, deployment shape, model default) gets `docs/adr/NNNN-short-title.md` with Status, Context, Decision, Consequences. Superseded ADRs get `Status: Superseded by NNNN`; never delete one.
5. **CHANGELOG.md:** add a line under `Unreleased` for user-visible changes.

## Report

Docs changed and why, ADRs added, and any statement you could not verify.
