# Runbook (AWS)

Common failures in a deployed environment and how to fix them. Every command uses the
`wiki-personal` profile; set `P="--profile wiki-personal --region ap-south-1"` first. Logs:
`make logs ENV=dev FN=api|indexer|authorizer` (CloudWatch, kept 7 days). With Claude:
`/troubleshoot dev` reads logs and metrics and only changes anything after you approve.

Resource names: functions `wiki-<env>-api|indexer|authorizer`, queue `wiki-<env>-index`,
DLQ `wiki-<env>-index-dlq`, table `wiki-<env>`, buckets `wiki-<env>-content-<account>` and
`wiki-<env>-site-<account>`, vector bucket `wiki-<env>-vectors-<account>` (index `chunks`).

## Messages in the DLQ (alarm `wiki-<env>-index-dlq`)

An index job failed three times. Search results for that page are stale; the page itself is
fine (Markdown in S3 is the source of truth).

1. Find the error: `make logs ENV=dev FN=indexer` and look for `indexer.job_failed`.
2. Peek at the messages (does not delete them):

   ```bash
   aws sqs receive-message --queue-url "$(aws sqs get-queue-url --queue-name wiki-dev-index-dlq $P --query QueueUrl --output text)" \
     --max-number-of-messages 10 --visibility-timeout 0 $P
   ```

3. Fix the cause (usually Bedrock access or throttling, below, or an unreadable diagram).
4. Move them back to the main queue (SQS console → the DLQ → *Start DLQ redrive*), or
   discard them and rebuild everything with `make reembed ENV=dev`.

Jobs are idempotent per (page, version), so redriving twice is harmless.

## Bedrock `AccessDeniedException`

Ask AI or indexing fails with `AccessDeniedException` / "You don't have access to the model".

- **Model access not enabled** in ap-south-1: Bedrock console → *Model access*; enable Titan
  Text Embeddings V2, Nova Lite and any Claude model you use (Anthropic needs the use-case
  form once). See DEPLOYMENT.md step 3.
- **Claude selected but `EnableClaude=false`**: the model is not in `WIKI_MODELS` (API returns
  a validation error) or not in the IAM policy. Set `EnableClaude=true` in
  `infra/samconfig.toml` and `make deploy-app`.
- **Wrong ID for the region**: Mumbai uses the inference profiles
  `apac.amazon.nova-lite-v1:0`, `in.anthropic.claude-haiku-4-5-20251001-v1:0` and
  `global.anthropic.claude-haiku-5-5`. Check what exists:
  `aws bedrock list-inference-profiles $P --query "inferenceProfileSummaries[].inferenceProfileId"`.
- **SCP or region opt-out** in an organization account: the profile may route to a region
  your organization blocks. Use a personal account (DEPLOYMENT.md step 1).

## Bedrock throttling (alarm `wiki-<env>-bedrock-throttles`)

`ThrottlingException` in the logs. Embedding retries automatically (adaptive retry mode). If
it persists: lower the indexer pressure (it already runs one batch at a time), spread big
imports out, or ask for a quota increase in *Service Quotas → Amazon Bedrock*.

## FTS index conflicts or a stale keyword index

The keyword index is one SQLite file, `index/fts.sqlite`, in the content bucket. Only the
indexer writes it (reserved concurrency 1); each upload is a conditional write on the ETag it
started from.

- `fts.upload_conflict` warnings: another writer uploaded in between (for example
  `scripts/reembed.py` from a laptop while the indexer ran). The writer re-downloads, replays
  its changes and retries; nothing to do unless you see `could not upload the FTS index after
  repeated conflicts`, which means two writers are running continuously: stop one.
- Keyword search lags semantic search by up to `WIKI_FTS_REFRESH_SECONDS` (60 s): readers
  re-check the ETag that often.
- The file is corrupt or missing: delete it and rebuild (`aws s3 rm
  s3://wiki-dev-content-<account>/index/fts.sqlite $P`, then `make reembed ENV=dev`). Old
  copies are kept 7 days as noncurrent versions if you prefer to restore one.

