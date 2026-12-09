# wiki

A self-hosted, Confluence-like documentation system for personal projects. Write pages in a rich editor that stores plain Markdown, draw diagrams with draw.io, search across everything, ask questions that are answered with citations from your own pages, and let AI agents read and write through a REST API and an MCP server.

It runs **free on a laptop** or on **fully serverless AWS** (Mumbai, ap-south-1) for roughly ₹200 a month at medium usage. Nothing is always-on.

## Features

| # | Feature | |
|---|---|---|
| F1 | Spaces | key, home page, members with admin / editor / viewer roles, rename, archive |
| F2 | Page tree | nested pages, drag to reorder or move, copy, breadcrumbs, lazy loading |
| F3 | Editor | TipTap: headings, lists, tables, code with highlighting, panels, expand, status, TOC, task lists, images, `[[page links]]`, Mermaid; lossless Markdown round-trip |
| F4 | Drafts and publish | per-user drafts autosaved every 5 s; publish with a message |
| F5 | Versions | history, side-by-side diff, restore as a new version |
| F6 | Optimistic locking | `base_version` on every save, 409 with both versions and a merge view, "currently editing" heartbeat |
| F7 | Attachments | upload (presigned on AWS), preview images and PDFs, configurable size limit |
| F8 | draw.io | upload `.drawio`, `.xml`, `.drawio.svg`, `.drawio.png`; inline viewer; edit in the embedded editor; compressed diagrams supported |
| F9 | Search | hybrid keyword (BM25) + semantic search, filtered to spaces you can read |
| F10 | Ask AI | answers from many pages with numbered citations, says when the docs don't cover it, model per request, follow-ups |
| F11 | Comments | page comments and comments anchored to text, resolve / reopen |
| F12 | Labels, backlinks, templates | label index, incoming links, templates per space |
| F13 | Export | page or space as a Markdown zip, PDF through the print stylesheet, full export script |
| F14 | Auth | local users or Cognito; personal access tokens (`wiki_pat_...`) with scopes, spaces and expiry |
| F15 | REST and MCP | REST at `/api/v1` (OpenAPI), MCP at `/mcp` and over stdio (`uv run wiki-mcp`) |
| F16 | Agent review mode | per space: agent edits become drafts for an editor to approve |

## Quick start (local, about 5 minutes)

Prerequisites: [uv](https://docs.astral.sh/uv/), Node.js 24 LTS, GNU make and Git. Ollama is optional (for Ask AI with a local model). Full details, including Windows and proxy notes, are in [docs/LOCAL_DEVELOPMENT.md](docs/LOCAL_DEVELOPMENT.md).

**macOS / Linux**

```bash
git clone <your-repo-url> personal-wiki && cd personal-wiki
make setup
make user EMAIL=you@example.com NAME="You" ADMIN=1
make local
```

**Windows (PowerShell)**

```powershell
pip install --user uv          # or the official installer
uv tool install gnumake        # provides make.exe; Git for Windows provides the shell
git clone <your-repo-url> personal-wiki; cd personal-wiki
make setup
make user EMAIL=you@example.com NAME="You" ADMIN=1
make local
```

Open <http://localhost:5173>, log in and create a space. Optional: `make seed` loads sample pages; `ollama pull llama3.2` enables Ask AI with the default local model (or choose the `extractive` model, which needs no LLM).

### Connect an AI agent (MCP)

```bash
make token ENV=local USER=you@example.com SCOPES=read,write NAME=claude-code
claude mcp add --transport http wiki http://localhost:8000/mcp --header "Authorization: Bearer wiki_pat_..."
```

Claude Desktop and other clients: [docs/MCP.md](docs/MCP.md).

## Deploy to AWS

A step-by-step first deployment, with both the Claude Code path (`/deploy dev`) and the manual `make` path, is in [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). Costs are in [docs/COSTS.md](docs/COSTS.md).

## Documentation

| Doc | What's in it |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | runtimes, ports and adapters, data model, Markdown dialect, sequences |
| [LOCAL_DEVELOPMENT.md](docs/LOCAL_DEVELOPMENT.md) | setup, models, MCP, Tailscale sharing, Docker |
| [DEPLOYMENT.md](docs/DEPLOYMENT.md) | first AWS deployment, updates, rollback, teardown |
| [API.md](docs/API.md) | REST endpoints, auth, errors, curl examples |
| [MCP.md](docs/MCP.md) | MCP tools and client configuration |
| [TESTING.md](docs/TESTING.md) | test levels, contract suites, property tests, e2e |
| [CODING_STANDARDS.md](docs/CODING_STANDARDS.md) | Python, TypeScript, tests, commits |
| [SECURITY.md](docs/SECURITY.md) | auth, authorization, tokens, sanitising, prompt injection |
| [COSTS.md](docs/COSTS.md) | AWS line items and what would break the cost model |
| [RUNBOOK.md](docs/RUNBOOK.md) | common failures and fixes |
| [adr/](docs/adr/) | architecture decision records |
| [PROJECT_CONTEXT.md](docs/PROJECT_CONTEXT.md) | the full requirements and design |
| [CONTRIBUTING.md](CONTRIBUTING.md) | branches, commits, reviews |
| [CLAUDE.md](CLAUDE.md), [.claude/skills/README.md](.claude/skills/README.md) | working with Claude Code in this repo |
| [docs/AI_ASSISTANTS.md](docs/AI_ASSISTANTS.md) | using GitHub Copilot alongside Claude Code; keeping both configs in sync |

## Project layout

```
app/        Python backend: core services, ports, local + AWS adapters, FastAPI, MCP, Lambda handlers
web/        React + TypeScript + TipTap frontend
infra/      AWS SAM templates (data and app stacks)
scripts/    deploy, tokens, export/import, re-embed, seed, cost report
tests/      unit, integration, contract (per port, against every adapter)
docs/       documentation and ADRs
```

Every task goes through the Makefile: `make help` lists the targets.

## License

[MIT](LICENSE)
