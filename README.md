# ChatRT — Assistente Fiscal & Reforma Tributária

Chat com respostas fundamentadas (fonte + vigência) sobre a Reforma Tributária do Consumo e documentos
fiscais eletrônicos. Especificação completa: [PROMPT.md](PROMPT.md). Decisões: [docs/adr/](docs/adr/).

| pasta      | conteúdo                                                        |
|------------|-----------------------------------------------------------------|
| `api/`     | FastAPI (Python 3.12), migrations Alembic, testes pytest        |
| `web/`     | Next.js 16 + Tailwind + shadcn/ui, testes vitest                |
| `ingest/`  | coleta, ingestão do corpus e coletor agendado (Fases 1 e 4)     |
| `prompts/` | prompts do LLM, carregados de arquivo                           |
| `eval/`    | conjunto-ouro e avaliação (`make eval`)                         |

> **Self-hosted.** Não há demo pública: cada pessoa roda localmente, com as próprias credenciais.
> Decisão em [docs/adr/0009](docs/adr/0009-distribuicao-self-hosted-e-llm-provider.md).

![Demonstração: pergunta com chips de citação, painel da fonte, explorador, análise de XML e ingestão](docs/img/demo.gif)

| | |
|---|---|
| ![Chat com chips de citação](docs/img/chat.png) **Chat:** cada afirmação cita a fonte; os chips abrem o trecho. | ![Painel da fonte](docs/img/painel-fonte.png) **Painel da fonte:** texto, norma, vigência na data escolhida, link oficial e histórico de versões. |
| ![Explorador de fontes](docs/img/fontes.png) **Fontes:** versões e situação de cada norma e NT na data. | ![Diff entre versões de NT](docs/img/diff-nt.png) **Diff** entre duas versões de uma NT, por regra e por palavra. |
| ![Análise de XML](docs/img/analise-xml.png) **Análise de XML:** achados com a regra da NT, valor encontrado e esperado. | ![Ingestão](docs/img/ingestao.png) **Ingestão:** log do coletor, agenda e curadoria pendente. |

## Instalar no Windows (sem Docker, leve)

Pensado para notebook comum: **sem Docker**, sem administrador, e o conjunto todo fica em ~350 MB de
RAM com o chat parado (o modelo de busca, ~1 GB, só ocupa memória enquanto alguém conversa e sai
sozinho depois de 5 minutos). A instalação leva uns 10 minutos (medido: 626 s numa conexão comum), porque
o corpus já vem indexado; a primeira pergunta após ligar demora mais (carrega o modelo), as seguintes
respondem em poucos segundos.

No PowerShell:

```powershell
irm https://github.com/RafaelVitorSantos/assistente-reforma-tributaria/releases/latest/download/instalar.ps1 | iex
```

