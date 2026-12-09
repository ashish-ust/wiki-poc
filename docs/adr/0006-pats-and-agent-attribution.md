# 0006. Personal access tokens, agent attribution and review mode

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

AI agents must be able to search, read and write, but with less power than their owner and with every change traceable and reversible (principle 6).

## Decision

- Agents authenticate with personal access tokens (`wiki_pat_...`) created by a user. Only the SHA-256 hash is stored; the secret is shown once. Tokens carry scopes (`read`, `write`; read-only by default), an optional space list and an expiry. Verification lives in core (`TokenService`), so both runtimes share it.
- A token principal's effective role in a space is the lower of the user's role and its scopes. Tokens cannot create spaces or tokens.
- Agent writes are versions authored by `agent:<token-name>`, so history shows who did what, and any version can be restored.
- Spaces can turn on `agent_edits_require_review`; agent writes then become drafts owned by `agent:<token-name>` that an editor publishes or discards.

## Consequences

- A leaked token is limited by its scope, spaces and expiry, and can be revoked.
- On AWS the authorizer caches results for 300 s, so revocation takes up to five minutes to apply.
- Review mode adds a manual step for agent content in sensitive spaces.
