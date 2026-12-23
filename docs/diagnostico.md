# Diagnóstico do ChatRT (Fase 0)

Data: 23/12/2026. Base: branch `feat/xml-no-chat`, com as alterações locais ainda não commitadas
(curadoria automática, XML no chat). Nenhum arquivo do produto foi alterado; este é o único arquivo
novo.

Convenções:
- `arquivo:linha` aponta para o código lido.
- **não verificado** marca o que não foi confirmado lendo o código ou rodando algo.
- Os modos **Suporte** e **Desenvolvimento** não aparecem em nenhum arquivo do repositório (busca por
  "suporte", "modo" e "desenvolvimento" em `PROMPT.md`, `prompts/`, `docs/backlog.md` e `README.md`).
  A seção 9 usa uma interpretação minha, marcada como suposição, e a pergunta 1 da seção 11 pede a
  definição.

---

## 1. Fluxo de uma pergunta, da tela até a resposta

### Diagrama

```mermaid
sequenceDiagram
    autonumber
    participant U as Navegador (Next.js)
    participant P as Proxy Next /api/[...caminho]
    participant R as FastAPI POST /chat
    participant O as ServicoChat (orquestrador)
    participant DB as PostgreSQL (pgvector + FTS)
    participant L as Claude (agent_sdk ou api)
    participant F as Ferramentas (busca, dispositivo, tabela, XML)

    U->>P: POST /api/chat {mensagem, data_referencia, conversa_id}
    P->>P: confere rota na lista PERMITIDAS
    P->>R: repassa o corpo (streaming)
    R->>R: valida PedidoChat, verifica LLM, limite de turnos (429)
    R->>O: abrir()
    O->>DB: INSERT conversa/mensagem(user) + lê últimas 20 mensagens
    R-->>U: SSE "inicio"
    O->>L: system prompt (com a data) + histórico + pergunta + 6 ferramentas
    loop tool use
        L->>F: buscar_legislacao / obter_dispositivo / ...
        F->>DB: busca híbrida filtrada por vigência
        F-->>O: IDs entram em ctx.recuperados / ctx.documentos
        F-->>L: JSON com trechos, IDs, vigência, url
        O-->>U: SSE "ferramenta"
    end
    L-->>O: texto em pedaços com [[fonte:ID]] / [[doc:ID]]
    O->>O: FiltroCitacoes: ID foi devolvido NESTE turno? senão remove
    O-->>U: SSE "citacao" (metadados) e depois "texto"
    O->>DB: INSERT mensagem(assistant), recuperacao, citacao(valida)
    O-->>U: SSE "fim"
    U->>P: GET /api/trechos/{id}?data= (clique no chip)
    P->>R: GET /trechos/{id}: texto, documento, histórico do dispositivo
```

### Passo a passo, com referências

