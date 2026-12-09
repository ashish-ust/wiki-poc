# REST API

The REST API lives under `/api/v1` and is the same in both runtimes. The web UI uses it through a client generated from the OpenAPI schema, and MCP tools call the same services.

- Interactive docs: `http://localhost:8000/api/v1/docs`
- OpenAPI schema: `http://localhost:8000/api/v1/openapi.json` (checked in as `web/src/api/openapi.json`; regenerate with `make gen-api`)
- On AWS: `https://<cloudfront-domain>/api/v1/...` (same paths, same origin as the web app, so there is no CORS)

Operation ids in the schema equal the Python function names (for example `get_page`, `update_page`).

## Authentication

| Mode | Used by | How |
|---|---|---|
| Session cookie (local runtime) | the web UI | `POST /api/v1/auth/login` sets the `wiki_session` cookie (HttpOnly, SameSite=Lax, Secure when `WIKI_COOKIE_SECURE=true`, 14 days). Every non-GET request with a cookie must also send `X-Requested-With: XMLHttpRequest` (CSRF protection); otherwise the API answers 403 |
| Cognito JWT (AWS runtime) | the web UI | `Authorization: Bearer <Cognito access or ID token>` obtained through the managed login (PKCE). The API Gateway Lambda authorizer verifies it |
| Personal access token | scripts, agents, MCP | `Authorization: Bearer wiki_pat_...`. Scopes `read`/`write` cap the user's role; an optional space list limits visibility |

Unauthenticated requests get 401. Spaces you cannot read answer 404 (not 403), so their existence is not revealed.

Every request is rate limited per principal (`WIKI_RATE_LIMIT_PER_MINUTE`, default 300/min). On AWS the HTTP API is also throttled (10 requests/s, burst 20).

## Errors

All domain errors share one envelope:

```json
{ "error": { "code": "conflict", "message": "the page changed since base_version", "details": { "base_version": 3, "current_version": 4, "current_title": "Deploy", "current_markdown": "...", "your_markdown": "..." } } }
```

