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

> **Self-hosted.** Não há demo pública: cada pessoa roda localmente, com as próprias credenciais.
> Decisão em [docs/adr/0009](docs/adr/0009-distribuicao-self-hosted-e-llm-provider.md).

<!-- TODO(Fase 5): GIF/vídeo de demonstração e capturas de tela (chat com chips de citação, painel
lateral do dispositivo, seletor de data, diagnóstico de XML). Ver docs/backlog.md. -->

## Pré-requisitos

- **Docker** (com Docker Compose).
- **Uma das duas formas de acesso ao Claude:**
  - **Assinatura do Claude Code** (padrão, `LLM_PROVIDER=agent_sdk`): o Claude Code instalado no seu
    computador, para gerar o token (passo a passo abaixo).
  - **Chave da API da Anthropic** (`LLM_PROVIDER=api`), cobrada por uso.
- **Mais nada.** Os embeddings rodam localmente com o BGE-M3, sem chave. O modelo (~2,2 GB) é baixado
  no 1º uso. A Voyage AI é opcional (ver [Embeddings](#embeddings)).

### Gerar o token da assinatura (`claude setup-token`)

O container não enxerga o login do Claude Code feito no seu computador, por isso a autenticação vai
por um token no `.env`:

1. No seu computador (fora do Docker), com o Claude Code instalado e logado na sua assinatura, rode:
   ```bash
   claude setup-token
   ```
2. Siga o fluxo de autorização no navegador. No fim, o comando imprime um token.
3. Cole o token no `.env`:
   ```bash
   LLM_PROVIDER=agent_sdk
   CLAUDE_CODE_OAUTH_TOKEN=<o token impresso>
   ANTHROPIC_API_KEY=          # deixe vazia neste modo
   ```
4. Trate o token como uma senha: ele dá acesso à sua assinatura. Nunca o versione (o `.env` está no
   `.gitignore`) nem o compartilhe. Se vazar, revogue-o e gere outro.

> **Uso pessoal.** O modo assinatura serve para uso pessoal, com a sua própria conta, e está sujeito
> aos termos de uso da Anthropic. Não exponha a sua instância para outras pessoas usarem a sua
> assinatura. Para uso por terceiros, ou em serviço compartilhado, use `LLM_PROVIDER=api` com chave
> de API.

### Streaming da resposta: `agent_sdk` × `api`

| | `agent_sdk` (padrão) | `api` |
|---|---|---|
| Cobrança | pela sua assinatura do Claude Code | **por uso** (tokens), na conta da chave |
| Exige no `.env` | `CLAUDE_CODE_OAUTH_TOKEN` | `ANTHROPIC_API_KEY` |
| Texto da resposta | aparece **inteiro**, depois de ~15 a 20 s | aparece **aos poucos** (streaming real) |

No modo `agent_sdk`, o SDK do Claude Agent entrega de uma vez o texto que vem depois de uma consulta
à base, e toda resposta consulta a base antes de responder. Enquanto isso, a interface mostra o que
está sendo pesquisado e o indicador "Pesquisando e redigindo…". Para ver a resposta aos poucos, use
`LLM_PROVIDER=api` com uma `ANTHROPIC_API_KEY`, sabendo que esse modo é cobrado por uso. A limitação
está registrada no [ADR 0018](docs/adr/0018-interface-web.md) e será reavaliada a cada versão nova
do SDK.

## Subir tudo (Docker)

```bash
cp .env.example .env          # preencha CLAUDE_CODE_OAUTH_TOKEN (ou ANTHROPIC_API_KEY)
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
api/.venv/bin/python -m chatrt_ingest ingerir-nt          # todas as versões das NTs (Portal NF-e)
api/.venv/bin/python -m chatrt_ingest ingerir-atos        # Atos Conjuntos RFB/CGIBS 4 e 7/2026 + obrigatoriedade
api/.venv/bin/python -m chatrt_ingest ingerir-tabelas     # IT 2025.002: CST, cClassTrib, cCredPres (SVRS)
api/.venv/bin/python -m chatrt_ingest relatorio-nt        # diferenças por versão (docs/relatorios/)
api/.venv/bin/python -m chatrt_ingest relatorio-ibscbs --versao 1.53  # grupo IBSCBS: heurística × leiaute
api/.venv/bin/python -m chatrt_ingest precedencia-nt      # mesmo código de regra em mais de uma NT (ADR 0012)
api/.venv/bin/python -m chatrt_ingest cobertura           # cobertura dos parsers (docs/relatorios/)
api/.venv/bin/python -m chatrt_ingest conferir-eval       # fontes do eval x base, na data de referência
```

Datas de efeito por dispositivo: `ingest/chatrt_ingest/vigencia/dados/*.yaml` (revisar e marcar
`validado: true`). Decisões em [docs/adr/0008](docs/adr/0008-pipeline-de-ingestao-de-leis.md).

## Coletor e tela de ingestão

O contêiner `coletor` (sobe com `docker compose up -d`) consulta as fontes oficiais todo dia depois
das 04:00 (Brasília; `COLETOR_HORA`): leis, NTs, tabelas, avisos do Portal DF-e e embeddings. Cria
versão nova só quando o conteúdo muda. Em **Ingestão** (`/admin/ingestao`) você vê o log, a próxima
coleta, o que pede decisão (curadoria pendente) e pode pedir uma coleta com **Atualizar agora**.
Para exigir senha nesse botão, defina `ADMIN_TOKEN` no `.env`. Detalhes: [ADR
0023](docs/adr/0023-coletor-e-tela-admin.md).

## Embeddings

Padrão: **BGE-M3 local** (`EMBEDDING_PROVIDER=bge_m3`, 1024 dimensões), **sem chave** e sem enviar as
perguntas para fora da máquina. O modelo (~2,2 GB) é baixado do Hugging Face no 1º uso e fica em cache
(no Docker, o volume `hfcache`). Em CPU, embutir o corpus inteiro leva alguns minutos.

Opção: **Voyage AI via API** (`voyage-4`, também 1024 dimensões):

```bash
EMBEDDING_PROVIDER=voyage
VOYAGE_API_KEY=<sua chave>
```

Trocar de provedor exige reembutir a base inteira (`python -m chatrt_ingest embutir`): os vetores de um
modelo não servem ao outro. Cada vetor guarda o modelo que o gerou. A comparação de qualidade entre os
dois (eval) será publicada aqui. Detalhes em [docs/adr/0005](docs/adr/0005-provedor-de-embeddings.md).