| # | Etapa | Onde |
|---|---|---|
| 1 | O navegador envia `POST /api/chat` | `web/src/lib/chat.ts:97` |
| 2 | O proxy Next só repassa rotas da lista `PERMITIDAS` e mantém o streaming | `web/src/app/api/[...caminho]/route.ts:12-17`, `:21-60` |
| 3 | A API valida o pedido (1 a 8000 caracteres, data de 2020 a 2040) | `api/app/chat/rotas.py:61-79` |
| 4 | Verifica a credencial do LLM (503) e o limite de turnos simultâneos (429, padrão 6) | `api/app/chat/rotas.py:148-160`, `api/app/config.py:54` |
| 5 | `abrir()` grava a pergunta e lê até 20 mensagens anteriores | `api/app/chat/orquestrador.py:166-220`, `api/app/config.py:53` |
| 6 | O system prompt é lido de arquivo e recebe a data de referência | `api/app/chat/orquestrador.py:116-130`, `prompts/system_assistente.md` |
| 7 | O LLM recebe 6 ferramentas: `buscar_legislacao`, `obter_dispositivo`, `historico_versoes`, `consultar_obrigatoriedade`, `consultar_tabela`, `analisar_xml` | `api/app/ferramentas/ferramentas.py:678-793` |
| 8 | No modo `agent_sdk`, nenhuma ferramenta nativa do Claude Code fica disponível (`tools=[]`, `setting_sources=[]`) | `api/app/llm/agent_sdk.py:93-104` |
| 9 | `buscar_legislacao` roda a busca híbrida e registra os IDs devolvidos em `ctx.recuperados` e `ctx.documentos` | `api/app/ferramentas/ferramentas.py:264-306` (registro em `:287-292`) |
| 10 | Busca: full-text + termos exatos + vetor, fundidos por RRF (k=60), sempre filtrados por vigência na data, `busca_padrao` e versão ativa | `api/app/busca/busca.py:1-12`, `:29`, `:50-52`, `:150-240` |
| 11 | O texto do modelo passa por `FiltroCitacoes` no instante da emissão | `api/app/chat/orquestrador.py:255-277`, `api/app/chat/citacoes.py:85-132` |
| 12 | Metadados do chip saem antes do texto que contém o marcador | `api/app/chat/orquestrador.py:331-349` |
| 13 | Persistência: resposta, trechos recuperados, citações com `valida` | `api/app/chat/orquestrador.py:396-469` |
| 14 | Eventos SSE com ping a cada 15 s; desconexão cancela o turno | `api/app/chat/rotas.py:1-17`, `:100-127` |
| 15 | O painel do chip busca o trecho, o documento e o histórico do dispositivo | `web/src/components/chat/painel-fonte.tsx:79`, `api/app/fontes/rotas.py:209-300` |

---

## 2. Coleta, divisão, indexação e atualização

### Fontes e coleta

| Fonte | Como entra | Onde |
|---|---|---|
| Leis (EC 132, LC 214, LC 227, Decreto 12.955 e alteradoras) | Página multivigente do Planalto (HTML), catálogo fixo | `ingest/chatrt_ingest/fontes/catalogo.py:1-20`, `ingest/chatrt_ingest/fontes/planalto.py` |
| NTs do Portal NF-e | Lista do portal; entra a NT configurada em `FONTES_NT` ou aceita pela curadoria automática | `ingest/chatrt_ingest/__main__.py:132-170`, `ingest/chatrt_ingest/fontes/portal_nfe.py` |
| NTs fora do escopo | Lista fixa com o motivo de cada uma | `ingest/chatrt_ingest/coletor.py:40-60` |
| Tabelas (CST, cClassTrib, cCredPres) | IT 2025.002 | `ingest/chatrt_ingest/tabelas/pipeline_tabelas.py` |
| Avisos do Portal DF-e (SVRS) | Página de avisos + efeitos curados (`efeitos.yaml`) ou automáticos | `ingest/chatrt_ingest/avisos/pipeline.py:97-300` |
| Atos Conjuntos RFB/CGIBS | PDF | `ingest/chatrt_ingest/atos/pipeline_atos.py` |

### Divisão (chunking por estrutura, não por caracteres)

- **Leis:** um trecho por artigo, parágrafo, inciso, alínea e item, com chave estável entre versões
  (`art33.par4.inc1`) e o caput dos ancestrais como contexto. Texto riscado do Planalto vira
  redação anterior. `ingest/chatrt_ingest/parsers/lei_planalto.py:1-25`.
- **Leis, visão geral:** ementa e estrutura (títulos e capítulos) viram trechos próprios.
  `ingest/chatrt_ingest/visao_geral.py`, `api/migrations/versions/0010_avisos_e_datas_da_norma.py`.
- **NTs:** uma regra de validação por trecho; o texto riscado em vermelho é descartado antes de
  extrair as tabelas; o leiaute vira `nt_campo` com XPath. `ingest/chatrt_ingest/parsers/nt_pdf.py:1-13`,
  `ingest/chatrt_ingest/nt/pipeline_nt.py:1-13`, `api/migrations/versions/0006_leiaute_e_sem_efeitos.py`.

### Indexação

- `trecho.tsv` (português com stemming e sem acento, pesos A/B/C para caminho, texto e contexto) e
  `trecho.tsv_simples` (termos exatos), índices GIN. `api/migrations/versions/0001_schema_inicial.py:30-38`, `:93-108`.
