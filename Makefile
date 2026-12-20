.DEFAULT_GOAL := help

.PHONY: help status branches check-env dev stop logs api migrate test test-integration lint
.PHONY: test-orchestration test-sandbox lint-orchestration executor-bindings
.PHONY: test-agent lint-agent observability-up observability-down

API_RUN = cd apps/api && uv run --locked
API_ENV = $(if $(wildcard .env),--env-file ../../.env)
ORCHESTRATOR_RUN = uv run --project services/orchestrator --locked
AGENT_RUN = uv run --project packages/python/agent_runtime --locked
OBSERVABILITY_COMPOSE = docker compose -f observability/compose.yaml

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
	@echo "make test-sandbox        Run executor tests on a dedicated Docker engine"
	@echo "make lint-orchestration  Check orchestrator lint and formatting"
	@echo "make executor-bindings   Regenerate the executor's Python gRPC bindings"
	@echo "make k8s-build           Build local API, web and executor images"
	@echo "make k8s-check           Check chart, local scripts and Rust executor"
	@echo "make web-build           Install locked frontend dependencies and build"
	@echo "make web-test            Exercise a configured loopback control plane"
	@echo "make control-worker      Run one control task worker"
	@echo "make test-agent          Run the local agent evaluation tests"
	@echo "make lint-agent          Check agent and telemetry source"
	@echo "make observability-up   Start the local telemetry stack"
	@echo "make observability-down Stop the local telemetry stack"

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
	$(ORCHESTRATOR_RUN) pytest services/orchestrator/tests -m 'not sandbox'

test-sandbox:
	@test "$$PRPRDK_TEST_DOCKER" = 1 || { echo "Set PRPRDK_TEST_DOCKER=1 on a dedicated Docker engine."; exit 1; }
	cargo build --workspace --locked
	$(ORCHESTRATOR_RUN) pytest services/orchestrator/tests -m sandbox

lint-orchestration:
	$(ORCHESTRATOR_RUN) ruff check services/orchestrator
	$(ORCHESTRATOR_RUN) ruff format --check services/orchestrator

executor-bindings:
	$(ORCHESTRATOR_RUN) python -m grpc_tools.protoc -I contracts/protobuf \
		--python_out=services/orchestrator/src --grpc_python_out=services/orchestrator/src \
		contracts/protobuf/prprdk_executor/v1/executor.proto

test-agent:
	$(AGENT_RUN) pytest packages/python/agent_runtime/tests

lint-agent:
	$(AGENT_RUN) ruff check packages/python/agent_runtime packages/python/telemetry
	$(AGENT_RUN) ruff format --check packages/python/agent_runtime packages/python/telemetry

observability-up:
	$(OBSERVABILITY_COMPOSE) up -d

observability-down:
	$(OBSERVABILITY_COMPOSE) stop

.PHONY: web-build web-test control-worker
web-build:
	npm --prefix apps/frontend ci --ignore-scripts --no-audit
	npm --prefix apps/frontend run build

web-test:
	npm --prefix apps/frontend test

control-worker:
	$(API_RUN) $(API_ENV) python -m prprdk_api.control_worker

.PHONY: k8s-build k8s-check
K8S_DIR = infrastructure/kubernetes

k8s-build:
	docker build -t prprdk-control:m8 -f $(K8S_DIR)/Control.Dockerfile .
	docker build -t prprdk-executor:m8 -f $(K8S_DIR)/Executor.Dockerfile .

k8s-check:
	helm lint $(K8S_DIR)/helm/prprdk
	helm template prprdk $(K8S_DIR)/helm/prprdk -n prprdk >/dev/null
	for script in $(K8S_DIR)/overlays/local/*.sh $(K8S_DIR)/tests/*.sh; do bash -n "$$script" || exit 1; done
	cargo test --workspace --locked
