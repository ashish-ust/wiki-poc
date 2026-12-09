# Architecture decision records

Each record uses the same template: Status, Context, Decision, Consequences. Add a new one with the next number; mark replaced records `Superseded by NNNN` instead of deleting them.

| ADR | Decision |
|---|---|
| [0001](0001-markdown-source-of-truth.md) | Markdown is the source of truth for page content |
| [0002](0002-s3-vectors-plus-fts5.md) | S3 Vectors plus an FTS5 file in S3 for search on AWS |
| [0003](0003-single-lambda.md) | One Lambda function for the REST API and MCP |
| [0004](0004-ports-and-adapters-two-runtimes.md) | Ports and adapters with two runtimes |
| [0005](0005-async-single-writer-indexing.md) | Asynchronous indexing with a single writer |
| [0006](0006-pats-and-agent-attribution.md) | Personal access tokens, agent attribution and review mode |
| [0007](0007-llm-port-takes-prompts-from-core.md) | The LLM port is a plain completion; prompts live in core |
| [0008](0008-fractional-index-ordering.md) | Fractional index keys for page order |
| [0009](0009-atomic-version-commits.md) | Atomic version commits with optimistic locking |
| [0010](0010-serverless-only.md) | Serverless only, no always-on resources |
| [0011](0011-model-aliases-and-cheap-default.md) | Model aliases with a cheap default |
| [0012](0012-tiptap-single-renderer.md) | TipTap as the single Markdown renderer |
| [0013](0013-one-ai-config-for-claude-and-copilot.md) | One AI assistant config for Claude Code and GitHub Copilot |
