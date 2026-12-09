# 0003. One Lambda function for the REST API and MCP

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

The REST API and the MCP server share all services. Splitting them, or splitting routes into many functions, would multiply cold starts, IAM roles, log groups and deployment surface for a low-traffic personal wiki.

## Decision

Deploy one `ApiFunction` (Python 3.12, arm64, 1024 MB, 29 s timeout) that runs the FastAPI app through Mangum and serves both `/api/*` and `/mcp` (stateless Streamable HTTP with JSON responses). Separate functions exist only where the execution model differs: `IndexerFunction` (SQS consumer, reserved concurrency 1) and `AuthorizerFunction` (API Gateway Lambda authorizer).

## Consequences

- One warm container serves the UI and agents, so cold starts are shared.
- The same app factory (`app.main:create_app`) runs locally and on AWS.
- The package contains everything the API needs; it must stay small enough for acceptable cold starts (no heavy ML libraries in the AWS extra; embeddings come from Bedrock).
- Stateless MCP means no server-side sessions; every call carries its bearer token.