- `trecho.embedding vector(1024)` com índice HNSW (cosseno). `api/migrations/versions/0001_schema_inicial.py:88`, `:111`.
- Embedding contextual: `norma › caminho + caput + texto`, com cache permanente por
  SHA-256 do texto. `ingest/chatrt_ingest/embutir.py:1-30`, `api/migrations/versions/0009_embedding_cache.py`.
- Provedor padrão BGE-M3 int8 local (ONNX); Voyage é opcional. `api/app/config.py:25-37`.

### Atualização

- O coletor roda leis → NTs → atos → tabelas → avisos → embeddings, uma vez por dia (04:00 de
  Brasília) e quando a tela admin pede. Cada passo grava em `ingestao_log`.
  `ingest/chatrt_ingest/coletor.py:1-14`, `:36-37`, `:234-335`.
- Novidade detectada por hash. Nada é sobrescrito: conteúdo novo cria versão nova e a anterior vira
  `substituido`. `ingest/chatrt_ingest/pipeline.py:1-9`, `:245`, `:346-347`;
  `ingest/chatrt_ingest/nt/pipeline_nt.py:727-728`.
- O hash da lei cobre também os YAMLs de vigência, então corrigir uma data gera versão nova.
  `ingest/chatrt_ingest/pipeline.py:6-8`, `:58`.
- NT nova sem configuração: curadoria automática por duas leituras do LLM e conferência literal
  (alteração local, ainda não commitada). `ingest/chatrt_ingest/curadoria.py:1-20`,
  `api/migrations/versions/0015_curadoria_automatica.py`.

---

## 3. Versão, vigência e status

**Sim, a base distingue os três, em níveis diferentes.**

| Conceito | Onde fica | Referência |
|---|---|---|
| Versão do documento | `documento_fonte.versao` ("1.53" na NT; data da coleta na lei), único por identificador + escopo | `api/migrations/versions/0001_schema_inicial.py:45-46`, `api/migrations/versions/0005_vigencia_de_regras_de_nt.py:31-38` |
| Status editorial | `documento_fonte.status`: `ativo`, `substituido`, `revogado` | `api/migrations/versions/0001_schema_inicial.py:55-57` |
| Vigente/futura | Calculado pela data de referência, nunca gravado | `api/migrations/versions/0001_schema_inicial.py:53-54` |
| Vigência por dispositivo | `trecho.vigencia_inicio/fim` = produção de efeitos, intervalo `[início, fim)` | `api/migrations/versions/0002_semantica_vigencia.py:19-35` |
| Vigência formal e homologação | Em `trecho.metadados` | `api/migrations/versions/0002_semantica_vigencia.py:22-24` |
| Texto revogado sem data de fim | Gravado, mas fora da busca padrão (`busca_padrao = false`) | `api/migrations/versions/0004_trecho_busca_padrao.py` |
| Regra de NT por CRT × modelo | `regra_vigencia.situacao`: `definida`, `implementacao_futura`, `incerta`, `nao_aplicavel`, `sem_efeitos`, com precisão dia/mês/ano | `api/migrations/versions/0005_vigencia_de_regras_de_nt.py:54-72`, `api/migrations/versions/0006_leiaute_e_sem_efeitos.py:44-46` |
| Obrigatoriedade legal (Atos Conjuntos) | `obrigatoriedade_emissao`, separada da técnica, com `incerta` | `api/migrations/versions/0007_obrigatoriedade_incerta.py` |
| Data da norma × publicação × vigência | `documento_fonte.data_norma`, `data_publicacao`, `vigencia_inicio` | `api/migrations/versions/0010_avisos_e_datas_da_norma.py:35` |
| Adiamento por aviso | `aviso_efeito` (adia, suspende, incerto) | `api/migrations/versions/0010_avisos_e_datas_da_norma.py:43-59`, `api/migrations/versions/0015_curadoria_automatica.py:51-57` |

Observações:
- `status = 'revogado'` só é gravado ao desfazer um item da curadoria automática
  (`api/app/admin/rotas.py:175-176`). A revogação de uma lei é tratada por dispositivo, pela
  `vigencia_fim` do trecho. **não verificado:** se existe caminho para revogar uma lei inteira.
- O filtro da busca usa a vigência do trecho, não a do documento
  (`api/migrations/versions/0002_semantica_vigencia.py:31-34`, `api/app/busca/busca.py:50-52`).

