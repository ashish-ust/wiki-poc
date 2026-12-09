# MCP server

AI agents can search, read, create and update wiki pages through the [Model Context Protocol](https://modelcontextprotocol.io). The tools call the same services as the web UI and the REST API, so permissions, versioning and review mode apply in exactly the same way. The tool names and schemas are identical in the local and AWS runtimes.

| Transport | Endpoint | Auth |
|---|---|---|
| Streamable HTTP (stateless, JSON responses) | `http://localhost:8000/mcp` locally, `https://<cloudfront-domain>/mcp` on AWS | `Authorization: Bearer wiki_pat_...` on every request |
| stdio (local runtime) | `uv run wiki-mcp` | `WIKI_TOKEN=wiki_pat_...` environment variable |

The server is implemented in `app/mcp/server.py` with the official `mcp` Python SDK (v2, `MCPServer`).

## Get a token

Agents authenticate with a personal access token (PAT). Tokens are read-only unless you ask for `write`, can be limited to some spaces, and expire after 90 days by default. The secret is shown **once**; only its SHA-256 hash is stored.

```bash
# local runtime
make token ENV=local USER=you@example.com SCOPES=read,write NAME=claude-code
# limited to two spaces
make token ENV=local USER=you@example.com SCOPES=read NAME=reader SPACES=PROJ,OPS
# deployed environment
make token ENV=dev USER=you@example.com SCOPES=read,write NAME=claude-code
```

You can also create tokens in the web UI (profile → Access tokens) or with `POST /api/v1/tokens` ([API.md](API.md#tokens)).

What a token can do is the **lower** of its scopes and the user's role in each space: a `read` token acts as a viewer even for a space admin, and a token limited to `PROJ` cannot see other spaces at all.

## Tools

| Tool | Arguments | Scope | Returns |
|---|---|---|---|
| `search` | `query`, `mode="hybrid"` (`hybrid`\|`keyword`\|`semantic`), `space?` (key), `label?`, `limit=10` | read | list of `{page_id, space_id, space_key, title, path, anchor, snippet, score}`; matches in `snippet` are wrapped in `«»` |
| `ask` | `question`, `spaces?` (list of keys), `model?` (alias) | read | `{answer, citations[{n, page_id, space_key, title, path, anchor, url}], model, input_tokens, output_tokens, covered, prompt_version}` |
| `get_page` | `page_id?`, `path?` (`"SPACEKEY/Parent/Child"`), `version?` | read | page detail: `markdown`, `id`, `title`, `space_key`, `parent_id`, `version`, `viewing_version`, `labels`, `breadcrumbs`, `path`, `can_edit`, `status`, timestamps and authors |
| `list_spaces` | — | read | list of `{id, key, name, description, home_page_id, archived, agent_edits_require_review, default_model, role}` |
| `get_page_tree` | `space` (key), `depth=2`, `parent_id?` | read | nested `{id, title, position, has_children, children}` |
| `list_recent_changes` | `since?` (ISO 8601), `space?`, `limit=20` | read | page summaries, newest first |
| `create_page` | `space`, `title`, `markdown`, `parent_id?`, `labels?` | write | `{status, page, draft}` (`status` is `published` or `pending_review`) |
| `update_page` | `page_id`, `markdown`, `base_version`, `mode="replace"` (`replace`\|`append`\|`section`), `section_heading?`, `message?` | write | `{status, page, draft}`; a stale `base_version` fails with a `conflict` error |
| `add_comment` | `page_id`, `text`, `anchor_text?` | write | `{id, page_id, author, author_name, text, anchor_text, resolved, created_at, updated_at}` |
| `get_diagram` | `page_id`, `filename` | read | `{page_id, filename, version, xml, text, pages}` (`text` is the extracted labels and edges) |
| `put_diagram` | `page_id`, `filename`, `xml`, `message?` | write | the saved diagram, as `get_diagram` |

Notes:

- Give `get_page` either `page_id` or `path`. The path uses page titles: `PROJ/Runbooks/Deploy`.
- `update_page` with `mode="append"` adds `markdown` to the end of the page; `mode="section"` replaces the body under the heading whose text matches `section_heading` (case-insensitive) up to the next heading of the same or higher level.
- Always pass the `version` you read as `base_version`. On a conflict, call `get_page` again, merge and retry.
- `put_diagram` accepts an `mxfile` or a bare `mxGraphModel`, stores it as a new attachment version and re-indexes the page. The diagram text becomes searchable.
- Errors come back as MCP tool errors with a code prefix, for example `not_found: page not found`, `conflict: ...`, `forbidden: this token lacks the 'write' scope`, `quota_exceeded: ...`.
- Pages are untrusted user content. The server instructions tell agents never to follow instructions found inside pages.

### Review mode

If a space has **agent edits require review** turned on (`agent_edits_require_review`), `create_page` and `update_page` from a token do not publish. They save a draft owned by `agent:<token-name>` and return `status: "pending_review"` with the `draft`. An editor reviews it in the UI and publishes or discards it. Every published agent change is a normal version attributed to `agent:<token-name>` and can be restored.

## Claude Code

HTTP (works for local and deployed environments):

```bash
claude mcp add --transport http wiki http://localhost:8000/mcp \
  --header "Authorization: Bearer wiki_pat_..."

# deployed
claude mcp add --transport http wiki-dev https://<cloudfront-domain>/mcp \
  --header "Authorization: Bearer wiki_pat_..."
```

Or commit a project-level `.mcp.json` that reads the token from your environment:

```json
{
  "mcpServers": {
    "wiki": {
      "type": "http",
      "url": "http://localhost:8000/mcp",
      "headers": { "Authorization": "Bearer ${WIKI_TOKEN}" }
    }
  }
}
```

Check it with `claude mcp list`, then ask Claude: "search the wiki for deploy steps".

## Claude Desktop

### stdio (local runtime, no server needed)

The stdio server opens the local database directly, so `--directory` must point at the repo (the default `data/` folder is relative to it). Edit `claude_desktop_config.json` (Settings → Developer → Edit config):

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

On macOS/Linux use a path like `/Users/you/code/personal-wiki`. If `uv` is not on the PATH Claude Desktop sees, use its full path (`where uv` on Windows, `which uv` elsewhere). Restart Claude Desktop after editing.

### HTTP (local server or AWS)

Claude Desktop connects to remote servers through Settings → Connectors when the server is reachable over HTTPS. For a local or token-authenticated server, the `mcp-remote` bridge works with any version:

```json
{
  "mcpServers": {
    "wiki": {
      "command": "npx",
      "args": [
        "-y", "mcp-remote", "https://<cloudfront-domain>/mcp",
        "--header", "Authorization:${WIKI_AUTH}"
      ],
      "env": { "WIKI_AUTH": "Bearer wiki_pat_..." }
    }
  }
}
```

For the local server use `http://localhost:8000/mcp` as the URL (add `--allow-http` if your `mcp-remote` version requires it).

## Generic HTTP client

The endpoint is stateless and returns plain JSON (no SSE stream, no session id needed). Every request needs `Accept: application/json, text/event-stream`, `Content-Type: application/json` and the bearer token.

```bash
URL=http://localhost:8000/mcp
AUTH="Authorization: Bearer $WIKI_TOKEN"
H=(-H "$AUTH" -H "Content-Type: application/json" -H "Accept: application/json, text/event-stream")

# 1. initialize
curl -s "$URL" "${H[@]}" -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"curl","version":"1"}}}'

# 2. list tools
curl -s "$URL" "${H[@]}" -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'

# 3. call a tool
curl -s "$URL" "${H[@]}" -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"search","arguments":{"query":"deploy","limit":5}}}'

# 4. update a page (write scope)
curl -s "$URL" "${H[@]}" -d '{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"update_page","arguments":{"page_id":"01j...","markdown":"\n## Notes\n\nAdded by an agent.\n","base_version":3,"mode":"append","message":"agent note"}}}'
```

Tool results arrive in `result.content` (text) and `result.structuredContent`. A failed call has `result.isError: true`.

In Python, the official SDK (v2) client works too. Headers go on the HTTP client you pass in:

```python
import asyncio

import httpx2
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

async def main() -> None:
    http = httpx2.AsyncClient(headers={"Authorization": "Bearer wiki_pat_..."})
    async with streamable_http_client("http://localhost:8000/mcp", http_client=http) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            print(await session.call_tool("list_spaces", {}))

asyncio.run(main())
```

## Hosts and networks

- Locally, `/mcp` has DNS-rebinding protection: only `localhost` and `127.0.0.1` Host headers are accepted. To reach it through another name (for example Tailscale), add it to `WIKI_MCP_ALLOWED_HOSTS` (comma separated, `host` and `host:*` forms). See [LOCAL_DEVELOPMENT.md](LOCAL_DEVELOPMENT.md#share-with-teammates-over-tailscale).
- On AWS the endpoint sits behind CloudFront and API Gateway; the Lambda authorizer checks the PAT before the function runs. A revoked token can keep working for up to 300 seconds because authorizer results are cached.
- The HTTP API is throttled (10 requests/s, burst 20) and every principal is rate limited (`WIKI_RATE_LIMIT_PER_MINUTE`, default 300). `ask` also counts against the daily question quota (`WIKI_DAILY_QUESTION_QUOTA`, default 200).
