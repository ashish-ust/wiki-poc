# Deploying to AWS (first time)

This guide takes you from an empty AWS account to a running wiki at a `https://…cloudfront.net`
address in the Mumbai region (`ap-south-1`). It is written for someone who has never deployed
to AWS before. Plan on about an hour, most of it waiting for CloudFront.

Every step has two paths, and they do exactly the same thing:

- **With Claude**: ask Claude Code. The `/deploy` skill runs the same `make` targets, shows you
  each change set and waits for your OK.
- **By hand**: run the `make` commands yourself.

The Makefile and the scripts only ever use the AWS profile **`wiki-personal`** and the
region **`ap-south-1`**. `scripts/deploy.py` refuses to run with any other profile, and with
`AWS_ACCESS_KEY_ID` set in your shell.

What you get (all pay-per-use, nothing runs when nobody uses the wiki):

| Stack | Template | Contents |
|---|---|---|
| `wiki-<env>-data` | [infra/data.yaml](../infra/data.yaml) | DynamoDB table `wiki-<env>`, content bucket, site bucket, S3 Vectors bucket and index `chunks`, SSM parameters under `/wiki/<env>/`. Retained when the stack is deleted. |
| `wiki-<env>-app` | [infra/app.yaml](../infra/app.yaml) | API, indexer and authorizer Lambdas (Python 3.12, arm64), HTTP API, SQS queue and DLQ, Cognito user pool with managed login, CloudFront, log groups (7 days), alarms, a monthly budget. |

Expected cost at medium usage: about $1.25 a month with Nova Lite, about $10 with Claude
Haiku 4.5, before 18% GST ([COSTS.md](COSTS.md)).

---

## 1. AWS account and the `wiki-personal` profile

1. Create a personal AWS account at <https://aws.amazon.com/> (a card is needed; the budget
   alarm in step 6 emails you long before anything gets expensive).
2. Sign in as the root user once, turn on MFA for root, and then stop using root.
3. Create a user for yourself. Either:
   - **IAM Identity Center (recommended)**: open *IAM Identity Center* → *Enable* → *Users* →
     *Add user*, then *AWS accounts* → your account → *Assign users* → permission set
     `AdministratorAccess`. Note the *AWS access portal URL*.
   - **IAM user**: *IAM* → *Users* → *Create user*, attach `AdministratorAccess`, then
     *Security credentials* → *Create access key* (CLI).
4. Configure the profile (install the AWS CLI first, step 2):

   ```bash
   # Identity Center
   aws configure sso --profile wiki-personal
   #   SSO start URL: your access portal URL; SSO region: the region you enabled it in
   #   CLI default region: ap-south-1; output: json
   aws sso login --profile wiki-personal

   # or IAM user access keys
   aws configure --profile wiki-personal
   #   region: ap-south-1; output: json
   ```

5. Check it (read-only):

   ```bash
   aws sts get-caller-identity --profile wiki-personal
   ```

| With Claude | By hand |
|---|---|
| "Help me set up the `wiki-personal` AWS profile" (Claude walks you through the console steps; it cannot create the account for you) | the commands above |

## 2. Install the tools

| Tool | Why | Install (Windows) | Check |
|---|---|---|---|
| AWS CLI v2 | profiles, Cognito, logs | <https://awscli.amazonaws.com/AWSCLIV2.msi> | `aws --version` |
| SAM CLI | deploys the templates | `uv tool install aws-sam-cli` (or the MSI from AWS) | `sam --version` |
| uv, make, Node 24 | build and run | see [LOCAL_DEVELOPMENT.md](LOCAL_DEVELOPMENT.md) | `uv --version`, `make --version`, `node --version` |

**Docker is not needed.** `make build-lambda` installs Linux arm64 wheels with
`uv pip install --python-platform aarch64-manylinux_2_34` (Amazon Linux 2023, the `python3.12`
Lambda runtime) and copies `app/` next to them in `.aws-sam/package/`.

Then, once: `make setup`.

## 3. Turn on Bedrock model access in ap-south-1

Open the Bedrock console in **Asia Pacific (Mumbai)** → *Model access* (or *Model catalog*;
AWS now enables most serverless models on first use, but Anthropic models still ask for a
one-time use-case form). Enable:

