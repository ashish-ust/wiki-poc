# wiki web app

React 19 + TypeScript (strict) + Vite single-page app for the wiki. Markdown is the source
of truth: the TipTap editor parses it on load and serializes it on save.

```bash
npm ci                 # install (Node 24+)
npm run dev            # http://localhost:5173, proxies /api and /mcp to :8000 (WIKI_API_URL to change)
npm run lint           # eslint (strict type-checked rules)
npm run format:check   # prettier
npm run typecheck      # tsc --noEmit
npm run test           # vitest: unit, component and Markdown round-trip property tests
npm run e2e            # playwright: starts the API on :8010 and Vite on :5174
npm run gen-api        # regenerate src/api/schema.d.ts from src/api/openapi.json
```

From the repo root, `make local`, `make lint`, `make test`, `make e2e` and `make gen-api` wrap these.

## Layout

| Path              | What                                                                                                                                                                         |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `src/api/`        | Generated OpenAPI types, the `openapi-fetch` client and auth middleware, TanStack Query hooks, multipart upload                                                              |
| `src/auth/`       | Runtime config (`/config.json`, else `GET /api/v1/config`), local cookie login, Cognito PKCE                                                                                 |
| `src/editor/`     | TipTap schema, custom directive nodes (`:::panel`, `:::expand`, `::status`, `::toc`, `::drawio`, `[[links]]`, mermaid), editor, viewer, round-trip tests and golden fixtures |
| `src/drawio/`     | Self-hosted draw.io viewer loader and embedded editor (postMessage JSON protocol)                                                                                            |
| `src/layout/`     | Shell, top bar, sidebar, lazy page tree with drag-and-drop                                                                                                                   |
| `src/pages/`      | Route screens                                                                                                                                                                |
| `src/components/` | Shared panels and dialogs (Ask AI, diff, merge, comments, attachments)                                                                                                       |
| `e2e/`            | Playwright tests and fixtures                                                                                                                                                |

draw.io is not committed: `make fetch-drawio` (or `bash scripts/fetch_drawio.sh`) installs the
pinned release into `public/drawio/`.
