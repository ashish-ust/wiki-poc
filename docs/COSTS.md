# AWS costs

The AWS runtime is pay-per-use: nothing runs, and almost nothing is billed, when nobody uses
the wiki. There is no VPC, NAT gateway, database server, OpenSearch domain or provisioned
concurrency. Prices are for **ap-south-1 (Mumbai)**, in USD, checked December 2026; Indian
accounts are billed **18% GST** on top. Re-check the AWS pricing pages before relying on a
number, and run `make cost-report` to see real spend.

## Medium usage: assumptions

| Assumption | Value |
|---|---|
| Users | 3–5 people, ~10 working hours a day |
| Content | 500 pages, ~5,000 chunks (~10 per page), ~1 GB of attachments |
| Edits | 300 page saves a month → 300 index jobs, ~10 chunks × 400 tokens re-embedded each |
| API traffic | 50,000 requests a month (UI + MCP), ~300 ms average at 1,024 MB |
| Search | 1,000 searches a month |
| Ask AI | 1,000 questions a month, ~6,500 input tokens (6,000 context cap + prompt), ~400 output tokens |
| Logs | ~0.2 GB ingested a month, kept 7 days |

## Line items (Nova Lite default)

| Service | What is billed | Unit price (ap-south-1) | Monthly |
|---|---|---|---|
| Bedrock, Nova Lite (`apac.` profile) | 6.5 M input + 0.4 M output tokens | $0.071 / M in, $0.284 / M out | $0.57 |
| Bedrock, Titan Text Embeddings V2 | ~1.2 M tokens (re-index) + queries | $0.024 / M tokens | $0.03 |
| Lambda (arm64) | ~17,000 GB-s, ~70,000 invocations | $0.0000133 / GB-s, $0.20 / M requests | $0.25 (usually $0: always-free tier) |
| API Gateway HTTP API | 50,000 requests | ~$1.00 / M | $0.05 |
| DynamoDB on-demand | ~250 k reads, ~20 k writes, 0.1 GB, PITR | per request + $0.20 / GB-month PITR | $0.10 |
| S3 (content, site, FTS file) | ~2 GB incl. 7 days of FTS versions, ~60 k GET, ~5 k PUT | ~$0.025 / GB, $0.0004 / 1k GET, $0.005 / 1k PUT | $0.10 |
| S3 Vectors | 5,000 vectors (~30 MB), 3,000 PUTs, 2,000 queries | storage, PUT data and per-query | $0.02 |
| CloudFront | well under 1 TB / 10 M requests | always-free tier | $0.00 |
| SQS | ~1,000 messages | first 1 M free | $0.00 |
| Cognito (Essentials) | < 10,000 monthly active users | free tier | $0.00 |
| CloudWatch | ~0.2 GB logs, 6 alarms, 1 custom metric | ~$0.67 / GB ingested; first 10 alarms and metrics free | $0.13 |
| SSM Parameter Store (standard), AWS Budgets (2 free) | | free | $0.00 |
| **Total** | | | **≈ $1.25** (≈ $1.48 with GST, about ₹125) |

`scripts/cost_report.py` compares your real spend with this total.

### With Claude

Same assumptions, Ask AI on Claude Haiku 4.5 (`in.` profile, $1.10 / M input, $5.50 / M
output): 6.5 M × $1.10 + 0.4 M × $5.50 = **$9.35** for Bedrock chat, so the total is about
**$10.0** a month ($11.9 with GST). Claude Haiku 5.5 (global profile) is billed at the
Bedrock price for that profile; check the Bedrock pricing page before switching. Ask AI is
almost the whole bill: halve `WIKI_MAX_CONTEXT_TOKENS` and the chat cost roughly halves.

## Switching models

- **Default for everyone**: `DefaultModel` in `infra/samconfig.toml` (`nova-lite`, `haiku`,
  `haiku-5.5`), then `make deploy-app ENV=dev`.
- **Allow Claude at all**: `EnableClaude=true` (adds the Claude profiles to `WIKI_MODELS` and
  to the Lambda IAM policy). Users then pick a model per question in the Ask panel; a space
  admin can set a space default.
- **Cap spend per person**: `WIKI_DAILY_QUESTION_QUOTA` (default 200 questions a day per
  principal), `WIKI_MAX_CONTEXT_TOKENS` (6,000) and `WIKI_MAX_OUTPUT_TOKENS` (800). On AWS add
  them to the function environment in `infra/app.yaml` (`Globals.Function.Environment`).

## Budget alarms

The app stack creates an AWS Budgets monthly cost budget (`MonthlyBudgetUsd`, default $6,
about ₹500) that emails `AlertEmail` when actual spend passes 80% and when forecast spend
passes 100%. The budget covers the whole account, not just the wiki. Budgets lag by up to a
day; for faster signals the stack also alarms on Lambda errors, DLQ depth and Bedrock
throttles (SNS email to the same address; confirm the subscription mail).

## What breaks the cost model

Adding any of these turns a ~$1 bill into tens of dollars a month even when idle. The
`/cost-check` skill and `make security` flag them in `infra/*.yaml`:

| Change | Typical idle cost |
|---|---|
| VPC with a NAT gateway (e.g. to put Lambdas in a VPC) | ~$35+/month per NAT gateway plus data |
| OpenSearch (managed or Serverless) instead of S3 Vectors + FTS5 | ~$25–$350+/month |
| RDS / Aurora instead of DynamoDB | ~$15+/month |
| Provisioned concurrency to hide cold starts | ~$10+/month per function at 1 GB |
| EC2, ECS/Fargate services, ElastiCache | always-on compute |
| WAF on CloudFront | $5/month + $1 per rule + requests |
| Removing the 7-day log retention | logs grow forever |
| Expiring old FTS versions later than 7 days | each index job writes a new copy of `index/fts.sqlite` |
| Heavy Ask AI use with Claude | linear in questions × context size |