| Model | Used for | ID the wiki calls | Routing |
|---|---|---|---|
| Amazon Titan Text Embeddings V2 | embeddings (1024 dims) | `amazon.titan-embed-text-v2:0` | in-region |
| Amazon Nova Lite | Ask AI (default) | `apac.amazon.nova-lite-v1:0` | APAC cross-region inference profile |
| Claude Haiku 4.5 (optional) | Ask AI | `in.anthropic.claude-haiku-4-5-20251001-v1:0` | India profile (Mumbai, Hyderabad) |
| Claude Haiku 5.5 (optional) | Ask AI | `global.anthropic.claude-haiku-5-5` | global profile (any commercial region) |

**Cross-region inference profiles.** Nova Lite and the Claude models are called through
*inference profiles*: a request made in Mumbai may be served in another region of the
profile's geography (`apac.` = Asia Pacific, `in.` = India, `global.` = anywhere). Your data
at rest stays in ap-south-1; only the prompt and answer travel. If that matters to you, keep
`EnableClaude=false` (Nova `apac.`) or use only `haiku` (`in.` stays in India). The Lambda IAM
policy allows the profile ARNs and the underlying model in the destination regions only
when called through a profile.

Check what your account can see (read-only):

```bash
aws bedrock list-inference-profiles --profile wiki-personal --region ap-south-1 \
  --query "inferenceProfileSummaries[].inferenceProfileId"
```

| With Claude | By hand |
|---|---|
| "Which Bedrock models do I need for the wiki, and are they enabled?" | the console steps and the command above |

## 4. Edit `infra/samconfig.toml`

Open [infra/samconfig.toml](../infra/samconfig.toml) and, in the `dev-app` section (and
`prod-app` later):

- replace both `you@example.com` with your email: `AlertEmail` gets alarm and budget mail,
  `AdminEmails` (comma-separated) become wiki admins on first sign-in;
- optionally change `MonthlyBudgetUsd` (default 6, about ₹500), `DefaultModel`
  (`nova-lite`, `haiku`, `haiku-5.5`) and `EnableClaude` (`true` allows the Claude models).

The profile (`wiki-personal`) and region are already set. Nothing in this file is secret;
never put keys or passwords in it. `make preflight` refuses to deploy while the placeholder
email is still there.

Then run the preflight checks (all read-only: `sts get-caller-identity`, git status,
`cfn-lint`, `sam validate --lint`, Bedrock profile list):

| With Claude | By hand |
|---|---|
| `/deploy dev` (starts with preflight) | `make preflight ENV=dev` |

## 5. Deploy the data stack

| With Claude | By hand |
|---|---|
| `/deploy dev`: Claude shows the change set for `wiki-dev-data` and asks | `make deploy-data ENV=dev` |

`scripts/deploy.py` prints what it is about to do, asks you to type `dev`, then `sam deploy`
shows the CloudFormation change set and asks `Deploy this changeset? [y/N]`. Creates the
DynamoDB table (on-demand, PITR on), the content bucket (versioned, encrypted, private), the
site bucket, the S3 Vectors bucket and `chunks` index (1024 dims, cosine; `text`, `title`,
`path`, `anchor` non-filterable) and the `/wiki/dev/*` SSM parameters. Takes 1–2 minutes.

Check: `aws ssm get-parameters-by-path --path /wiki/dev/ --profile wiki-personal --region ap-south-1 --query "Parameters[].Name"`.

> If the deploy fails with an unsupported `AWS::S3Vectors::*` resource type, delete the two
> vector resources from `infra/data.yaml`, deploy again, then run
> `uv run python scripts/create_vector_index.py --env dev` (creates the bucket, the index and
> the three SSM parameters the app stack reads).

## 6. Deploy the app stack

| With Claude | By hand |
|---|---|
| `/deploy dev` continues with the app stack | `make build-lambda ENV=dev` then `make deploy-app ENV=dev` |

`make build-lambda` writes `.aws-sam/package/` (about 60 MB unzipped). `make deploy-app`
uploads it through the SAM-managed artifact bucket (SAM creates a small
`aws-sam-cli-managed-default` stack the first time) and creates the Lambdas, the HTTP API
(throttled to 10 requests/s, burst 20), the authorizer, SQS + DLQ, Cognito (managed login,
no self sign-up), CloudFront, alarms and the budget. CloudFront makes this take 5–10 minutes.

