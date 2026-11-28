# Requer GNU make (Linux/macOS/WSL/Git Bash com make). No Windows sem GNU make, use os
# comandos equivalentes listados no README.
.PHONY: help up down logs ps migrate test test-api test-web lint lint-api lint-web eval

API_PY ?= api/.venv/bin/python

help:
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk -F':.*?## ' '{printf "  %-10s %s\n", $$1, $$2}'

up: ## sobe postgres + migrate + api + web
	docker compose up -d --build

down: ## derruba a stack (mantém o volume do banco)
	docker compose down

logs: ## segue os logs
	docker compose logs -f api web

ps:
	docker compose ps

migrate: ## aplica migrations no banco do compose
	docker compose run --rm migrate

test: test-api test-web ## todos os testes

test-api: ## pytest (integração exige o postgres do compose de pé)
	cd api && REQUIRE_DB=1 $(abspath $(API_PY)) -m pytest -q

test-web: ## vitest
	cd web && npm test

lint: lint-api lint-web

lint-api:
	cd api && $(abspath $(API_PY)) -m ruff check . && $(abspath $(API_PY)) -m ruff format --check . && $(abspath $(API_PY)) -m mypy

lint-web:
	cd web && npm run lint && npm run typecheck

eval: ## avaliação RAG (Fase 4)
	@echo "make eval: implementado na Fase 4 (ver eval/README.md)" && exit 1
