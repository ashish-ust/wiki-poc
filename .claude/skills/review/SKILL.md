---
name: review
description: Use when the user asks for a code review, /review, "review my changes" or "review branch X". Reviews the current diff or a branch against docs/CODING_STANDARDS.md, the architecture principles, docs/SECURITY.md and test coverage, and reports findings ranked by severity with file:line references.
---

# Review

## Steps

1. **Find the change set.**
   - No argument: `git diff` + `git diff --staged` (and untracked files from `git status`).
   - A branch: `git diff main...<branch>` and `git log main..<branch> --oneline`.
2. **Delegate** the read-only review to the `code-reviewer` agent. Give it the list of changed files and the diff. If the change touches auth, tokens, IAM (`infra/*.yaml`), uploads, Markdown rendering or LLM prompts, also run the `security-reviewer` agent.
3. **Check boundaries mechanically:** `uv run lint-imports` (core must not import adapters, boto3, sqlite3, anthropic, fastapi or httpx).
4. **Check tests exist** for changed behaviour:
   - services in `app/core/*` → `tests/unit/test_services.py` or a new unit test
   - adapters in `app/adapters/**` → the port contract suites in `tests/contract/`
   - routes in `app/api/routers/*` and MCP tools in `app/mcp/server.py` → `tests/integration/test_api.py`
   - editor/Markdown changes in `web/src/editor/` → Vitest round-trip property tests
5. **Merge and rank** findings: `blocker` (bug, security hole, data loss, broken principle), `major` (missing tests, wrong layer, missing authz check), `minor` (naming, size limits, docs drift), `nit`.

## What to look for

- Business logic in routers, Lambda handlers or MCP tools (belongs in `app/core`).
- Authorization only in the route instead of the service (`Acl.require` in `app/core`).
- Writes that skip `commit_version`'s `expected_version`, or index updates outside the queue.
- Logging page content, tokens or passwords; new `print` calls in `app/`.
- Unbounded inputs (missing `max_length`, `le=` limits), path handling without the blob key checks.
- Frontend: hand-written `fetch` instead of the generated client, `any`, raw `dangerouslySetInnerHTML` without DOMPurify, server state outside TanStack Query.
- Infra: IAM `*` resources, public buckets, always-on resources (VPC, NAT, RDS, OpenSearch, EC2, ECS, provisioned concurrency).
- Docs that the change made wrong (README, docs/API.md, docs/MCP.md).

## Report

A table or list: severity, `path:line`, problem, suggested fix. End with a one-line verdict (ready / ready after fixes / not ready). Do not edit files during a review unless the user asks.