---

## 4. Citação das fontes

### Como funciona

- O modelo escreve `[[fonte:ID]]` (trecho) ou `[[doc:ID]]` (metadados do documento).
  `api/app/chat/citacoes.py:1-18`, `prompts/system_assistente.md:35-37`.
- O backend aceita o marcador só se o ID foi devolvido por uma ferramenta **neste turno**; senão,
  remove do texto e grava `valida = false`. `api/app/chat/citacoes.py:116-132`,
  `api/app/chat/orquestrador.py:255-257`, `:429-468`.
- Caput e ancestrais voltam com ID próprio para o modelo não citar o inciso por um fato do caput.
  `api/app/ferramentas/ferramentas.py:167-257`.

### A citação corresponde ao trecho usado?

**Em tempo real, não é garantido.** O filtro do chat confere que o ID foi **recuperado**, não que o
texto do trecho **sustenta** a frase (`api/app/chat/conferencia.py:3-5` diz isso). A conferência de
sustentação existe, mas só roda no eval e na curadoria, não no chat
(`api/app/chat/conferencia.py` é importado só por `ingest/chatrt_ingest/avaliar_chat.py`,
`ingest/chatrt_ingest/curadoria.py` e `ingest/chatrt_ingest/__main__.py`).

Último eval registrado (`docs/relatorios/eval-llm.md`, 04/12/2026, 32 perguntas):

| Métrica | Valor |
|---|---|
| Citações alucinadas (ID não recuperado) | 0 |
| Citações sustentadas, entre as conferíveis | 85% (100/118) |
| Citações não conferíveis (sem número, data ou código) | 183 |
| Frases com número, data ou código sem citação | 57 |

Leitura: cerca de 15% das citações conferíveis apontam para um trecho que não contém o fato, e a
maioria das citações (183 de 301) não é conferível pelo método atual. Além disso, as 33 perguntas
de `eval/perguntas.yaml` estão com `validado: false`: nenhuma foi revisada por especialista.

---

## 5. O que já existe: XML, cálculo, login, permissão, histórico

| Recurso | Existe? | Detalhe | Referência |
|---|---|---|---|
| Leitura de XML (NF-e/NFC-e) | Sim | lxml sem DTD, sem entidades, sem rede; limites de 5 MB, 20 atributos, profundidade 60 | `api/app/analise/leitura.py:1-25`, `:144-152` |
| Validação XSD | Sim | Pacote PL_010h v1.03 local | `api/app/analise/xsd.py:13-31` |
| Regras de validação | Sim, parcial | 23 códigos UB (NT 2025.002), gravidade pela `regra_vigencia` do CRT e modelo | `api/app/analise/regras.py:440-466`, `api/app/analise/servico.py:1-7` |
| Cálculo (recálculo IBS/CBS) | Sim, parcial | `v = vBC × p/100 − vDif − vDevTrib`, tolerância 0,01 | `api/app/analise/regras.py:236-275` |
| Alíquotas do cálculo | **Fixas no código** (2025-2028), não vêm da base | `api/app/analise/regras.py:173-180` |
| XML no chat | Sim (alteração local) | O XML colado vai para `/xml/analisar`; o LLM lê só o resultado pela ferramenta `analisar_xml` | `web/src/lib/xml-no-chat.ts:1-40`, `api/app/ferramentas/ferramentas.py:645-676` |
| Retenção da análise | 7 dias, só o resultado, CPF/CNPJ mascarados | `api/migrations/versions/0012_analise_xml.py:7-8`, `:27`; `api/app/analise/servico.py:101-110`, `:207` |
| Login | **Não** | Nenhuma rota, tabela ou middleware de usuário | busca por `login`, `usuario`, `auth` em `api/app` e `web/src` |
| Permissão | **Só um token de admin opcional** | `ADMIN_TOKEN` vazio = sem autenticação | `api/app/config.py:59-60`, `api/app/admin/rotas.py:52-57` |
| Histórico de conversas | Sim, sem dono | Listar, abrir, renomear, apagar; todas as conversas são visíveis a quem acessa | `api/app/chat/rotas.py:188-320`, `web/src/components/chat/sidebar.tsx` |
| Histórico de versões de norma | Sim | Ferramenta `historico_versoes`, painel do chip, diff de NT | `api/app/ferramentas/ferramentas.py:458`, `api/app/fontes/rotas.py:142`, `:209` |

