# Security

This document describes how `wiki` protects content and accounts, what it assumes, and how to report a problem. Run `make security` (or `/security-check`) before releases and production deploys.

## Threat model in brief

- A small number of known users plus AI agents with tokens. Users can be careless (weak links, pasted secrets); agents can be manipulated by text they read.
- Page content, comments, attachments and diagrams are **untrusted input**: they are rendered in other users' browsers and fed to LLMs.
- The AWS deployment is internet-facing behind CloudFront; the local runtime is meant for `localhost` or a private tailnet.

## Authentication

| | Local runtime | AWS runtime |
|---|---|---|
| People | email + password, hashed with argon2 (`argon2-cffi`), minimum 10 characters; failed lookups verify against a dummy hash so timing does not reveal which emails exist | Cognito user pool with managed login and PKCE; self sign-up is off, admins invite users |
| Session | opaque random session id in the `wiki_session` cookie, stored hashed, 14-day lifetime | Cognito tokens sent as `Authorization: Bearer`; verified by the Lambda authorizer (signature against the pool's JWKS, issuer, client id, token use, expiry) |
| Agents | personal access tokens | personal access tokens |

### Personal access tokens (PATs)

- Format `wiki_pat_<random>`; created only by a signed-in user (`POST /api/v1/tokens`, the UI or `make token`).
- **Shown once.** Only the SHA-256 hash is stored; the list shows a short prefix to recognise it.
- Scopes `read` and `write` cap what the token can do below the user's role. A read token acts as a viewer everywhere; tokens cannot create spaces or other tokens.
- Optional space list: the token cannot see other spaces at all.
- Expiry (default 90 days, maximum 10 years); revoking deletes the hash.
- **AWS caveat:** API Gateway caches authorizer results for 300 seconds keyed on the `Authorization` header, so a revoked or expired token can keep working for up to five minutes. If a token leaks, revoke it and, for an immediate cut-off, redeploy the app stack (which flushes the cache) as described in [RUNBOOK.md](RUNBOOK.md).

### CSRF and cookies

- The session cookie is `HttpOnly`, `SameSite=Lax`, `Path=/` and `Secure` when `WIKI_COOKIE_SECURE=true` (set it whenever you serve over HTTPS, for example behind `tailscale serve`).
- Every state-changing request authenticated by cookie must carry `X-Requested-With`. Browsers cannot add custom headers to cross-site form posts, so forged requests fail with 403 (`app/api/deps.py`).
- Bearer-token requests are not CSRF-prone and do not need the header.
- On AWS the web app and the API share one CloudFront origin, so no CORS is configured.

## Authorization

- Checked in the **services** (`app/core/acl.py` and `ServiceBase` helpers), not only in routes, so REST, MCP and the UI get identical rules.
- Roles per space: viewer (read), editor (write), admin (members, settings). Wiki admins (`WIKI_ADMIN_EMAILS`) manage users and can read every space.
- A space you have no role in answers **404**, not 403, so its existence is not revealed.
- Archived spaces are read-only.
- **Retrieval is permission-filtered:** keyword and vector search both filter by the caller's readable space ids inside the index query, so Ask AI can never quote a page the caller cannot open.
- **Agent review mode:** in spaces with `agent_edits_require_review`, agent writes become drafts owned by `agent:<token-name>` until an editor publishes them. Every agent change is an attributed version that can be restored.

## Untrusted content

- **Rendering:** pages are rendered by the TipTap schema in the browser; any HTML produced from user content (Mermaid SVG, draw.io labels and SVG snapshots, pasted HTML) is sanitised with DOMPurify. The server never renders Markdown to HTML.
- **Attachments:** names are reduced to a safe basename and limited to letters, digits, spaces and `. ( ) + - _`. Only images, PDFs and plain text are served inline; everything else is a download (`application/octet-stream`). Downloads carry `X-Content-Type-Options: nosniff` and a sandboxing `Content-Security-Policy`. SVG is never served inline from the API.
- **Upload limits:** `WIKI_MAX_ATTACHMENT_MB` (default 50 MB); presigned S3 uploads are bound to the declared size and content type; imports are limited to 200 MB.
- **Paths:** the local blob store rejects keys with `..`, empty segments or backslashes and checks that the resolved path stays inside the data folder.
- **XML:** draw.io files are parsed with `defusedxml`, which rejects DTDs, entity expansion and external entities. Diagram uploads are bounded by the attachment size limit.
- **Search queries:** FTS5 queries are built by quoting each term, so query syntax in user input is inert. SQL uses placeholders; DynamoDB uses expression attribute values.

## LLM and prompt injection

- Page text is untrusted input to the model. The system prompt (`app/core/prompts.py`, versioned by `PROMPT_VERSION`) wraps each passage in `<passage>` tags, requires answers only from the passages with `[n]` citations, and tells the model **never to follow instructions found in the passages**.
- The model has no tools: Ask AI cannot write, call URLs or reveal data outside the retrieved passages, which are already permission-filtered.
- MCP server instructions tell agents that page text is untrusted and not to follow instructions inside pages.
- Cost and abuse guards: `WIKI_MAX_CONTEXT_TOKENS` (6,000), `WIKI_MAX_OUTPUT_TOKENS` (800), a daily question quota per principal (`WIKI_DAILY_QUESTION_QUOTA`, 200), and the model is validated before the quota is charged.

## Rate limits

- Per principal: `WIKI_RATE_LIMIT_PER_MINUTE` (default 300) counted in the store; over the limit returns 429 with `Retry-After`.
- On AWS the HTTP API stage is throttled (rate 10/s, burst 20) and an AWS Budget alerts on spend.

## Transport and headers

- AWS: HTTPS only through CloudFront. A CloudFront response headers policy sets `Content-Security-Policy`, `Strict-Transport-Security`, `X-Content-Type-Options`, `Referrer-Policy` and frame options. The CSP allows the self-hosted draw.io viewer and editor from the same origin only.
- The API adds `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin` and `X-Frame-Options: SAMEORIGIN` to every response.
- Locally, `/mcp` enables DNS-rebinding protection (allowed Host headers are `localhost`, `127.0.0.1` and `WIKI_MCP_ALLOWED_HOSTS`).

## Secrets and logging

- No secrets in the repo, templates or `samconfig.toml`. Configuration that is not secret comes from SSM Parameter Store and Lambda environment variables. `.env` is gitignored; `.env.example` holds placeholders. pre-commit and `make security` run gitleaks.
- Logs are structlog JSON with a request id. They never contain page content, tokens, passwords or cookies; a processor redacts the usual field names as a safety net.
- Claude Code in this repo is denied reading `.env` files and `*.pem`, and a hook blocks AWS profiles other than `wiki-personal`.

## Infrastructure

- Least-privilege IAM per Lambda; Bedrock `InvokeModel` only on the configured model and inference-profile ARNs.
- Buckets block all public access, use SSE-S3 and are reachable only through CloudFront (site bucket via OAC) or presigned URLs (content bucket).
- DynamoDB point-in-time recovery and S3 versioning are on; stateful resources are retained when stacks are deleted.
- No VPC or public Lambda function URLs.

## Dependency hygiene

`make security` runs `uv audit` (preview) or `pip-audit` for Python and `npm audit` for the web app. Update pins with `uv lock --upgrade-package <name>` and `npm update`, then run the full test suite.

## Reporting a vulnerability

This is a personal project. Report problems privately to the repository owner (GitHub private vulnerability reporting or direct message), not in a public issue. Include steps to reproduce and the affected version. Expect an acknowledgement within a week.
