# 0010. Serverless only, no always-on resources

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

The target cost is about ₹200 a month at medium usage. Any always-on resource (NAT gateway, database instance, search cluster, container service, provisioned concurrency) costs more than the whole budget on its own.

## Decision

On AWS use only services that scale to zero or sit in the always-free allowances: Lambda (arm64), API Gateway HTTP API, DynamoDB on-demand, S3, S3 Vectors, SQS, Cognito, CloudFront, Bedrock on demand, CloudWatch with 7-day log retention, SSM standard parameters. No VPC, NAT gateway, RDS, OpenSearch, Kendra, WAF, EC2, ECS or provisioned concurrency. A monthly AWS Budget alerts on spend.

## Consequences

- Cold starts of a second or more are accepted.
- Protection that would normally come from WAF comes from HTTP API throttling, per-principal rate limits, Cognito and token scopes.
- The `cost-check` skill and reviews flag any template change that adds an always-on resource.
