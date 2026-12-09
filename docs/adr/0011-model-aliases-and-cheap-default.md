# 0011. Model aliases with a cheap default

- **Status:** Accepted
- **Date:** 2026-12-09

## Context

Ask AI should be cheap by default (principle 7) but allow better models for a space or a single question, and model ids differ between providers and regions (Bedrock uses inference-profile ids such as `apac.`, `in.` and `global.` prefixes).

## Decision

Clients pick a model by **alias**. Settings map aliases to `"provider:model-id"` (`WIKI_MODELS`), with defaults per runtime in `app/config.py`:

- AWS: `nova-lite` (Amazon Nova Lite, the default), `haiku` (Claude Haiku 4.5, as the spec requires), `haiku-5.5` (Claude Haiku 5.5, newer than the spec).
- Local: `local` (Ollama `llama3.2`, the default), `extractive` (no LLM), `haiku`, `haiku-5.5` (Anthropic API).

A request's `model` wins; otherwise, when the question is limited to a single space with a `default_model`, that model is used; otherwise `WIKI_DEFAULT_MODEL`. Unknown aliases are rejected before the daily quota is charged.

## Consequences

- Switching the default or adding a model is configuration, not code.
- Inference-profile ids must be kept current with what Bedrock offers in ap-south-1; model access must be enabled per model.
- Claude models through the current API accept no sampling parameters, and Haiku 5.5 thinks by default, so the adapters send no temperature and disable thinking for it.
