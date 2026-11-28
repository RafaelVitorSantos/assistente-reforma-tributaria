# ChatRT — Assistente Fiscal & Reforma Tributária

Chat com respostas fundamentadas (fonte + vigência) sobre a Reforma Tributária do Consumo e documentos
fiscais eletrônicos. Especificação completa: [PROMPT.md](PROMPT.md). Decisões: [docs/adr/](docs/adr/).

| pasta      | conteúdo                                                        |
|------------|-----------------------------------------------------------------|
| `api/`     | FastAPI (Python 3.12), migrations Alembic, testes pytest        |
| `web/`     | Next.js 16 + Tailwind + shadcn/ui, testes vitest                |
| `ingest/`  | coleta e ingestão do corpus (Fase 1)                            |
| `prompts/` | prompts do LLM, carregados de arquivo                           |
| `eval/`    | conjunto-ouro e avaliação (`make eval`, Fase 4)                 |

## Subir tudo (Docker)

```bash
cp .env.example .env          # ajuste se precisar
docker compose up -d --build  # postgres → migrate → api → web
```

- Web: <http://localhost:3001>
- API: <http://localhost:8000/health/ready> · docs: <http://localhost:8000/docs>
- Postgres: `localhost:5433` (usuário/senha `chatrt`)

## Desenvolvimento local

```bash
# API (Python 3.12+), com o postgres do compose de pé
cd api
python -m venv .venv && .venv/bin/pip install -e ".[dev]"   # Windows: .venv\Scripts\pip
REQUIRE_DB=1 .venv/bin/pytest -q
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy
.venv/bin/uvicorn app.main:app --reload

# Web
cd web && npm install && npm run dev   # usa API_URL=http://localhost:8000
npm test && npm run lint && npm run typecheck
```

Com GNU make: `make up`, `make test`, `make lint` (veja `make help`).