---

## 6. Testes

Rodados em 23/12/2026, nesta máquina (Windows, Postgres local na porta 5433), sobre a árvore de
trabalho atual, **com as alterações não commitadas**.

| Suíte | Comando | Resultado |
|---|---|---|
| API (pytest) | `cd api && REQUIRE_DB=1 .venv/Scripts/python -m pytest -q` | **133 passaram, 8 falharam, 28 com erro, 1 pulado** (9 min). Em banco exclusivo: **180 passaram, 1 falhou** (3.14) e **179 passaram, 2 falharam** (3.12) |
| Ingestão (pytest) | `cd ingest && pytest -q -m "not corpus_real"` | **170 passaram**, 7 fora da seleção (`corpus_real`, precisam do corpus completo) (7 min) |
| Web (vitest) | `cd web && npx vitest run` | **40 passaram** em 8 arquivos |

Os 36 problemas da API têm uma causa só: `relation "ingestao_log" does not exist`. Os testes
encontram o banco de teste sem tabelas logo depois de `banco_migrado` aplicar as migrations
(`api/tests/conftest.py:55-60`). Afetados: `test_admin`, `test_analise_api`, `test_busca`,
`test_chat`, `test_ferramentas`, `test_fontes`, `test_health` (1) e 7 de `test_migrations`.
Rodar `tests/test_admin.py` sozinho repete o erro.

**Causa (investigada depois): o banco de teste era compartilhado, não era a versão do Python.**

- O nome `chatrt_test` vem do `.env` (`TEST_DATABASE_URL`), e a fixture o apaga e recria com
  `DROP DATABASE ... WITH (FORCE)` (`api/tests/conftest.py:29-41`). O Postgres da porta 5433 é uma
  instância temporária de outra sessão do Claude, que trabalhava neste mesmo repositório ao mesmo
  tempo. Quem recria o banco no meio da execução do outro deixa esse outro sem tabelas.
- Prova por eliminação: com uma cópia do código em banco exclusivo (`chatrt_test_d312`,
  `chatrt_test_d314`), **todos os testes de banco passaram em Python 3.12.11 e em 3.14**, em 44 s
  em vez de 9 min. As duas versões usam SQLAlchemy 2.1. A migração isolada num banco novo também
  criou as 19 tabelas na revisão `0015`.
- **não verificado:** qual processo da outra sessão recriou o banco. Não há log de comandos
  nessa instância.

Falhas restantes, sem relação com o banco:

| Teste | Versões | Causa |
|---|---|---|
| `test_llm.py::test_factory_padrao_e_agent_sdk_e_exige_token` | 3.12 e 3.14 | Vazamento de ambiente entre testes. `recarregar_do_arquivo()` grava `LLM_PROVIDER` em `os.environ` (`api/app/config.py`, código novo e não commitado da tela Configurações). Sozinho, o teste passa; depois de `tests/test_configuracao.py`, falha (`'api' == 'agent_sdk'`) |
| `test_embeddings.py::test_factory_cria_voyage_com_chave_e_modelo_padrao` | só 3.12 | Ambiente: o venv 3.12 montado para a investigação não tem o extra `voyage`, que o CI instala (`.github/workflows/ci.yml`, `pip install -e ".[dev,voyage]"`) |

- O CI passou nas 4 últimas execuções (main em 21/12/2026), que não incluem as alterações locais.
- **não verificado:** lint, mypy, typecheck e `npm run build`, que o CI roda e eu não rodei. O eval
  (`make eval`) também não foi rodado, porque usa o LLM e tem custo.

Cobertura funcional dos testes (por nome de arquivo): chat e citações (`api/tests/test_chat.py`,
`test_citacoes.py`, `test_conferencia.py`), busca (`test_busca.py`), ferramentas, XML
(`test_analise_api.py`, `test_analise_regras.py`), migrations, mascaramento de log
(`test_logging.py`), parsers e vigência (`ingest/tests/`), componentes da interface (`web/src/**/*.test.tsx`).

