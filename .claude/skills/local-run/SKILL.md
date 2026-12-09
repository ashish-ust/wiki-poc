---
name: local-run
description: Use when the user asks to "run it locally", "start the wiki", /local-run, or wants sample data and the MCP config for the laptop runtime. Starts the local stack, seeds sample data and prints the URLs and MCP config.
---

# Local run

## Steps

1. **Setup if needed.** If `.venv/` or `web/node_modules/` is missing, run `make setup` (uv sync, npm ci, pre-commit install, draw.io fetch). On Windows behind a TLS-inspecting proxy, `UV_SYSTEM_CERTS=1` must be set (the Makefile sets it for its own commands).
2. **First user.** If `data/wiki.db` does not exist or has no users, ask for an email and create an admin: `make user EMAIL=<email> NAME="<name>" ADMIN=1`. The password prompt needs a terminal; otherwise pass it with `WIKI_PASSWORD=... make user ...` and tell the user to change it later (`uv run wiki-admin set-password --email <email>`).
3. **Seed** (ask first, it adds sample spaces): `make seed`.
4. **Start:** `make local` in the background (API on :8000, web dev server on :5173). Wait for `http://localhost:8000/api/v1/health` to answer.
5. **Models.** Ask AI defaults to the `local` alias (`ollama:llama3.2`). If Ollama is not running, suggest `ollama pull llama3.2`, or `WIKI_DEFAULT_MODEL=extractive` (no LLM, quotes passages), or `ANTHROPIC_API_KEY` with the `haiku` alias.
6. **MCP token:** `make token ENV=local USER=<email> SCOPES=read,write NAME=claude-code`.

## Tell the user

- Web UI: http://localhost:5173 (API docs: http://localhost:8000/api/v1/docs)
- MCP over HTTP: `claude mcp add --transport http wiki http://localhost:8000/mcp --header "Authorization: Bearer wiki_pat_..."`
- MCP over stdio (Claude Desktop): see docs/MCP.md (`uv run wiki-mcp` with `WIKI_TOKEN`).
- Stop with Ctrl+C in the `make local` terminal.
