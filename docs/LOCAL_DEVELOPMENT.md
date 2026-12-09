# Local development

The local runtime (`WIKI_RUNTIME=local`) runs the whole wiki on your laptop for free: SQLite for data and search, files on disk for content and attachments, fastembed for embeddings and Ollama (or the Anthropic API) for Ask AI.

## 1. Prerequisites

| Tool | Version | Needed for | Install |
|---|---|---|---|
| Python | 3.12 | the API | `uv python install 3.12` (uv manages it; no system Python needed) |
| uv | 0.13+ | Python dependencies | [docs.astral.sh/uv](https://docs.astral.sh/uv/getting-started/installation/) (or `pip install --user uv`) |
| Node.js | 24 LTS | the web app | [nodejs.org](https://nodejs.org) or `nvm install 24` |
| GNU make | 4+ | every task | macOS/Linux: preinstalled or `brew install make`; Windows: `uv tool install gnumake` |
| Git (with Git Bash on Windows) | any | the Makefile shell on Windows | [git-scm.com](https://git-scm.com) |
| Ollama | optional | Ask AI with a local model | [ollama.com](https://ollama.com), then `ollama pull llama3.2` |
| Anthropic API key | optional | the `haiku` / `haiku-5.5` models | [console.anthropic.com](https://console.anthropic.com) |
| Docker | optional | `docker compose` instead of `make local` | [docker.com](https://www.docker.com) |

> `docs/PROJECT_CONTEXT.md` says Node 20+. Node 20 reached end of life in April 2026, so use Node 24 LTS.

### Windows notes

- Run `make` from PowerShell or Git Bash. The Makefile runs its recipes with Git Bash (`C:\Program Files\Git\bin\bash.exe`); set `GIT_BASH` if Git is installed elsewhere.
- `uv tool install gnumake` puts `make.exe` in `%USERPROFILE%\.local\bin`; make sure that folder is on your PATH (`uv tool update-shell`).
- **Corporate proxy with TLS inspection** (Zscaler and similar): uv fails with `UnknownIssuer` unless it uses the Windows certificate store. Set it once:

  ```powershell
  [Environment]::SetEnvironmentVariable("UV_SYSTEM_CERTS", "1", "User")
  ```

  The Makefile also exports `UV_SYSTEM_CERTS=1` on Windows. The app itself uses the OS certificate store through `truststore` (`WIKI_USE_SYSTEM_CERTS=true`, the default), so fastembed model downloads and Anthropic calls work behind the proxy. For npm, point `NODE_EXTRA_CA_CERTS` at your exported corporate root certificate if `npm ci` fails with certificate errors.

## 2. Install

```bash
git clone <your-repo-url> personal-wiki
cd personal-wiki
make setup
```

`make setup` runs `uv sync --extra local --extra aws`, `npm ci` in `web/`, installs the pre-commit hooks and downloads the pinned draw.io release into `web/public/drawio/` (gitignored).

Optional: `cp .env.example .env` and edit. Every setting has a working default.

## 3. Create the first user

```bash
make user EMAIL=you@example.com NAME="Your Name" ADMIN=1
```

It prompts for a password (at least 10 characters). Without a terminal, pass it in the environment: `WIKI_PASSWORD='...' make user EMAIL=...`. Change it later with `uv run wiki-admin set-password --email you@example.com`.

Admins can add more users in the UI (Admin → Users) or with `make user`. Emails listed in `WIKI_ADMIN_EMAILS` become wiki admins automatically.

## 4. Run

```bash
make local
```

- Web app: <http://localhost:5173> (Vite dev server with hot reload; it proxies `/api` and `/mcp` to the API)
- API: <http://localhost:8000/api/v1> (docs at <http://localhost:8000/api/v1/docs>)
- MCP: <http://localhost:8000/mcp>

`make api` and `make web` run the two halves separately. Stop with Ctrl+C.

Sample content: `make seed` adds example spaces and pages.

Data lives in `data/` (`wiki.db`, `content/`, `files/`). Back it up by copying the folder while the app is stopped, or with `make export ENV=local`. Delete `data/` to start over.

## 5. Models for Ask AI

Model aliases come from `app/config.py`; pick one per request, per space (space settings) or globally with `WIKI_DEFAULT_MODEL`.

| Alias | Provider | Needs |
|---|---|---|
| `local` (default) | Ollama `llama3.2` | `ollama pull llama3.2` and Ollama running at `WIKI_OLLAMA_URL` |
| `extractive` | none: returns the best matching passages with citations | nothing (good for offline use and tests) |
| `haiku` | Anthropic API, Claude Haiku 4.5 | `ANTHROPIC_API_KEY` |
| `haiku-5.5` | Anthropic API, Claude Haiku 5.5 | `ANTHROPIC_API_KEY` |

Custom aliases: `WIKI_MODELS='{"local":"ollama:qwen3:8b","extractive":"extractive:"}'`. Providers are `ollama`, `anthropic`, `bedrock` and `extractive`.

### Embeddings

| `WIKI_EMBEDDER` | What | Notes |
|---|---|---|
| `fastembed` (default) | `BAAI/bge-small-en-v1.5`, 384 dimensions | downloads a small model (under 150 MB) on first use; runs on CPU |
| `hash` | deterministic hashing | no download; semantic search quality is poor; used by tests |
| `bedrock` | Titan Text Embeddings V2 | needs AWS credentials for the `wiki-personal` profile |

After changing the embedder, rebuild the index: `make reembed ENV=local` (or `uv run wiki-admin reindex`).

## 6. Connect Claude through MCP

Create a token (shown once):

```bash
make token ENV=local USER=you@example.com SCOPES=read,write NAME=claude-code
```

**Claude Code** (HTTP; the API must be running):

```bash
claude mcp add --transport http wiki http://localhost:8000/mcp --header "Authorization: Bearer wiki_pat_..."
```

**Claude Desktop** (stdio; no server needed): add to `claude_desktop_config.json`

```json
{
  "mcpServers": {
    "wiki": {
      "command": "uv",
      "args": ["--directory", "C:/path/to/personal-wiki", "run", "wiki-mcp"],
      "env": { "WIKI_TOKEN": "wiki_pat_..." }
    }
  }
}
```

Claude Desktop over HTTP, the tool list and a curl example are in [MCP.md](MCP.md).

## 7. Share with teammates over Tailscale

The local runtime can serve a few people on your tailnet without opening ports to the internet.

1. Build the web app so the API serves it on one port: `make build-web`, then `make api`.
2. Publish it on your tailnet with HTTPS:

   ```bash
   tailscale serve --bg 8000
   ```

   It is now at `https://<machine>.<tailnet>.ts.net`.
3. Tell the app about the new host name and HTTPS, in `.env`:

   ```bash
   WIKI_COOKIE_SECURE=true
   WIKI_MCP_ALLOWED_HOSTS=<machine>.<tailnet>.ts.net,<machine>.<tailnet>.ts.net:*
   ```

   `WIKI_MCP_ALLOWED_HOSTS` is needed because `/mcp` rejects unknown Host headers (DNS-rebinding protection).
4. Create users for your teammates (`make user EMAIL=...`) and add them to spaces.

Use `tailscale serve`, not `tailscale funnel`: funnel exposes the wiki to the public internet.

## 8. Docker (optional)

```bash
docker compose up --build                  # http://localhost:8000
docker compose --profile ollama up --build # with an Ollama container
docker compose exec api /app/.venv/bin/wiki-admin create-user --email you@example.com --admin
```

Data is kept in `./data`. With the Ollama container, set `WIKI_OLLAMA_URL=http://ollama:11434` in `.env` and run `docker compose exec ollama ollama pull llama3.2`.

## 9. Everyday commands

```bash
make lint            # ruff, mypy, import boundaries, eslint, prettier, tsc, cfn-lint
make format          # auto-format
make test            # unit + integration + contract + Vitest
make e2e             # Playwright against the local runtime
make gen-api         # after changing routes: regenerate the typed web client
make help            # everything else
```

## Troubleshooting

| Symptom | Fix |
|---|---|
| `UnknownIssuer` / certificate errors from uv | set `UV_SYSTEM_CERTS=1` (see Windows notes) |
| `make: bash.exe: No such file` | install Git for Windows or set `GIT_BASH` to your `bash.exe` |
| Ask AI answers "upstream_error" | Ollama is not running or the model is not pulled; or use `model: extractive` |
| `421 Invalid Host header` from `/mcp` | add the host to `WIKI_MCP_ALLOWED_HOSTS` |
| Login works but writes return 403 "missing X-Requested-With" | a custom client must send `X-Requested-With: XMLHttpRequest` with cookie auth (the web app does) |
| Search misses a page you just saved | indexing is asynchronous; wait a second. To rebuild everything: `uv run wiki-admin reindex` |
| `database is locked` | another process (for example a second `make api`) is writing; stop it |
