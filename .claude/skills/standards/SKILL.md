---
name: standards
description: Use when the user asks to "fix lint", "enforce standards", "clean up formatting", /standards, or before a review. Runs format, lint, mypy and the import-boundary check, fixes what is auto-fixable and explains the rest.
---

# Standards

## Steps

1. `make format` (ruff fix + ruff format for Python, Prettier for `web/`).
2. `make lint`. It runs, in order: ruff check, ruff format --check, mypy (strict on `app/core` and `app/ports.py`), `lint-imports`, ESLint, Prettier --check, `tsc` and `cfn-lint infra/*.yaml`.
3. For each remaining problem:
   - Fix it if the fix is mechanical and safe (types, unused imports, simple refactors).
   - Explain it and propose a fix if it needs a design choice.
   - Never silence a rule with `# noqa`, `# type: ignore` or `eslint-disable` without a short reason comment, and never for `S` (security) rules without asking.
4. **Boundaries** (principle 1). `lint-imports` enforces:
   - `app.core` and `app.ports` import nothing from `app.adapters`, `app.api`, `app.mcp`, nor `boto3`, `sqlite3`, `anthropic`, `fastapi`, `httpx`.
   - `app.adapters.local` and `app.adapters.aws` do not import each other.
   If a contract breaks, move the code behind a port in `app/ports.py` rather than editing the contract in `pyproject.toml`.
5. **Size limits** from docs/CODING_STANDARDS.md: Python functions about 40 lines, React components about 200 lines, ruff complexity (C901) 12. Point out offenders in changed files.

## Report

What was auto-fixed (files), what is left (with `path:line`), and whether `make lint` is green.