Afterwards:

- **confirm the SNS subscription** in the email AWS sends to `AlertEmail`, or you will get
  no alarms;
- note the outputs (`SiteUrl`, `UserPoolId`, …):

  ```bash
  aws cloudformation describe-stacks --stack-name wiki-dev-app --profile wiki-personal \
    --region ap-south-1 --query "Stacks[0].Outputs" --output table
  ```

## 7. Deploy the web app

| With Claude | By hand |
|---|---|
| `/deploy dev` continues with the web app | `make deploy-web ENV=dev` |

Builds `web/dist` if needed, writes `web/dist/config.json` from the stack outputs
(`auth: cognito`, `cognitoDomain`, `cognitoClientId`), uploads to the site bucket
(`index.html` and `config.json` with `no-cache`, everything else immutable) and invalidates
`/`, `/index.html` and `/config.json` in CloudFront. Prints the URL.

`make deploy ENV=dev` runs steps 4–7 and the smoke test in one go.

## 8. Create the first Cognito user

Self sign-up is off; an admin invites users. Take `UserPoolId` from the outputs (step 6):

```bash
aws cognito-idp admin-create-user \
  --user-pool-id ap-south-1_XXXXXXXXX \
  --username you@example.com \
  --user-attributes Name=email,Value=you@example.com Name=email_verified,Value=true "Name=name,Value=Your Name" \
  --desired-delivery-mediums EMAIL \
  --profile wiki-personal --region ap-south-1
```

Cognito emails a temporary password (valid 7 days). Invite teammates the same way. If the
email is in `AdminEmails`, that user becomes a wiki admin on first sign-in.

| With Claude | By hand |
|---|---|
| "Invite you@example.com to the dev wiki" (Claude shows the command and asks first) | the command above |

## 9. Sign in and create a space

Open `SiteUrl`, choose *Sign in*, enter the email and temporary password on the Cognito page,
set a new password (12+ characters, upper, lower and a digit) and optionally an authenticator
app. Back in the wiki: *New space* → key `ENG`, name `Engineering`.

## 10. Create a token and connect Claude Code

You must have signed in once (users are created on first sign-in).

| With Claude | By hand |
|---|---|
| "Create a read/write wiki token for Claude Code on dev" | `make token ENV=dev USER=you@example.com SCOPES=read,write NAME=claude-code` |

The `wiki_pat_…` secret is printed once; only its hash is stored. Add the MCP server to
Claude Code:

```bash
claude mcp add --transport http wiki https://dxxxxxxxxxxxx.cloudfront.net/mcp \
  --header "Authorization: Bearer wiki_pat_..."
```

or in `.mcp.json` (keep the token in an environment variable, not in the file):

```json
{
  "mcpServers": {
    "wiki": {
      "type": "http",
      "url": "https://dxxxxxxxxxxxx.cloudfront.net/mcp",
      "headers": { "Authorization": "Bearer ${WIKI_TOKEN}" }
    }
  }
}
```

More clients in [MCP.md](MCP.md).

## 11. Import existing docs

| With Claude | By hand |
|---|---|
| "Import my ~/notes folder into ENG on dev" (`/data-ops`) | `make import ENV=dev SPACE=ENG SRC=~/notes` |

A folder, a `.zip` or a single `.md` file. `A/B.md` becomes page *B* under page *A*. Pages are
indexed asynchronously by the indexer Lambda: search finds them within a minute.

## 12. Smoke test

| With Claude | By hand |
|---|---|
| `/deploy dev` ends with it | `WIKI_TOKEN=wiki_pat_... make smoke ENV=dev` |

Checks (read-only): `/api/v1/health`, the web app, `/config.json`, that `/api/v1/spaces`
requires auth and, with `WIKI_TOKEN` set, a search (proves FTS5 works in Lambda) and MCP
`tools/list`. On failure see [RUNBOOK.md](RUNBOOK.md).

## 13. Promote to prod

Prod is a second, independent pair of stacks (`wiki-prod-data`, `wiki-prod-app`).

1. Edit the `prod-app` section of `infra/samconfig.toml` (step 4).
2. Commit and tag the release (`/release`, or `git tag v0.1.0`). Prod deploys refuse a dirty
   working tree.
