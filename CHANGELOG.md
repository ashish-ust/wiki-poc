# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/). Entries are generated from Conventional Commits by the `release` skill.

## [Unreleased]

### Added

- Core services behind ports (`app/ports.py`): spaces, page tree with fractional ordering, pages with atomic versioned commits and optimistic locking, drafts, publish, restore, edit locks with a 60 s heartbeat, attachments, draw.io diagrams, comments, labels, backlinks, templates, Markdown zip export and import, agent review mode.
- Local runtime: SQLite (WAL) store, file-system blob store with version folders, FTS5 + sqlite-vec index, fastembed embeddings, background index worker, argon2 password login with session cookies.
- AWS runtime (serverless, ap-south-1): DynamoDB, versioned S3, S3 Vectors + FTS5-in-S3 index, Bedrock embeddings and LLMs, SQS indexer with DLQ, Cognito + PAT Lambda authorizer, SAM templates for data and app stacks, CloudFront with a CSP headers policy, alarms and a budget.
- Hybrid search (BM25 + cosine, reciprocal rank fusion) filtered by readable spaces, and Ask AI with numbered citations, per-request model choice and a daily question quota.
- Personal access tokens (`wiki_pat_...`, SHA-256 hashed, scopes and space limits).
- REST API at `/api/v1` with OpenAPI, and an MCP server with 11 tools over Streamable HTTP (`/mcp`) and stdio (`wiki-mcp`).
- React + TipTap web app with lossless Markdown round-trip for the wiki dialect, draw.io viewer and embedded editor, Mermaid, version diff and restore, search and Ask panel.
- Tooling: Makefile entry point, ruff, mypy, import-linter, pytest (unit, integration, contract suites per port, Hypothesis), Vitest, Playwright, pre-commit, GitHub Actions CI.
- Claude Code setup: CLAUDE.md, 14 skills, 4 agents, permission rules and hooks that format edits and block non-personal AWS profiles.
- Documentation: architecture, local development, deployment, MCP, API, testing, coding standards, security, costs, runbook and ADRs.
