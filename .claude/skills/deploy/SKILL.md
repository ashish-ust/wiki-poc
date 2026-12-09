---
name: deploy
description: Use when the user asks to deploy, /deploy dev, /deploy prod, "ship to AWS" or "first-time AWS setup". A guided deploy of the serverless stacks to the personal AWS account in ap-south-1 with preflight checks, change-set review, confirmation, data → app → web, smoke test and first-time bootstrap.
---

# Deploy

The argument is the environment: `dev` (default) or `prod`. Follow docs/DEPLOYMENT.md; this skill is its guided version.

## Hard rules

- Only the AWS profile `wiki-personal` (the PreToolUse hook blocks any other `--profile`). Never set `AWS_PROFILE` to anything else.
- Region `ap-south-1`.
- Ask before every deploy command. For `prod`, ask again after showing the change set and wait for an explicit "yes, deploy prod".
- Never run `sam delete`, `aws cloudformation delete-stack`, `aws s3 rb` or `aws s3 rm --recursive`.
- Never add always-on resources. If the change set contains VPC, NAT, RDS, OpenSearch, EC2, ECS or provisioned concurrency, stop.

## Steps

1. **Preflight:** `make preflight ENV=<env>`. It checks the profile, account and region, a clean git tree, `sam validate --lint` and the templates. Also run `make lint` and `make test` unless the user says they just ran them. Stop on any failure.
2. **Build:** `make build ENV=<env>` (arm64 Lambda package without Docker, plus `web/dist`).
3. **Data stack (only if `infra/data.yaml` changed or the stack does not exist yet):** `make deploy-data ENV=<env>`. Show the change set summary (resources added, modified, replaced). Any *Replacement* of the DynamoDB table or buckets is a blocker: stop and explain.
4. **App stack:** `make deploy-app ENV=<env>`. Show the change set and confirm.
5. **Web:** `make deploy-web ENV=<env>` (uploads `web/dist`, writes `config.json` from stack outputs, invalidates CloudFront).
6. **Smoke test:** `make smoke ENV=<env>` (health, login page, search, MCP `tools/list`).
7. Print the CloudFront URL and the MCP URL (`https://<domain>/mcp`).

`make deploy ENV=<env>` runs steps 3 to 6 in one go; prefer the separate steps so each change set is reviewed.

## First-time bootstrap (once per account or environment)

1. **AWS profile:** `aws configure sso --profile wiki-personal` or `aws configure --profile wiki-personal`. Verify with `aws sts get-caller-identity --profile wiki-personal`.
2. **Bedrock model access** in ap-south-1 (console → Bedrock → Model access): Titan Text Embeddings V2, Amazon Nova Lite, optionally Claude Haiku 4.5. The app uses cross-region inference profiles (`apac.`, `in.` and `global.` prefixes), so access must be granted for the source region and the profile's destination regions.
3. Edit `infra/samconfig.toml` (budget email, env parameters). Never put secrets there.
4. Deploy data → app → web as above.
5. **First Cognito user:** the user pool has self sign-up off. Use the admin invite command from docs/DEPLOYMENT.md (`aws cognito-idp admin-create-user ... --profile wiki-personal`). Ask before running it; it sends an email.
6. Make them admin: set `WIKI_ADMIN_EMAILS` through the stack parameter described in docs/DEPLOYMENT.md, then log in and create a space.
7. **First PAT:** `make token ENV=<env> USER=<email> SCOPES=read,write NAME=claude-code`, then show the `claude mcp add` command from docs/MCP.md. The token is printed once; tell the user to store it in a password manager.

## Report

Environment, account ID (last 4 digits only), stacks changed, URL, smoke-test result, and any manual step still pending.
