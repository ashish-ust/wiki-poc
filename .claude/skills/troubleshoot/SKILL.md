---
name: troubleshoot
description: Use when something is broken in a deployed environment - /troubleshoot dev, "the API returns 500", "search is stale", "login loops", "Ask AI fails". Reads CloudWatch logs and metrics, checks the DLQ and diagnoses cold starts, 4xx/5xx and Bedrock errors. Read-only unless the user approves a fix.
---

# Troubleshoot

Argument: environment (`dev` default, or `prod`). Use only the `wiki-personal` profile and `ap-south-1`. Everything here is read-only; any fix that changes resources needs the user's approval.

## Steps

1. **Smoke test:** `make smoke ENV=<env>`. Note which check fails.
2. **Logs:** `make logs ENV=<env> FN=api`, then `FN=indexer` and `FN=authorizer`. Logs are structlog JSON: filter on `level=error`, `request_id`, `event`.
3. **Match the symptom** to docs/RUNBOOK.md:
   - **401/403 from the API:** authorizer logs (expired JWT, wrong audience, revoked PAT - remember the 300 s authorizer cache).
   - **CloudFront 403 on `/api/*`:** origin request policy must be `AllViewerExceptHostHeader`; check the behaviour paths `/api/*` and `/mcp*`.
   - **Cognito login loop:** callback/logout URLs vs the CloudFront domain, `config.json` from `make deploy-web`.
   - **5xx with `upstream_error`:** Bedrock `AccessDeniedException` (model access or inference profile not enabled) or `ThrottlingException` (check the Bedrock throttle alarm).
   - **Search missing new pages:** the indexer. Check the SQS queue depth and the DLQ (`aws sqs get-queue-attributes --queue-url <dlq> --attribute-names ApproximateNumberOfMessages --profile wiki-personal`), and the FTS file `index/fts.sqlite` ETag conflict messages in indexer logs.
   - **Slow first request:** cold start (expected; principle: no provisioned concurrency). Report Init Duration from the `REPORT` lines.
4. **Metrics/alarms:** `aws cloudwatch describe-alarms --state-value ALARM --profile wiki-personal --region ap-south-1`.
5. **Propose a fix** with the exact command or code change. For redriving the DLQ or redeploying, ask first.

## Report

Symptom, evidence (log lines with request IDs, never tokens or page content), root cause, fix applied or proposed.
