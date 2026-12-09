---
name: commit
description: Use when the user asks to commit, "commit this", "make commits" or /commit. Inspects the diff, runs lint and the relevant tests, groups changes into Conventional Commits and commits locally. Never pushes unless asked in the same message.
---

# Commit

Turn the working tree into small, logical Conventional Commits.

## Steps

1. **Look first.** Run `git status` and `git diff` (plus `git diff --staged`). If nothing changed, say so and stop.
2. **Refuse secrets.** Never stage `.env`, `.env.*` (except `.env.example`), `*.pem`, `data/`, `exports/`, `web/public/drawio/` or anything that looks like a key (`wiki_pat_`, `AKIA`, `sk-ant-`, `BEGIN PRIVATE KEY`). If one is in the diff, stop and tell the user.
3. **Check quality on what changed.**
   - Always: `make lint`.
   - Python in `app/` or `tests/` changed: `make test-unit`, plus `make test-contract` if `app/ports.py` or `app/adapters/**` changed, plus `make test-integration` if `app/api/**`, `app/mcp/**` or `app/wiring.py` changed.
   - `web/` changed: `npm --prefix web run test`.
   - If anything fails, stop and report. Do not commit red code unless the user explicitly says so.
4. **Group the changes** into commits that each do one thing. Typical scopes: `core`, `api`, `mcp`, `local`, `aws`, `indexer`, `web`, `editor`, `infra`, `scripts`, `docs`, `claude`, `ci`, `deps`.
5. **Write messages** in Conventional Commits form:
   ```
   feat(api): add label filter to /search

   Why the change was needed, in one or two sentences. Mention follow-ups.
   ```
   Types: `feat`, `fix`, `refactor`, `perf`, `test`, `docs`, `build`, `ci`, `chore`. Use `!` and a `BREAKING CHANGE:` footer for incompatible API/MCP changes.
6. **Commit** with `git add <paths>` per group (never `git add -A` blindly) then `git commit`. `git commit` asks for permission: that is expected.
7. **Do not push.** Only run `git push` if the user asked for it in this message.

## Report

List each commit (hash, subject), the checks that ran and their results, and anything left uncommitted.
