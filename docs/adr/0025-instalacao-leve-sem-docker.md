# ADR 0025 — Instalação leve, sem Docker: PostgreSQL nativo, embeddings ONNX int8 e instalador único

- **Status:** aceito
- **Data:** 2026-12-19
- **Complementa:** ADR 0005 (embeddings), ADR 0009 (distribuição self-hosted)

## Contexto

Dois objetivos do projeto:

1. **Rodar leve em notebook fraco**, sem perder qualidade.
2. **Qualquer pessoa instalar do zero** na própria máquina e usar logo em seguida.

O que medimos na stack Docker (5 contêineres, notebook de 16 GB, corpus completo):

| parte | memória |
|---|---:|
| máquina virtual do Docker Desktop (WSL2), só por existir | ~1 a 2 GB |
| `api` (torch + BGE-M3 fp32 sempre carregado) | ~1,0 GB |
| `postgres` (padrão) | ~440 MB |
| `coletor` (outra cópia de Python + libs) | ~250 MB |
| `web`, `backup` | ~65 MB |

E a instalação do zero exigia Docker, `claude setup-token`, ~2,2 GB do modelo e **horas** gerando
~13 mil embeddings em CPU.

## Decisões

1. **Sem Docker no uso final.** Tudo roda como processos comuns do Windows, numa pasta do usuário
   (`%LOCALAPPDATA%\ChatRT`, sem administrador): Python gerenciado pelo `uv`, Node portátil (só para o
   site), PostgreSQL portátil e o modelo. O Docker continua válido para desenvolvimento, Linux e macOS.
2. **PostgreSQL portátil com pgvector.** Binários oficiais da EDB (zip, sem instalador) + pgvector
   compilado do código-fonte no CI (`.github/workflows/runtime-windows.yml`), com teste de fumaça das
   quatro extensões usadas (`vector`, `unaccent`, `btree_gist`, `pgcrypto`). Perfil de memória
   reduzido no `postgresql.conf` (`shared_buffers` 96 MB, 30 conexões, `jit` off, sem paralelismo
   agressivo). Escuta só em `127.0.0.1`, com senha aleatória no `.env`. Mantemos o PostgreSQL: busca
   híbrida, vigência (`daterange` + exclusão), FTS em português e HNSW dependem dele.
3. **Embeddings: BGE-M3 int8 via ONNX Runtime, sem torch** (`EMBEDDING_PROVIDER=bge_m3_onnx`, novo
   padrão). Mesmo modelo e mesmo espaço vetorial (CLS + L2), por isso o `identificador` é o mesmo do
   provedor torch e os vetores já gravados continuam valendo, sem reembutir. Carga preguiçosa e
   **descarga depois de 5 minutos sem uso** (`EMBEDDING_OCIOSO_S`): a API fica em ~150 MB parada e
   ~1 GB só enquanto alguém conversa. O torch virou extra opcional (`pip install ".[torch]"`), assim
   como a Voyage (`".[voyage]"`).
4. **Corpus pré-indexado.** O mantenedor publica um `pg_dump` do corpus com os embeddings prontos
   (~96 MB), e o instalador restaura em ~2 minutos (antes: horas). O dump **não leva dado pessoal**:
   `conversa`, `mensagem`, `citacao`, `recuperacao`, `analise_xml`, `coleta_pedido`, `ingestao_log` e o
   cache de embeddings ficam de fora. Depois de instalado, o coletor mantém tudo atualizado.
5. **Menos processos.** Sem contêiner `backup`: o backup é um `pg_dump` diário ao parar (7 dias de
   rotação). O coletor continua sendo um laço, mas leve, porque o modelo só carrega quando há texto
   novo para embutir.
6. **Instalador** (`instalador/instalar.ps1`, PowerShell 5.1, já presente no Windows): uma linha ou um
   `.bat`; idempotente e retomável; componentes de terceiros com versão fixa e SHA-256 conferido;
   `.env` com ACL só do usuário; portas livres escolhidas na hora (não briga com outro PostgreSQL ou
   com o Docker). Cria os atalhos **ChatRT** e **ChatRT - Parar**. O token da assinatura é gerado pelo
   próprio instalador, com o CLI do Claude que já vem dentro do `claude-agent-sdk`.
7. **Release** (`instalador/empacotar.ps1`): `chatrt-app.zip`, `chatrt-web.zip` (Next standalone já
   compilado), `chatrt-pgsql-win-x64.zip`, `chatrt-corpus.dump`, `SHA256SUMS.txt`, `instalar.ps1`.

## Qualidade: o que medimos

Eval de recuperação (`avaliar-busca`, 29 perguntas, mesmo banco, só o provedor muda):

| | torch fp32 | ONNX int8 |
|---|---:|---:|
| acerto@1 | 0,66 | 0,62 |
| acerto@3 | 0,79 | 0,76 |
| acerto@5 | 0,90 | 0,90 |
| acerto@10 | 0,93 | 0,97 |
| MRR | 0,74 | 0,73 |
| p50 da consulta | 2,7 s | 1,2 s |

A diferença é de uma pergunta em 29 e vai nos dois sentidos: dentro do ruído do conjunto. O
reranker e a geração (Claude) não mudam. Vale repetir o eval depois de cada troca de modelo.

Memória medida (processo Python da API, Windows): import do app 105 MB, modelo carregado ~990 MB,
modelo descarregado 154 MB, consulta 0,1 s com o modelo quente.

## Consequências e cuidados

- **Dependência de dois artefatos de terceiros:** o zip da EDB (baixado só pelo CI) e o modelo int8 no
  Hugging Face (`libryo-ai/BAAI-bge-m3-int8`, sobrescrevível por `EMBEDDING_ONNX_REPO`). Se o repositório
  sumir, gere o int8 a partir do `onnx/model.onnx` oficial do BAAI/bge-m3
  (`onnxruntime.quantization.quantize_dynamic`) e hospede na release.
- **Vetores novos (int8) convivem com vetores antigos (fp32)** na mesma coluna; a cosseno entre eles é
  alta, e o eval acima já mede essa mistura (consulta int8 contra documentos fp32).
- **Modo `agent_sdk` usa mais memória** que o modo `api`: a cada pergunta o SDK abre o CLI do Claude
  Code (~300 MB, transitório) e o pacote ocupa ~400 MB em disco. Para o menor consumo, `LLM_PROVIDER=api`.
- **Atualização:** `chatrt.ps1 atualizar` troca código e site e roda `alembic upgrade head`; o banco, as
  conversas e a credencial ficam.
- **Windows apenas** no instalador. Linux e macOS seguem com Docker ou instalação manual (README).
