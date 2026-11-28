# ADR 0001 — Stack e estrutura do monorepo

- **Status:** aceito
- **Data:** 2026-11-28

## Contexto

O PROMPT.md fixa a stack: Next.js + FastAPI (Python 3.12) + PostgreSQL 16/pgvector + Claude. Na Fase 0
algumas escolhas de detalhe precisaram ser feitas.

## Decisões

1. **Monorepo:** `api/` (FastAPI), `web/` (Next.js), `ingest/` (pipeline de ingestão, Fase 1), `prompts/`
   (prompts versionados, carregados de arquivo), `eval/` (conjunto-ouro + runner), `docs/adr/`.
2. **Migrations com Alembic em SQL puro** (`op.execute`), sem autogenerate do ORM. O schema usa recursos
   que o ORM modela mal (colunas geradas `tsvector`/`daterange`, `EXCLUDE USING gist`, configurações de
   text search, HNSW), e SQL é mais fácil de revisar para quem conhece Postgres.
3. **Dois drivers de Postgres:** `asyncpg` na API (async) e `psycopg 3` no Alembic e nos scripts (sync). O
   psycopg em modo async não roda no event loop padrão do Python no Windows (Proactor), e o
   desenvolvimento local é em Windows. A mesma `DATABASE_URL` serve aos dois, porque `app/db.py` troca o
   driver.
4. **Health em dois níveis:** `/health` (liveness, sem banco) e `/health/ready` (banco + pgvector + revisão
   do Alembic). O compose espera o `ready` antes de subir o web.
5. **`migrate` como serviço one-shot no compose**, separado da API: as migrations não rodam a cada réplica
   que sobe.
6. **Next.js 16 com Cache Components + Partial Prefetching** (padrão do `create-next-app`). Dados por
   requisição usam `await connection()` dentro de `<Suspense>`. `output: "standalone"` para a imagem
   Docker. `API_URL` é lida em runtime, não via `NEXT_PUBLIC_`.
7. **shadcn/ui no estilo `base-nova`** (Base UI em vez de Radix), que é o padrão atual do CLI.
8. **Vitest sem `@vitejs/plugin-react`:** a versão atual do plugin exige Babel 8, que conflita com o Babel 7
   usado pelo pacote `shadcn`. O transformador nativo do Vite já compila JSX/TSX. Isso pode ser revisto
   quando o conflito acabar.
9. **Portas no host:** Postgres 5433, API 8000 e web 3001 (há um Postgres local na 5432 e algo na 3000).
   Todas são configuráveis no `.env`.
10. **CI (GitHub Actions):** a API roda ruff, mypy strict e pytest contra um pgvector real, com
    `REQUIRE_DB=1`. Sem isso, os testes de integração seriam pulados em silêncio. O web roda lint,
    typecheck, vitest e build. Um job final faz o build das imagens do compose.

## Consequências

- Duas dependências de driver na API (custo baixo, ambas maduras).
- Ao trocar o modelo de embedding por outro com dimensão diferente, é preciso uma nova migration. Ver ADR 0003.
