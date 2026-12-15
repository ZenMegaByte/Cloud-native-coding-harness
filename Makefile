.DEFAULT_GOAL := help

.PHONY: help status branches check-env dev stop logs test lint

help:
	@echo "PRPRDK development commands"
	@echo ""
	@echo "make status     Show repository status"
	@echo "make branches   List Git branches"
	@echo "make check-env  Inspect development tools"
	@echo "make dev        Start configured Compose services"
	@echo "make stop       Stop configured Compose services"
	@echo "make logs       View Compose logs"
	@echo "make test       Run API unit tests"
	@echo "make lint       Check API lint and formatting"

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
	docker compose up -d

stop:
	@test -s compose.yaml || { echo "Compose is not configured yet."; exit 1; }
	docker compose stop

logs:
	@test -s compose.yaml || { echo "Compose is not configured yet."; exit 1; }
	docker compose logs --tail=100 -f

test:
	cd apps/api && uv run --locked pytest

lint:
	cd apps/api && uv run --locked ruff check .
	cd apps/api && uv run --locked ruff format --check .
