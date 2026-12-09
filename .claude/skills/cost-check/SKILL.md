---
name: cost-check
description: Use when the user asks about AWS cost, "am I on budget", /cost-check, or before merging infra changes. Compares docs/COSTS.md assumptions with actual spend and flags anything in the templates that breaks the "no always-on resources" rule.
---

# Cost check

## Steps

1. **Static check (free, always do this first)** on `infra/data.yaml` and `infra/app.yaml`:
   - Forbidden: `AWS::EC2::*` (VPC, NAT, instances), `AWS::RDS::*`, `AWS::OpenSearchService::*`, `AWS::Elasticsearch::*`, `AWS::ECS::*`, `AWS::Kendra::*`, `AWS::WAFv2::*`, `ProvisionedConcurrencyConfig`, Lambda `VpcConfig`, DynamoDB `ProvisionedThroughput` (must be `PAY_PER_REQUEST`).
   - Expected: log groups with `RetentionInDays: 7`, an `AWS::Budgets::Budget`, HTTP API throttling, `ReservedConcurrentExecutions: 1` on the indexer.
   Report every violation with `path:line`.
2. **Model cost:** the default model alias in `app/config.py` (`nova-lite` on AWS) and any space `default_model` overrides. Haiku costs about 5× more per question (docs/COSTS.md).
3. **Actual spend:** warn the user that each Cost Explorer API call costs $0.01 and ask before running `make cost-report ENV=<env>`.
4. **Compare** the report's line items with the table in docs/COSTS.md. Flag any service more than 50% over its estimate, and anything not in the table.

## Report

Template violations (or "none"), current month spend vs. the ₹ budget, the top three services, and recommendations (for example: switch a space back to `nova-lite`, lower `WIKI_DAILY_QUESTION_QUOTA`).
