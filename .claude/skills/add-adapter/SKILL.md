---
name: add-adapter
description: Use when the user wants a new implementation of a port (a new store, blob store, index, embedder, LLM provider, queue or auth backend), /add-adapter <port> <name>. Scaffolds the adapter, wires it and registers it in the contract test suite.
---

# Add an adapter

## Steps

1. **Read the port** in `app/ports.py` (`Store`, `BlobStore`, `Index`, `Embedder`, `LLM`, `Queue`, `Auth`/`PasswordAuth`) and the existing adapters:
   - local: `app/adapters/local/` (`sqlite_store.py`, `fs_blobs.py`, `sqlite_index.py`, `fastembed_embedder.py`, `thread_queue.py`, `local_auth.py`)
   - aws: `app/adapters/aws/` (DynamoDB, S3, S3 Vectors + FTS-in-S3, Bedrock, SQS, Cognito)
   - shared: `app/adapters/common/` (`llm.py` provider router, `embedders.py`, `fts5.py`)
2. **Place it.** Runtime-specific code goes in `app/adapters/local/` or `app/adapters/aws/` (they must not import each other); code both runtimes use goes in `app/adapters/common/`. Never import an adapter from `app/core`.
3. **Implement** every method of the protocol with the same semantics (ordering, `None` vs exception, conflict errors). Store adapters must make `create_page` and `commit_version` atomic and honour `expected_version`.
4. **Register in the contract suite** in `tests/contract/factories.py`: add a context-manager factory to `STORES`, `BLOBS` or `INDEXES` under a new key. AWS adapters use moto (see `tests/contract/aws_factories.py`). Every test in `tests/contract/` then runs against it.
5. **Wire it** in `app/wiring.py` (`build_local`, `build_llm`) or `app/adapters/aws/factory.py`, selected by a setting in `app/config.py`. Document the new setting in `.env.example`.
   - A new LLM provider is a `ProviderLLM` in `app/adapters/common/llm.py` plus a `"provider:model"` prefix in the alias map.
6. Run `make test-contract`, then `make lint` (import-linter checks the boundaries).
7. **Docs:** the ports table in docs/ARCHITECTURE.md; an ADR in `docs/adr/` if it is an architectural choice (for example a new storage backend).

## Report

The adapter file, where it is wired, the setting that selects it, and the contract test results per adapter.