Ou baixe e dê dois cliques em `Instalar-ChatRT.exe` (ou `Instalar-ChatRT.bat`), da mesma página de [releases](https://github.com/RafaelVitorSantos/assistente-reforma-tributaria/releases/latest).

**Atualizar** para uma versão nova: botão **Atualizar ChatRT** na tela **Configurações**, atalho **ChatRT - Atualizar**
no menu Iniciar, ou `Atualizar-ChatRT.exe` da página de releases. Baixa só o código e o site (~10 MB, um ou dois minutos); banco, modelo de busca, conversas e
credencial continuam como estão.

O instalador baixa (~1 GB, com conferência de SHA-256) e configura Python, Node, PostgreSQL com
pgvector, o modelo de busca e o corpus, e cria os atalhos **ChatRT**, **ChatRT - Parar** e **ChatRT - Atualizar**. Depois é só abrir o atalho. Requisitos: Windows 10 ou
11 de 64 bits, 6 GB livres em disco, 4 GB de RAM (8 GB recomendado).

**Configurações** (menu lateral do ChatRT): na primeira vez, o ChatRT abre direto nela. Ali você conecta o
Claude, pela assinatura Pro/Max (o botão abre o login e mostra o token para colar) ou por uma chave de API. A
credencial é testada antes de ser salva e vale na hora, sem reiniciar. A tela também define o horário da
coleta diária, mostra a versão e atualiza o ChatRT.

Se 8000, 3001 ou 54333 já estiverem em uso (por exemplo, pelo Docker), o instalador escolhe portas
livres sozinho. Para instalar sem perguntas (credencial já em mãos), baixe o `instalar.ps1` da
release e rode com `-Credencial assinatura|api|depois -Segredo <token ou chave>`; `-Raiz <pasta>`
muda o local e `-SemAtalhos` não cria atalhos. Reexecutar o instalador é seguro: ele retoma de onde parou.

**Qualidade da busca.** O instalador usa o BGE-M3 quantizado (int8, via ONNX Runtime, sem PyTorch), que
gera os mesmos vetores já gravados no corpus. Na avaliação de recuperação com 29 perguntas, ficou
equivalente ao modelo completo (MRR 0,73 contra 0,74; acerto@5 0,90 nos dois; a diferença é de uma
pergunta). O modelo quantizado vem do repositório de terceiros `libryo-ai/BAAI-bge-m3-int8` no Hugging
Face; para usar outro, defina `EMBEDDING_ONNX_REPO`. Quem prefere o modelo completo instala o extra
`torch` (`pip install -e "api[torch]"`) e define `EMBEDDING_PROVIDER=bge_m3`.

| comando (`%LOCALAPPDATA%\ChatRT\app\instalador\chatrt.ps1 <comando>`) | faz |
|---|---|
| `abrir` | liga tudo e abre o navegador (é o atalho "ChatRT") |
| `parar` | desliga tudo, faz backup diário e libera a memória |
| `status` | o que está no ar e quanta memória usa |
| `configurar` | troca a credencial do Claude pelo terminal (o mesmo da tela Configurações) |
| `atualizar` | baixa a versão mais nova (~10 MB) e troca código e site; banco, modelo, conversas e credencial ficam (é o atalho "ChatRT - Atualizar") |
| `coletar` | roda a coleta das fontes oficiais agora |
| `backup` · `desinstalar` | cópia do banco · remove tudo |

Para o **menor consumo**, use `LLM_PROVIDER=api` (chave da Anthropic): o modo assinatura abre o CLI do
Claude Code a cada pergunta (~300 MB, passageiro). Decisões e medições: [ADR 0025](docs/adr/0025-instalacao-leve-sem-docker.md).
Quem mantém o projeto gera os arquivos da release com `instalador/empacotar.ps1`.
O `.exe` é só um lançador pequeno (código em `instalador/exe/`) que baixa e roda o `instalar.ps1`; ele não
vem assinado digitalmente, então o Windows pode mostrar o aviso do SmartScreen: "Mais informações" › "Executar assim mesmo".

## Primeira execução com Docker (desenvolvimento, Linux e macOS)

Do zero até a primeira resposta, **construindo o corpus você mesmo**. Leva **de uma a várias horas**,
quase todas na geração dos embeddings em CPU. (No instalador do Windows o corpus já vem indexado.)

1. **Credencial do Claude** (uma das duas, ver [Pré-requisitos](#pré-requisitos)):
   `claude setup-token` e `CLAUDE_CODE_OAUTH_TOKEN` no `.env`, ou `LLM_PROVIDER=api` com
   `ANTHROPIC_API_KEY`. Confira sem exibir o valor: `grep -c "^CLAUDE_CODE_OAUTH_TOKEN=." .env`.
2. **Subir a stack:**
   ```bash
   cp .env.example .env
   docker compose up -d --build        # 2 a 4 min no primeiro build
   docker compose ps                   # postgres, api, web e coletor "running"
   ```
   Na primeira subida, a API baixa o modelo de embeddings BGE-M3 int8 (~560 MB) para o volume
   `hfcache`; acompanhe com `docker compose logs -f api` até `modelo de embeddings carregado`.
3. **Carregar o corpus** (a base começa vazia):
   ```bash
   docker compose run --rm coletor python -m chatrt_ingest corpus --sem-embeddings   # ~15 min
   docker compose run --rm coletor python -m chatrt_ingest embutir                   # horas, retomável
   ```
   O primeiro comando baixa e lê as leis, os atos, as tabelas, as NTs e os avisos, nessa ordem. O
   segundo gera os vetores: medimos cerca de 36 textos por minuto com 6 threads, e o corpus tem
   ~13 mil textos, então conte com horas. Dá para **usar o chat enquanto isso**: a busca por texto e
   por dispositivo já funciona, e a busca por significado melhora conforme os vetores saem. Se
   interromper, rode de novo: continua de onde parou. Depois, o `coletor` mantém tudo atualizado
   sozinho (todo dia depois das 04:00) e não recalcula vetor de texto idêntico.
4. **Usar:** <http://localhost:3001>. Perguntas para começar estão na tela inicial; **Análise de XML**
   recebe NF-e e NFC-e; **Ingestão** mostra o que o coletor fez.
5. **Conferir a qualidade (opcional):** `python -m chatrt_ingest conferir-eval` e
   `avaliar-busca` (sem custo) e `avaliar-chat` (uma chamada ao Claude por pergunta).

**Se algo não funciona**

| sintoma | causa provável |
|---|---|
| "O limite de uso do Claude desta instalação foi atingido" | limite da assinatura (ou da chave); renova no horário mostrado na mensagem |
| `/chat` responde 503 | credencial do Claude ausente no `.env` (a mensagem diz qual) |
| resposta sem citação do trecho esperado logo depois da instalação | os embeddings ainda não terminaram (passo 3) |
| coleta falha com erro de certificado | veja o [ADR 0023](docs/adr/0023-coletor-e-tela-admin.md), item 6 |

## Pré-requisitos

- **Docker** (com Docker Compose).
- **Uma das duas formas de acesso ao Claude:**
  - **Assinatura do Claude Code** (padrão, `LLM_PROVIDER=agent_sdk`): o Claude Code instalado no seu
    computador, para gerar o token (passo a passo abaixo).
  - **Chave da API da Anthropic** (`LLM_PROVIDER=api`), cobrada por uso.
- **Mais nada.** Os embeddings rodam localmente com o BGE-M3 int8 (ONNX, sem torch), sem chave. O modelo
  (~560 MB) é baixado no 1º uso. A Voyage AI é opcional (ver [Embeddings](#embeddings)).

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

Padrão: **BGE-M3 int8 local** (`EMBEDDING_PROVIDER=bge_m3_onnx`, 1024 dimensões, ONNX Runtime, sem torch),
**sem chave** e sem enviar as perguntas para fora da máquina. O modelo (~560 MB) é baixado do Hugging
Face no 1º uso e descarregado da memória depois de 5 minutos sem uso (`EMBEDDING_OCIOSO_S`). Mesmo
espaço vetorial do BGE-M3 original (`EMBEDDING_PROVIDER=bge_m3`, exige `pip install ".[torch]"`), e o
eval de recuperação ficou equivalente: [ADR 0025](docs/adr/0025-instalacao-leve-sem-docker.md).

Opção: **Voyage AI via API** (`voyage-4`, também 1024 dimensões; exige `pip install ".[voyage]"`):

```bash
EMBEDDING_PROVIDER=voyage
VOYAGE_API_KEY=<sua chave>
```

Trocar de provedor exige reembutir a base inteira (`python -m chatrt_ingest embutir`): os vetores de um
modelo não servem ao outro. Cada vetor guarda o modelo que o gerou. A comparação de qualidade entre os
dois (eval) será publicada aqui. Detalhes em [docs/adr/0005](docs/adr/0005-provedor-de-embeddings.md).