---

## 7. Riscos de segurança e de vazamento de dados

Em ordem de gravidade.

| # | Risco | Evidência | Impacto |
|---|---|---|---|
| S1 | **Sem autenticação de usuário.** Quem alcança a porta web lê, renomeia e apaga todas as conversas de todos | `api/app/chat/rotas.py:188-245`; não há tabela de usuário (`api/migrations/versions/0001_schema_inicial.py:139-157`) | Vazamento de perguntas de clientes; aceitável só em uso pessoal na própria máquina |
| S2 | **O token de admin não protege a tela admin.** O proxy Next injeta `ADMIN_TOKEN` em qualquer pedido do navegador para `admin/*` | `web/src/app/api/[...caminho]/route.ts:38-41` | Quem abre a interface dispara coleta e desfaz curadoria; o token só barra o acesso direto à API |
| S3 | **No Docker, as portas ficam abertas na rede.** `ports` sem IP de host publica em todas as interfaces: Postgres (5433), API (8000, sem o filtro do proxy) e web (3001) | `docker-compose.yml:11-13`, `:39-40`, `:61-62` | Em rede compartilhada, acesso direto ao banco e à API |
| S4 | **Senha padrão do banco** `chatrt` no exemplo | `.env.example:8` | Combinado com S3, banco aberto. O instalador sem Docker gera senha e escuta só em 127.0.0.1 (`instalador/instalar.ps1:237`, `instalador/comum.ps1:198`, `instalador/chatrt.ps1:51-53`) |
| S5 | **Conversa guardada em claro, sem prazo.** A mascaração de CPF/CNPJ vale só para logs, não para o banco nem para o que vai ao LLM | `api/app/logging_config.py:1-21`; `api/app/chat/orquestrador.py:213-219` grava a pergunta como veio | Dados de clientes colados na pergunta ficam no banco e vão para a Anthropic |
| S6 | **XML colado fora do formato reconhecido vai inteiro ao LLM.** A detecção exige `<infNFe` | `web/src/lib/xml-no-chat.ts:8-11` | **não verificado:** se o composer bloqueia ou avisa quando a detecção falha (CT-e, XML truncado, sem `infNFe`) |
| S7 | **Credencial do Claude é pessoal.** `agent_sdk` usa o token da assinatura de quem instala | `api/app/config.py:18-21`, `README.md:149` | Expor a instância a terceiros usa a assinatura de outra pessoa e pode violar os termos |
| S8 | **Curadoria automática aplica sem confirmação humana** quando as duas leituras concordam | `ingest/chatrt_ingest/curadoria.py:12-14` | Uma leitura errada e consistente vira dado definitivo; mitigado pela conferência literal e pelo "desfazer" (`api/app/admin/rotas.py:134-184`) |
| S9 | **Injeção de prompt pelas fontes.** Texto oficial e avisos vão ao LLM como resultado de ferramenta | `api/app/ferramentas/ferramentas.py:264-306` | Baixo: o LLM só tem ferramentas de leitura (`api/app/llm/agent_sdk.py:93-97`) |
| S10 | **CORS e limite de taxa.** CORS restrito a `localhost:3001`; há limite de 6 turnos simultâneos, mas não por cliente | `api/app/main.py:71-76`, `api/app/chat/rotas.py:155-160` | Baixo em uso local |

Pontos já protegidos: XML sem DTD e sem rede (`api/app/analise/leitura.py:151-152`), XML nunca gravado
nem logado (`api/app/analise/rotas.py:1`, `:33-35`), log sem conteúdo da conversa
(`api/app/chat/orquestrador.py:11`, `:317-327`), segredos como `SecretStr` (`api/app/config.py:21-22`),
schemas estritos nas ferramentas (`api/app/ferramentas/ferramentas.py:1-10`).

---

## 8. Componentes: estado e recomendação

