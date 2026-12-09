# The single entry point for every task. Humans and Claude skills both use these targets.
# Run `make help` for the list. Works on Linux, macOS and Windows (Git Bash is used as the shell).

ifeq ($(OS),Windows_NT)
SHELL := $(or $(GIT_BASH),$(wildcard C:/PROGRA~1/Git/bin/bash.exe),bash.exe)
export UV_SYSTEM_CERTS ?= 1
endif
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help
.ONESHELL:

ENV ?= dev
FN ?= api
AWS_PROFILE ?= wiki-personal
AWS_REGION ?= ap-south-1
export AWS_PROFILE AWS_REGION

UV ?= uv
PY := $(UV) run
NPM := npm --prefix web
API_PORT ?= 8000
WEB_PORT ?= 5173

.PHONY: help setup local api web lint format typecheck test test-unit test-integration test-contract \
        coverage e2e build build-web build-lambda gen-api fetch-drawio user token seed \
        deploy-data deploy-app deploy-web deploy smoke logs preflight export import reembed \
        cost-report security clean ai-sync ai-check

help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

# ------------------------------------------------------------------------------------- setup
setup: ## Install everything: Python deps, web deps, git hooks, draw.io
	$(UV) sync --extra local --extra aws
	$(NPM) ci
	$(PY) pre-commit install || echo "pre-commit hooks not installed (not a git repo?)"
	$(MAKE) fetch-drawio

fetch-drawio: ## Download the pinned self-hosted draw.io into web/public/drawio (gitignored)
	bash scripts/fetch_drawio.sh

# ------------------------------------------------------------------------------------- run locally
local: ## Run the API (:8000) and the web dev server (:5173) with WIKI_RUNTIME=local
	trap 'kill 0' EXIT
	WIKI_RUNTIME=local $(PY) uvicorn app.main:create_app --factory --port $(API_PORT) --reload --reload-dir app &
	$(NPM) run dev -- --port $(WEB_PORT) &
	wait

api: ## Run only the API
	WIKI_RUNTIME=local $(PY) uvicorn app.main:create_app --factory --port $(API_PORT) --reload --reload-dir app

web: ## Run only the web dev server
	$(NPM) run dev -- --port $(WEB_PORT)

user: ## Create a local user: make user EMAIL=you@example.com NAME="You" [ADMIN=1]
	$(PY) wiki-admin create-user --email "$(EMAIL)" --name "$(or $(NAME),$(EMAIL))" $(if $(ADMIN),--admin,)

seed: ## Load sample spaces and pages into the local runtime
	$(PY) python scripts/seed.py

