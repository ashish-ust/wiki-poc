---
name: test
description: Use when the user asks to run tests, /test, "run the tests for X", "why is this test failing" or "add tests for my change". Picks the right level (unit, integration, contract, e2e), explains failures, proposes fixes and adds missing tests for changed code.
---

# Test

## Pick the level

| Changed | Run |
|---|---|
| `app/core/**` | `make test-unit` (then `make coverage` to check the 80% gate on `app/core`) |
| `app/ports.py`, `app/adapters/**` | `make test-contract` |
| `app/api/**`, `app/mcp/**`, `app/wiring.py`, `app/main.py` | `make test-integration` |
| `app/adapters/aws/**`, Lambda handlers | `make test-contract` and `make test-integration` (moto) |
| `web/src/**` | `npm --prefix web run test` |
| UI flows, end to end | `make e2e` (Playwright against the local runtime) |
| `.claude/hooks/**` | `uv run pytest .claude/hooks -q` |
| Not sure / before a commit | `make test` |

A single test: `uv run pytest tests/unit/test_services.py -k conflict -q`.
"Run the tests for the indexer" means `uv run pytest tests/unit -k "index or chunk or drawio" -q` plus `make test-contract`.

## On failure

1. Read the failure output fully; rerun the single failing test with `-x -vv`.
2. Decide whether the code or the test is wrong. Say which and why. Do not weaken an assertion just to make it pass.
3. Propose (or, if asked, apply) the smallest fix, then rerun the same level and `make lint`.

## Adding missing tests

- Use the fixtures in `tests/conftest.py` (`runtime`, `services`, `alice`, `bob`, `admin`, `make_user`, `as_agent`, `FakeClock`).
- New port behaviour goes into the contract suites (`tests/contract/test_store_contract.py`, `tests/contract/test_blob_index_auth_contract.py`) so every adapter in `tests/contract/factories.py` runs it.
- Pure logic (markdown, chunker, ordering) gets Hypothesis property tests in `tests/unit/test_pure.py`.
- Delegate larger test-writing jobs to the `test-writer` agent.

## Report

Which commands ran, pass/fail counts, the cause of each failure and what was changed.