| Componente | Estado | Decisão | Motivo |
|---|---|---|---|
| Proxy Next com lista de rotas | Funciona | Ajustar | Não deve injetar o token admin sem sessão (S2) |
| `POST /chat` + SSE | Funciona, testado | Manter | Streaming, ping, cancelamento e limite já resolvidos |
| Orquestrador e persistência | Funciona | Ajustar | Falta dono da conversa e o modo do atendimento |
| Filtro de citações (ID recuperado) | Funciona, 0 alucinadas no eval | Manter | Requisito central já atendido |
| Conferência de sustentação | Existe só no eval | Ajustar | Levar ao chat como sinal na resposta (85% sustentadas hoje) |
| Busca híbrida com vigência | Funciona, avaliada | Manter | RRF + FTS + vetor, filtro de vigência em todos os canais |
| Ferramentas do LLM | 6 ferramentas | Ajustar | Faltam ferramentas para o modo Desenvolvimento (leiaute, diff) |
| Modelo de dados de vigência | Rico e consistente | Manter | Versão, status, vigência por dispositivo e por CRT × modelo |
| Parsers (Planalto, NT, IT, avisos) | Funcionam, com fixtures | Manter | Chunking por estrutura, como pedido |
| Coletor agendado | Funciona | Manter | Hash, versionamento, log |
| Curadoria automática | Nova, não commitada | Ajustar | Decidir se `aceita` precisa de confirmação humana (S8) |
| Análise de XML | Funciona, parcial | Manter | Determinística, segura |
| Alíquotas do recálculo | Fixas no código | Ajustar | Deveriam vir da base, com citação |
| Autenticação e permissão | Inexistente | Substituir (criar) | Necessária para uso por mais de uma pessoa |
| Docker Compose | Funciona | Ajustar | Publicar portas só em 127.0.0.1 (S3) |
| Instalador sem Docker | Funciona | Manter | Já escuta só em 127.0.0.1 e gera senha |
| Eval | Roda | Ajustar | 33 perguntas, nenhuma validada; nada de Suporte/Desenvolvimento |

---

## 9. Lacunas para os modos Suporte e Desenvolvimento

> **Suposição:** como o repositório não define os modos, uso esta leitura até a resposta da
> pergunta 1:
> - **Suporte:** atender quem usa o ERP (contador, analista fiscal, suporte técnico): "por que a
>   SEFAZ rejeitou?", "qual CST uso?", a partir de um XML ou de uma rejeição.
> - **Desenvolvimento:** apoiar quem implementa o ERP: campos e XPath do leiaute, o que mudou entre
>   versões de NT, regras novas, datas de produção por ambiente.

### Comuns aos dois

| Lacuna | Evidência |
|---|---|
| Não há conceito de modo: um único system prompt para todos | `api/app/chat/orquestrador.py:123-130`, `prompts/system_assistente.md:7` |
| Conversa sem dono nem modo gravado | `api/migrations/versions/0001_schema_inicial.py:139-157` |
| Sustentação da citação não é conferida no chat | seção 4 |

### Suporte

| Lacuna | Evidência |
|---|---|
| Não há busca por código de rejeição (`cStat`) a partir da mensagem da SEFAZ | `regra_validacao.rejeicao_codigo` existe (`api/migrations/versions/0001_schema_inicial.py:124`), mas nenhuma ferramenta recebe `cStat` (`api/app/ferramentas/ferramentas.py:678-736`). **não verificado:** se a busca full-text acha pelo número |
| Só NF-e e NFC-e; CT-e e outros modelos ficam de fora | `api/app/analise/leitura.py:167-169`, `docs/backlog.md` |
| Cobertura de regras parcial (23 códigos UB) | `api/app/analise/regras.py:440-466` |
| Tabelas sem CFOP e NCM (o `PROMPT.md` pede) | `api/app/ferramentas/ferramentas.py:719-727`, `PROMPT.md` (ferramentas do LLM) |
| Sem regras estaduais (RICMS, ICMS): a resposta é abstenção | `docs/backlog.md` |
| Linguagem: o prompt fala com fiscais, contadores e desenvolvedores ao mesmo tempo | `prompts/system_assistente.md:7` |

### Desenvolvimento