# ------------------------------------------------------------------------------------- quality
lint: ## ruff, mypy, import boundaries, eslint, prettier --check, cfn-lint, AI config sync
	$(PY) python scripts/sync_ai_config.py --check
	$(PY) ruff check app tests scripts
	$(PY) ruff format --check app tests scripts
	$(PY) mypy
	$(PY) lint-imports
	$(NPM) run lint
	$(NPM) run format:check
	$(NPM) run typecheck
	$(PY) cfn-lint infra/*.yaml

format: ## Auto-format Python and web code
	$(PY) ruff check --fix app tests scripts
	$(PY) ruff format app tests scripts
	$(NPM) run format

typecheck: ## mypy (strict on app/core) and tsc
	$(PY) mypy
	$(NPM) run typecheck

test: test-unit test-integration test-contract ## Unit + integration + contract tests (Python and web)
	$(NPM) run test

test-unit: ## Python unit tests
	$(PY) pytest tests/unit

test-integration: ## Python integration tests (API, MCP, moto)
	$(PY) pytest tests/integration

test-contract: ## Port contract suites against every adapter
	$(PY) pytest tests/contract

coverage: ## Unit + contract tests with coverage (app/core must stay >= 80%)
	$(PY) pytest tests/unit tests/contract tests/integration --cov=app --cov-report=term
	$(PY) coverage report --include='app/core/*' --fail-under=80

e2e: ## Playwright end-to-end tests against the local runtime
	$(NPM) run e2e

security: ## gitleaks, dependency audits, template checks
	$(PY) python scripts/security_check.py

# ------------------------------------------------------------------------------------- AI assistants
ai-sync: ## Regenerate the GitHub Copilot config from CLAUDE.md and .claude/ (run after editing them)
	$(PY) python scripts/sync_ai_config.py

ai-check: ## Fail if the Copilot config is out of sync with the Claude config
	$(PY) python scripts/sync_ai_config.py --check

# ------------------------------------------------------------------------------------- build
gen-api: ## Regenerate web/src/api/schema.d.ts from the FastAPI OpenAPI schema
	$(PY) wiki-admin export-openapi --out web/src/api/openapi.json
	$(NPM) run gen-api

build-web: ## Build the web app into web/dist
	$(NPM) run build

build-lambda: ## Build the arm64 Lambda package into .aws-sam/build (no Docker needed)
	$(PY) python scripts/deploy.py build --env $(ENV)

build: build-lambda build-web ## sam build + web build

# ------------------------------------------------------------------------------------- AWS (personal account only)
preflight: ## Check profile, account, region, git state and templates before a deploy
	$(PY) python scripts/deploy.py preflight --env $(ENV)

deploy-data: ## Deploy the data stack (DynamoDB, S3, S3 Vectors): make deploy-data ENV=dev
	$(PY) python scripts/deploy.py data --env $(ENV)

deploy-app: ## Deploy the app stack (Lambdas, API, Cognito, CloudFront): make deploy-app ENV=dev
	$(PY) python scripts/deploy.py app --env $(ENV)

deploy-web: ## Upload the web app, write config.json, invalidate CloudFront
	$(PY) python scripts/deploy.py web --env $(ENV)

deploy: ## data (if changed) -> app -> web -> smoke test
	$(PY) python scripts/deploy.py all --env $(ENV)

smoke: ## Health, login page, search, MCP tools/list against an environment
	$(PY) python scripts/deploy.py smoke --env $(ENV)

logs: ## Tail CloudWatch logs: make logs ENV=dev FN=api|indexer|authorizer
	$(PY) python scripts/deploy.py logs --env $(ENV) --fn $(FN)

# USER only counts when typed on the command line; the shell's own $$USER is ignored.
TOKEN_USER = $(or $(EMAIL),$(if $(filter command line,$(origin USER)),$(USER)))

token: ## Create a PAT: make token ENV=local|dev|prod USER=email SCOPES=read,write [NAME=..] [SPACES=KEY1,KEY2]
	$(if $(TOKEN_USER),,$(error make token needs USER=you@example.com))
	$(PY) python scripts/create_token.py --env $(ENV) --user "$(TOKEN_USER)" --scopes "$(or $(SCOPES),read)" \
		--name "$(or $(NAME),cli-$(shell date +%Y%m%d%H%M%S))" $(if $(SPACES),--spaces "$(SPACES)",)

export: ## Export every space as Markdown zips into ./exports: make export ENV=local
	$(PY) python scripts/export.py --env $(ENV) --out exports

import: ## Import a folder or zip of Markdown: make import ENV=local SPACE=KEY SRC=path
	$(PY) python scripts/import.py --env $(ENV) --space "$(SPACE)" --src "$(SRC)"

reembed: ## Re-embed every page (after changing embedder/dims): make reembed ENV=local
	$(PY) python scripts/reembed.py --env $(ENV)

cost-report: ## Current month's AWS spend vs docs/COSTS.md (Cost Explorer: $$0.01 per call)
	$(PY) python scripts/cost_report.py --env $(ENV)

clean: ## Remove build outputs (keeps data/)
	rm -rf .aws-sam build web/dist .pytest_cache .mypy_cache .ruff_cache htmlcov .coverage
