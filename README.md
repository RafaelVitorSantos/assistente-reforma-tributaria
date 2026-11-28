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
# API + ingest (Python 3.12+) no mesmo ambiente, com o postgres do compose de pé
cd api
python -m venv .venv && .venv/bin/pip install -e ".[dev]" -e "../ingest[dev]"   # Windows: .venv\Scripts\pip
REQUIRE_DB=1 .venv/bin/pytest -q
(cd ../ingest && ../api/.venv/bin/pytest -q)   # parsers (fixtures reais em ingest/tests/fixtures)
.venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy
.venv/bin/uvicorn app.main:app --reload

# Web
cd web && npm install && npm run dev   # usa API_URL=http://localhost:8000
npm test && npm run lint && npm run typecheck
```

Com GNU make: `make up`, `make test`, `make lint` (veja `make help`).

## Ingestão do corpus

```bash
# a partir da raiz, com o postgres do compose de pé e o .env preenchido
api/.venv/bin/python -m chatrt_ingest rascunho-vigencia   # (re)gera os YAMLs de vigência em rascunho
api/.venv/bin/python -m chatrt_ingest ingerir             # EC 132 -> LC 227 -> LC 214 (sem embeddings)
api/.venv/bin/python -m chatrt_ingest embutir             # embeddings pendentes (retomável)
api/.venv/bin/python -m chatrt_ingest corpus              # ingerir + embutir
```

Datas de efeito por dispositivo: `ingest/chatrt_ingest/vigencia/dados/*.yaml` (revisar e marcar
`validado: true`). Decisões em [docs/adr/0008](docs/adr/0008-pipeline-de-ingestao-de-leis.md).

## Embeddings

Padrão: **Voyage via API** (`voyage-4`, 1024 dimensões). Preencha `VOYAGE_API_KEY` no `.env`.

Alternativa local, sem API externa: **BGE-M3** (mesma dimensão, mas a imagem da API fica ~2 GB maior e,
sem GPU, a ingestão é mais lenta):

```bash
EMBEDDING_PROVIDER=local
EMBEDDING_MODEL=BAAI/bge-m3
```

Trocar de provedor exige reembutir a base inteira: os vetores de um modelo não servem ao outro.
Detalhes e trade-offs (inclusive o envio das perguntas à Voyage) em
[docs/adr/0005](docs/adr/0005-provedor-de-embeddings.md).