3. Repeat steps 5–12 with `ENV=prod`:

| With Claude | By hand |
|---|---|
| `/deploy prod` | `make deploy ENV=prod` (or the individual targets) |

For prod every step asks for confirmation, always: `--yes` is ignored. The user pool has
deletion protection and the table has deletion protection on.

## 14. Updating, rolling back and tearing down

**Update** (new code or template changes):

```bash
git pull
make deploy ENV=dev          # preflight → data (no-op if unchanged) → build → app → web → smoke
```

or `/deploy dev`. Only the changed stacks change; each shows its change set first.

**Roll back the code**: redeploy a previous tag.

```bash
git checkout v0.1.0
make build-lambda ENV=prod && make deploy-app ENV=prod && make deploy-web ENV=prod
git checkout main
```

**Restore a page**: open the page → *History* → pick a version → *Restore*. This creates a new
version with the old content; nothing is lost.

**Restore DynamoDB** (point-in-time recovery, last 35 days): restore into a new table, then
point the app at it.

```bash
aws dynamodb restore-table-to-point-in-time --source-table-name wiki-prod \
  --target-table-name wiki-prod-restored --restore-date-time 2026-12-01T10:00:00Z \
  --profile wiki-personal --region ap-south-1
aws ssm put-parameter --name /wiki/prod/table-name --value wiki-prod-restored --overwrite \
  --profile wiki-personal --region ap-south-1
make deploy-app ENV=prod     # the Lambdas read the table name from SSM at deploy time
```

(The restored table is not managed by the data stack; restore it back over the original
later, or adopt it with a CloudFormation import, when convenient. Re-create its PITR setting.)

**Restore a file in S3** (the content bucket is versioned): list versions and copy one back.

```bash
aws s3api list-object-versions --bucket wiki-prod-content-<account> --prefix content/<space>/<page>/page.md \
  --profile wiki-personal --region ap-south-1
aws s3api copy-object --bucket wiki-prod-content-<account> --key content/<space>/<page>/page.md \
  --copy-source "wiki-prod-content-<account>/content/<space>/<page>/page.md?versionId=<id>" \
  --profile wiki-personal --region ap-south-1
```

**Rebuild the search index** at any time (it is derived from Markdown):
`make reembed ENV=dev` (backs up first, asks before enqueuing).

**Tear down**: delete the app stack first, then the data stack.

```bash
sam delete --stack-name wiki-dev-app  --profile wiki-personal --region ap-south-1
sam delete --stack-name wiki-dev-data --profile wiki-personal --region ap-south-1
```

The data stack **retains** the table, both buckets, the vector bucket and index (so a
mistaken delete loses nothing). SSM parameters are deleted with their stacks. To delete the
retained data for good (irreversible; export first with `make export ENV=dev`):

```bash
P="--profile wiki-personal --region ap-south-1"
aws dynamodb delete-table --table-name wiki-dev $P
# versioned buckets: delete every version and delete marker, then the bucket
aws s3api delete-objects --bucket wiki-dev-content-<account> $P --delete "$(aws s3api list-object-versions \
  --bucket wiki-dev-content-<account> $P --output json \
  --query '{Objects: [Versions[].{Key:Key,VersionId:VersionId}, DeleteMarkers[].{Key:Key,VersionId:VersionId}][]}')"
aws s3 rb s3://wiki-dev-content-<account> $P
aws s3 rb s3://wiki-dev-site-<account> --force $P
aws s3vectors delete-index --vector-bucket-name wiki-dev-vectors-<account> --index-name chunks $P
aws s3vectors delete-vector-bucket --vector-bucket-name wiki-dev-vectors-<account> $P
```

(`delete-objects` takes at most 1,000 keys per call; repeat until the listing is empty, or
empty the bucket in the S3 console.) For prod, turn off the table's deletion protection and
the user pool's deletion protection first. Finally, if you deployed nothing else with SAM,
delete the `aws-sam-cli-managed-default` stack after emptying its bucket.

| With Claude | By hand |
|---|---|
| `/deploy` and `/data-ops` cover updates, rollbacks, exports and restores; Claude never deletes stacks or data without you asking in that message | the commands above |
