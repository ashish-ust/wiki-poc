---
name: security-check
description: Use when the user asks for a security check or audit, /security-check, before a prod deploy or a release. Runs gitleaks and dependency audits, scans the templates for IAM wildcards and public buckets, and reviews PAT handling.
---

# Security check

## Steps

1. **Automated:** `make security` (`scripts/security_check.py`): gitleaks over the repo, `uv audit` / `pip-audit` for Python, `npm audit --omit=dev` for `web/`, and template checks.
2. **Templates** (`infra/*.yaml`), if `make security` did not already cover it:
   - IAM statements with `Resource: "*"` or `Action: "*"` / `service:*` (CloudWatch `PutMetricData` and X-Ray are the only acceptable `*` resources).
   - Bedrock `InvokeModel` limited to the configured model and inference-profile ARNs.
   - S3 buckets have `PublicAccessBlockConfiguration` all true, SSE, and the site bucket is reachable only through CloudFront OAC.
   - CloudFront response headers policy sets CSP, HSTS, `X-Content-Type-Options`, `frame-ancestors`.
3. **Code review** with the `security-reviewer` agent on: `app/core/identity.py` (PATs hashed with SHA-256, shown once, scopes cap roles), `app/adapters/local/local_auth.py` (argon2, session cookie flags), `app/api/deps.py` (CSRF header on cookie writes), the Lambda authorizer, `app/core/drawio.py` (defusedxml), `app/adapters/local/fs_blobs.py` (path traversal), `app/core/prompts.py` (untrusted context), and the web Markdown renderer (DOMPurify).
4. **Secrets in history:** `git log -p | gitleaks stdin` is expensive; only if the user asks.

## Report

Findings ranked (critical, high, medium, low) with `path:line` and a fix. Never print a secret that was found: show the file, line and rule only.