### FTS5 missing in the Lambda runtime

Search fails with `this Python's sqlite3 has no FTS5`. The `python3.12` runtime's `sqlite3` is
expected to include FTS5 (the smoke test's search check proves it on first deploy). If it does
not, there is no `pysqlite3-binary` wheel for Linux arm64; switch the functions to
`x86_64` in `infra/app.yaml`, build with `--python-platform x86_64-manylinux_2_34`, and add
`pysqlite3-binary` to the `aws` extra; `app/adapters/aws/fts_s3.py` picks it up automatically.

## Cognito login loop

The browser bounces between the wiki and the Cognito page, or lands on an error page.

- **Callback URL mismatch**: the app client allows `https://<SiteUrl>/auth/callback` (and
  `http://localhost:5173/auth/callback` in dev). If you put a custom domain in front, add it
  to `CallbackURLs` / `LogoutURLs` in `infra/app.yaml`.
- **Stale `config.json`**: after re-creating the app stack, the client id changes. Run
  `make deploy-web ENV=dev` to rewrite `config.json`, then hard-reload the page.
- **401 after a successful sign-in**: the API rejects the token. `make logs FN=authorizer`:
  `auth.jwt_rejected reason=audience` means the token is for another client (stale config);
  an expired token means the browser clock is off by minutes.
- **"Login pages unavailable"** on the Cognito domain: managed login needs the branding
  resource (created by the stack) and `ManagedLoginVersion: 2`; redeploy the app stack.
- Users stuck in `FORCE_CHANGE_PASSWORD` must sign in once with the temporary password;
  re-send it with `aws cognito-idp admin-create-user ... --message-action RESEND $P`.

## CloudFront 403 on `/api/*` or `/mcp`

- **403 with an XML body from S3**: the request reached the site bucket instead of the API.
  The distribution's `/api/*` and `/mcp*` behaviours must point at the `api` origin; check
  the distribution in the console, then `make deploy-app`.
- **403 `{"message":"Forbidden"}` from API Gateway**: the authorizer denied the request: no
  `Authorization` header, a revoked or expired PAT, or a JWT for another client. Note the
  authorizer caches decisions for 300 s per header value.
- **401 on GET but POST works**: the `Authorization` header is not forwarded. The API cache
  behaviour must use the stack's `wiki-<env>-api-no-cache` cache policy (it keys on
  `Authorization`, which is what makes CloudFront forward it) with the
  `AllViewerExceptHostHeader` origin request policy.
- **403 on the site after the first deploy**: the site bucket is empty; run
  `make deploy-web ENV=dev`.

## Cold starts

The first request after ~10 idle minutes starts a new Lambda container: 1.5–3 s for the API
(imports FastAPI, the MCP server and boto3, then downloads the FTS file), less for the
authorizer. Later requests take tens of milliseconds. This is the price of paying nothing
when idle; provisioned concurrency would remove it but costs ~$10+/month per function
([COSTS.md](COSTS.md)). To make it smaller: keep `index/fts.sqlite` small (it is downloaded on
cold start) and avoid adding heavy imports to `app/`.

## API returns 429

Either HTTP API throttling (10 requests/s, burst 20, for the whole API) or the per-principal
limit (`WIKI_RATE_LIMIT_PER_MINUTE`, 300) or the daily Ask quota (`WIKI_DAILY_QUESTION_QUOTA`).
The response body says which. Agents should back off and retry after `Retry-After`.

## Changing the embedding model

Titan V2 is 1024 dims. To use another model or size: deploy the data stack with a new
`EmbedDims` value **and a new index name** (an index cannot change dimensions; edit
`IndexName` in `infra/data.yaml`), set `WIKI_BEDROCK_EMBED_MODEL` / `WIKI_EMBED_DIMS` in the
app template, `make deploy-app`, then `make reembed ENV=dev`.