| Status | `code` | When |
|---|---|---|
| 401 | `unauthorized` | missing, invalid or expired credentials |
| 403 | `forbidden` | authenticated but not allowed (role, token scope, archived space, missing CSRF header) |
| 404 | `not_found` | missing, or in a space you cannot read |
| 409 | `conflict` | stale `base_version` (details carry both versions for a merge) |
| 409 | `already_exists` | duplicate space key, page title in the same space, user email |
| 413 | `payload_too_large` | attachment over `WIKI_MAX_ATTACHMENT_MB` (default 50), import over 200 MB |
| 422 | `validation_error` | invalid input (FastAPI request validation errors also use 422, in FastAPI's own `detail` format) |
| 429 | `quota_exceeded` / `rate_limited` | daily Ask AI quota or per-minute rate limit; `Retry-After: 60` is set |
| 502 | `upstream_error` | the LLM or embedding provider failed |

The mapping lives in one place: `app/api/errors.py`.

## Endpoints

### System and auth

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | `{status, runtime, version}`; no auth |
| GET | `/config` | client config: `auth` (`local`\|`cognito`), model aliases, default model, upload limit; no auth |
| POST | `/auth/login` | `{email, password}` → user, sets the session cookie (local runtime only) |
| POST | `/auth/logout` | ends the session |
| GET | `/auth/me` | the current user |

### Spaces

| Method | Path | Purpose |
|---|---|---|
| GET | `/spaces` | spaces you can read, with your role |
| POST | `/spaces` | `{key, name, description?}` creates a space and its home page; you become admin (users only, not tokens) |
| GET | `/spaces/{key}` | one space |
| PATCH | `/spaces/{key}` | `{name?, description?, agent_edits_require_review?, default_model?, archived?}` (space admin) |
| GET | `/spaces/{key}/tree?parent_id=&depth=1` | page tree, lazily (`depth` 1–10) |
| GET | `/spaces/{key}/members` | members and roles |
| PUT | `/spaces/{key}/members` | `{email, role}` adds or changes a member (`viewer`\|`editor`\|`admin`) |
| DELETE | `/spaces/{key}/members/{user_id}` | removes a member (the last admin cannot be removed) |
| GET | `/spaces/{key}/templates` | page templates |
| PUT | `/spaces/{key}/templates/{name}` | `{markdown}` creates or replaces a template |
| DELETE | `/spaces/{key}/templates/{name}` | deletes a template |
| GET | `/spaces/{key}/export` | the whole space as a Markdown zip |
| POST | `/spaces/{key}/import` | multipart `file` (zip of `.md`), optional form field `prefix`; folders become parent pages |

### Pages

| Method | Path | Purpose |
|---|---|---|
| POST | `/pages` | `{space_key, title, markdown?, parent_id?, labels?, message?}` → `{status, page, draft}` |
| GET | `/pages/{page_id}?version=` | Markdown + metadata (a specific version when `version` is given) |
| GET | `/pages/by-path?path=PROJ/Parent/Child&version=` | the same, by title path |
| GET | `/pages/lookup?q=&space=&limit=10` | title search for `[[links]]` (search-as-you-type) |
| GET | `/recent?since=&space=&limit=20` | recently changed pages |
| PUT | `/pages/{page_id}` | `{markdown, base_version, mode?, section_heading?, message?, title?}` publishes a new version; `mode` is `replace` (default), `append` or `section`; 409 on a stale `base_version` |
| DELETE | `/pages/{page_id}` | deletes a page without children |
| POST | `/pages/{page_id}/move` | `{parent_id?, before_id?, after_id?}` reparent and/or reorder |
| POST | `/pages/{page_id}/copy` | `{target_space_key?, parent_id?, title?}` |
| PUT | `/pages/{page_id}/labels` | `{labels: [...]}` |
| GET | `/pages/{page_id}/backlinks` | pages that link here |
| GET | `/labels` | labels with page counts |
| GET | `/labels/{label}/pages` | pages with a label |

In spaces with agent review mode on, writes made with a token return `status: "pending_review"` and a `draft` instead of publishing.

### Versions, drafts and locks

| Method | Path | Purpose |
|---|---|---|
| GET | `/pages/{page_id}/versions` | history, newest first |
| GET | `/pages/{page_id}/versions/{version}` | one version with its Markdown |
| POST | `/pages/{page_id}/versions/{version}/restore` | `{message?}` restores as a new version |
| GET | `/pages/{page_id}/draft` | your draft, or `null` |
| GET | `/pages/{page_id}/drafts` | all drafts (editors see agent drafts awaiting review) |
| PUT | `/pages/{page_id}/draft` | `{title, markdown, base_version, message?}` autosave (the UI calls it every 5 s) |
| DELETE | `/pages/{page_id}/draft` | discards your draft |
| POST | `/pages/{page_id}/publish` | `{message?, owner?}` publishes your draft, or the draft of `owner` (for example `agent:bot`) |
| POST | `/pages/{page_id}/lock` | "currently editing" heartbeat (60 s TTL) → lock status |
| GET | `/pages/{page_id}/lock` | who is editing |
| DELETE | `/pages/{page_id}/lock` | releases your lock |

### Attachments and diagrams

| Method | Path | Purpose |
|---|---|---|
| GET | `/pages/{page_id}/attachments` | attachments |
| POST | `/pages/{page_id}/attachments` | multipart `file` upload (limit `WIKI_MAX_ATTACHMENT_MB`) |
| POST | `/pages/{page_id}/attachments/presign` | `{name, content_type?, size}` → a presigned upload on AWS, or `null` (then use the multipart endpoint) |
| POST | `/pages/{page_id}/attachments/{name}/complete` | records a presigned upload once it finished |
| GET | `/pages/{page_id}/attachments/{name}?ref=` | download (a specific version with `ref`); images and PDFs are served inline, everything else as a download; on AWS it redirects to a presigned S3 URL |
| GET | `/pages/{page_id}/attachments/{name}/versions` | attachment versions |
| DELETE | `/pages/{page_id}/attachments/{name}` | deletes an attachment |
| GET | `/pages/{page_id}/diagrams/{filename}` | draw.io XML + extracted text |
| PUT | `/pages/{page_id}/diagrams/{filename}` | `{xml, svg?, message?}` saves a new diagram version (and its SVG snapshot) |

### Comments and export

| Method | Path | Purpose |
|---|---|---|
| GET | `/pages/{page_id}/comments` | comments, oldest first |
| POST | `/pages/{page_id}/comments` | `{text, anchor_text?}` |
| PATCH | `/pages/{page_id}/comments/{comment_id}` | `{resolved}` resolve or reopen |
| DELETE | `/pages/{page_id}/comments/{comment_id}` | delete (author or space admin) |
| GET | `/pages/{page_id}/export` | the page as a Markdown zip |

### Search and Ask AI

| Method | Path | Purpose |
|---|---|---|
| GET | `/search?q=&mode=hybrid&space=&label=&limit=10` | ranked snippets; `mode` is `hybrid`, `keyword` or `semantic`; matches wrapped in `«»` |
| POST | `/ask` | `{question, spaces?, model?, history?}` → `{answer, citations, model, input_tokens, output_tokens, covered, prompt_version}` |

`history` is the previous turns (`[{role: "user"|"assistant", content}]`, at most 12) so follow-up questions keep context. `model` is an alias from `/config` (`local`, `extractive`, `haiku`, `haiku-5.5` locally; `nova-lite`, `haiku`, `haiku-5.5` on AWS). `covered: false` means the docs did not answer the question.

### Tokens

| Method | Path | Purpose |
|---|---|---|
| GET | `/tokens` | your tokens (no secrets) |
| POST | `/tokens` | `{name, scopes?: ["read"], spaces?: ["PROJ"], expires_in_days?: 90}` → the token with its `secret`, shown once |
| DELETE | `/tokens/{token_id}` | revokes a token (`token_id` is the `id` from the list) |

Only users (not tokens) can create tokens.

### Admin

| Method | Path | Purpose |
|---|---|---|
| GET | `/admin/users` | all users (wiki admin) |
| POST | `/admin/users` | `{email, name, password, is_admin?}` creates a local user (local runtime only; on AWS invite users in Cognito) |
| POST | `/admin/reindex` | enqueues a forced re-index of every page |

## Examples

Local, with a token:

```bash
TOKEN=wiki_pat_...
API=http://localhost:8000/api/v1

curl -s -H "Authorization: Bearer $TOKEN" "$API/spaces"

curl -s -H "Authorization: Bearer $TOKEN" "$API/search?q=deploy&mode=hybrid&limit=5"

curl -s -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  "$API/pages" -d '{"space_key":"PROJ","title":"Release notes","markdown":"# Release notes\n\n:::info\nDraft\n:::\n"}'

# update with optimistic locking (use the version you read)
curl -s -X PUT -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  "$API/pages/01j..." -d '{"markdown":"\n- one more item\n","base_version":1,"mode":"append"}'

curl -s -X POST -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  "$API/ask" -d '{"question":"How do I roll back a deploy?","model":"extractive"}'

curl -s -H "Authorization: Bearer $TOKEN" -F "file=@architecture.drawio" \
  "$API/pages/01j.../attachments"
```

Local, with a session cookie (what the browser does):

```bash
curl -s -c jar.txt -H "Content-Type: application/json" \
  http://localhost:8000/api/v1/auth/login -d '{"email":"you@example.com","password":"..."}'
curl -s -b jar.txt -X POST -H "X-Requested-With: XMLHttpRequest" -H "Content-Type: application/json" \
  http://localhost:8000/api/v1/spaces -d '{"key":"PROJ","name":"My project"}'
```

On Windows PowerShell use `curl.exe` (not the `curl` alias) and escape the inner quotes, or use Git Bash.
