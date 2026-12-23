# Requer GNU make (Linux/macOS/WSL/Git Bash com make). No Windows sem GNU make, use os
# comandos equivalentes listados no README.
.PHONY: help up down logs ps migrate test test-api test-web lint lint-api lint-web eval eval-modos aceite validar-ingestao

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

eval: ## conferência das fontes + eval de recuperação + eval do LLM (usa o LLM do .env; falha se houver citação alucinada)
	$(API_PY) -m chatrt_ingest conferir-eval
	$(API_PY) -m chatrt_ingest avaliar-busca
	$(API_PY) -m chatrt_ingest avaliar-chat

eval-modos: ## avaliação por modo (Suporte/Desenvolvimento): casos de ferramenta, sem LLM
	$(API_PY) -m chatrt_ingest avaliar-modos

validar-ingestao: ## confere ao vivo as fontes oficiais x o que está no banco (usa o contêiner coletor)
	docker compose exec coletor python -m chatrt_ingest validar-ingestao

aceite: ## teste de aceite do sistema no ar (precisa do compose de pé e do corpus)
	python scripts/aceite.py
