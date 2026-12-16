.DEFAULT_GOAL := help

.PHONY: help status branches check-env dev stop logs api migrate test test-integration lint
.PHONY: test-orchestration lint-orchestration

API_RUN = cd apps/api && uv run --locked
API_ENV = $(if $(wildcard .env),--env-file ../../.env)
ORCHESTRATOR_RUN = uv run --project services/orchestrator --locked

help:
	@echo "PRPRDK development commands"
	@echo ""
	@echo "make status     Show repository status"
	@echo "make branches   List Git branches"
	@echo "make check-env  Inspect development tools"
	@echo "make dev        Start configured Compose services"
	@echo "make stop       Stop configured Compose services"
	@echo "make logs       View Compose logs"
	@echo "make api        Run the API on loopback"
	@echo "make migrate    Apply PostgreSQL migrations"
	@echo "make test       Run API unit tests"
	@echo "make test-integration  Run API tests against PostgreSQL"
	@echo "make lint       Check API lint and formatting"
	@echo "make test-orchestration  Run Temporal workflow tests"
	@echo "make lint-orchestration  Check orchestrator lint and formatting"

status:
	git status --short --branch

branches:
	git branch -a

check-env:
	@for cmd in git python uv rustc cargo node npm docker kubectl codex; do \
		printf "\n=== %s ===\n" "$$cmd"; \
		if command -v "$$cmd" >/dev/null 2>&1; then \
			"$$cmd" --version; \
		else \
			echo "NOT INSTALLED"; \
		fi; \
	done

dev:
	@test -s compose.yaml || { echo "Compose is not configured yet."; exit 1; }
	docker compose up -d --wait --wait-timeout 90

stop:
	@test -s compose.yaml || { echo "Compose is not configured yet."; exit 1; }
	docker compose stop

logs:
	@test -s compose.yaml || { echo "Compose is not configured yet."; exit 1; }
	docker compose logs --tail=100 -f

api:
	$(API_RUN) $(API_ENV) uvicorn prprdk_api.main:app --host 127.0.0.1

migrate:
	$(API_RUN) $(API_ENV) alembic -c ../../alembic.ini upgrade head

test:
	$(API_RUN) pytest -m 'not integration'

test-integration:
	@test -n "$$PRPRDK_TEST_DATABASE_URL" || { echo "Set PRPRDK_TEST_DATABASE_URL to a test database URL."; exit 1; }
	$(API_RUN) pytest -m integration

lint:
	$(API_RUN) ruff check . ../../database/migrations
	$(API_RUN) ruff format --check . ../../database/migrations

test-orchestration:
	$(ORCHESTRATOR_RUN) pytest services/orchestrator/tests

lint-orchestration:
	$(ORCHESTRATOR_RUN) ruff check services/orchestrator
	$(ORCHESTRATOR_RUN) ruff format --check services/orchestrator