| Lacuna | Evidência |
|---|---|
| Leiaute (`nt_campo`, XPath) existe na base, mas o LLM não tem ferramenta para consultá-lo | `api/migrations/versions/0006_leiaute_e_sem_efeitos.py`; ausente em `api/app/ferramentas/ferramentas.py:678-736` |
| Diff entre versões de NT só na tela, não no chat | `api/app/fontes/rotas.py:142`; ausente nas ferramentas |
| Diff de NT ruidoso (notas anexadas à regra errada) | `docs/backlog.md`, seção "Técnico" |
| Datas de homologação ficam em metadados, não consultáveis | `api/migrations/versions/0002_semantica_vigencia.py:22-24` |
| Sem exemplos de XML corretos por regra ou CST para o desenvolvedor copiar | **não verificado** se algum relatório em `docs/relatorios/` cumpre esse papel |

---

## 10. Arquitetura proposta: a menor mudança viável

A base, a busca, as citações e a ingestão estão sólidas. A proposta mexe só na borda: modo, dono e
conferência.

```mermaid
flowchart LR
    U[Navegador] -->|sessão| P[Proxy Next]
    P -->|usuario_id + modo| R[POST /chat]
    R --> O[Orquestrador]
    O -->|system_base + system_modo| L[Claude]
    O --> FT[Ferramentas comuns]
    O --> FS[Ferramentas Suporte: rejeicao por cStat]
    O --> FD[Ferramentas Dev: leiaute, diff de NT]
    FT & FS & FD --> DB[(PostgreSQL atual)]
    L --> C1[Filtro de ID: mantém]
    C1 --> C2[Conferência de sustentação: NOVO, marca e não bloqueia]
    C2 --> U
```

Mudanças, em ordem:

1. **Modo como parâmetro.** `modo: "suporte" | "desenvolvimento"` no `PedidoChat`
   (`api/app/chat/rotas.py:61`) e na tabela `conversa` (uma migration). O system prompt vira base +
   um arquivo por modo em `prompts/`. A lista de ferramentas passa a depender do modo
   (`api/app/ferramentas/ferramentas.py:783`).
2. **Duas ferramentas novas sobre dados que já existem:** `consultar_leiaute` (sobre `nt_campo`) e
   `diferencas_nt` (sobre `nt_diferenca`) para o modo Desenvolvimento; `buscar_rejeicao` (sobre
   `regra_validacao.rejeicao_codigo`) para o modo Suporte. Sem tabelas novas.
3. **Conferência no chat.** Chamar `app/chat/conferencia.py` ao fim do turno e mandar o resultado
   no evento `fim`; a UI marca a citação "não conferida" ou "não sustentada". Não bloqueia a
   resposta.
4. **Fechar S2 e S3 sem login completo.** O proxy deixa de injetar o token admin sem sessão;
   o Compose publica as portas em `127.0.0.1`.
5. **Login e dono da conversa só se houver mais de um usuário** (pergunta 2). Se for só você, não
   é preciso.

Fica igual: banco e migrations existentes, parsers, coletor, busca, filtro de citações, análise de XML.

---

## 11. Perguntas que só você pode responder

Da mais importante à menos importante.

1. **O que são os modos Suporte e Desenvolvimento?** Quem usa cada um, que perguntas fazem e o
   que muda na resposta (tom, ferramentas, fontes). A seção 9 é uma suposição.
2. **Quem vai usar o ChatRT?** Só você, na sua máquina; uma equipe na rede; ou clientes pela
   internet. Isso decide login, permissão, retenção e se a assinatura pessoal do Claude pode ficar
   (S1, S5, S7).
3. **Dados de clientes podem ir para a Anthropic e ficar no banco?** Se não, é preciso mascarar
   CPF/CNPJ na pergunta antes do LLM e definir prazo para apagar conversas (S5).
4. **A curadoria automática pode aplicar `aceita` sem você confirmar?** (S8)
5. **Uma citação "não sustentada" deve aparecer marcada, ser removida ou impedir a resposta?**
6. **Quais documentos e escopo entram primeiro em cada modo?** CT-e, CFOP/NCM, regras estaduais.
7. **Quem valida as 33 perguntas do eval**, e você quer perguntas próprias de Suporte e de
   Desenvolvimento?
8. **As alíquotas do recálculo podem continuar fixas no código** até sair a alíquota de referência,
   ou devem vir da base com citação?
