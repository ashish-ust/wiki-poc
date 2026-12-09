# Contributing

Thanks for helping. This file covers branches, commits, reviews and tests. The design lives in [docs/PROJECT_CONTEXT.md](docs/PROJECT_CONTEXT.md) and the rules in [docs/CODING_STANDARDS.md](docs/CODING_STANDARDS.md).

## Set up

```bash
make setup      # uv sync, npm ci, pre-commit install, draw.io fetch
make local      # API on :8000, web on :5173
```

See [docs/LOCAL_DEVELOPMENT.md](docs/LOCAL_DEVELOPMENT.md) for prerequisites, including Windows notes.

## Branches

Branch from `main` and name the branch for its purpose:

- `feat/<short-name>`: a new feature
- `fix/<short-name>`: a bug fix
- `chore/<short-name>`: tooling, dependencies, docs or refactors

## Commits

Use [Conventional Commits](https://www.conventionalcommits.org/): `type(scope): summary`.

- Types: `feat`, `fix`, `refactor`, `perf`, `test`, `docs`, `build`, `ci`, `chore`.
- Scopes: `core`, `api`, `mcp`, `local`, `aws`, `indexer`, `web`, `editor`, `infra`, `scripts`, `docs`, `claude`, `ci`, `deps`.
- Keep each commit small and focused. Explain *why* in the body when it is not obvious.
- Breaking API or MCP changes: `feat(api)!: ...` plus a `BREAKING CHANGE:` footer.
- Never commit `.env`, credentials, `data/` or exports. pre-commit runs gitleaks.

With Claude Code or GitHub Copilot Chat, `/commit` does all of this for you.

## Before you open a pull request

```bash
make format
make lint       # ruff, mypy, import boundaries, eslint, prettier, tsc, cfn-lint
make test       # unit + integration + contract (Python) and Vitest
make e2e        # when you changed UI flows
```

CI runs the same checks plus the `app/core` coverage gate (`make coverage`, at least 80%) and `sam validate --lint`.

## Tests are part of the change

- New or changed behaviour in `app/core` needs a unit test.
- A change to a port or adapter needs a contract test in `tests/contract/` so every adapter is held to it.
- New routes and MCP tools need integration tests in `tests/integration/`.
- Editor/Markdown changes need round-trip property tests.

Details: [docs/TESTING.md](docs/TESTING.md).

## Review

- Ask Claude Code or Copilot for `/review` before requesting a human review; fix blockers and majors.
- Reviewers check architecture boundaries (core never imports adapters), authorization in services, tests, security and docs.
- Update the docs your change affects (`/docs-update` helps) and add an ADR in `docs/adr/` for architectural decisions.

## Deploys

Deploys are manual and only to the personal AWS account (`wiki-personal` profile, `ap-south-1`). Follow [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) or use `/deploy dev`. Production deploys always need explicit confirmation.

## Releases

`/release` bumps the version, updates [CHANGELOG.md](CHANGELOG.md) and creates a local tag.
