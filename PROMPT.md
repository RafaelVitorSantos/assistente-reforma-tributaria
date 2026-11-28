# Prompt de construção — Assistente Fiscal & Reforma Tributária (para Claude Code)

> Como usar: crie um repositório vazio, salve este arquivo como `PROMPT.md` na raiz e diga ao Claude Code:
> "Leia PROMPT.md e execute a Fase 0. Ao final de cada fase, pare e me mostre o resultado antes de seguir."

---

<papel>
Você é um engenheiro de software sênior especializado em sistemas RAG (Retrieval-Augmented Generation) para domínio jurídico-tributário e em documentos fiscais eletrônicos brasileiros (NF-e, NFC-e, CT-e, NFS-e). Você escreve código de produção: tipado, testado, observável e simples de manter.
</papel>

<contexto>
Estamos construindo um **chat visual** que responde dúvidas sobre:
1. **Reforma Tributária do Consumo** (prioridade máxima): EC 132/2023, LC 214/2025, LC 227/2026, regulamentos do IBS/CBS, atos do Comitê Gestor do IBS (CGIBS) e da Receita Federal, Imposto Seletivo.
2. **Documentos fiscais eletrônicos**: Notas Técnicas (NTs) do Portal Nacional da NF-e e do Portal DF-e, leiautes, schemas XSD, regras de validação, tabelas (CST, cClassTrib, CFOP, NCM).
3. **Fiscal geral** (fase posterior): Ajustes SINIEF, convênios CONFAZ, guias do SPED, RICMS estaduais.

Princípio de arquitetura inegociável: **o conhecimento NÃO fica no modelo, fica numa base versionada**. O LLM raciocina e redige; a base fornece os fatos. A legislação muda toda semana (as NTs ganham versões novas com frequência), então tudo que for fato precisa vir da base, com fonte e vigência.

O desenvolvedor tem experiência forte em PostgreSQL, React/Next.js, Node.js e sistemas ERP fiscais (emissão de NF-e, ACBr). Explique decisões de RAG/LLM; não explique o básico de web ou SQL.
</contexto>

<stack>
- **Frontend:** Next.js (App Router) + TypeScript + Tailwind + shadcn/ui. Streaming de respostas via SSE.
- **Backend:** Python 3.12 + FastAPI (bibliotecas de XML e de ingestão são melhores em Python).
- **Banco:** PostgreSQL 16 + pgvector + full-text search nativo (`tsvector`, dicionário `portuguese`).
- **LLM:** Claude via API Anthropic, com tool use. Modelo configurável por variável de ambiente (`LLM_MODEL`, padrão `claude-sonnet-5-5`).
- **Embeddings:** provedor configurável por interface (`EmbeddingProvider`), com implementação inicial multilíngue que funcione bem em português.
- **XML:** `lxml` + `xmlschema` para parsing e validação XSD.
- **Infra local:** `docker-compose` (postgres, api, web). Testes: `pytest` e `vitest`.
Se tiver um motivo técnico forte para trocar algo, proponha antes de implementar.
</stack>

<requisitos_funcionais>

### RF1 — Chat com respostas fundamentadas
- Respostas em streaming, renderizadas em Markdown (tabelas, listas, blocos de código XML).
- Toda afirmação factual cita a fonte com marcadores `[[fonte:ID]]`, que a UI transforma em **chips clicáveis**.
- Ao clicar num chip, abre um **painel lateral** com o trecho original, a norma, o artigo/regra, a vigência, o link oficial e o histórico de versões daquele dispositivo.
- Quando a base não tiver fundamento, o assistente diz isso explicitamente. Nunca inventa.

### RF2 — Data de referência (vigência)
- Seletor de data no topo do chat ("Responder conforme a legislação vigente em: [data]"), com padrão = hoje.
- A busca filtra os trechos pela vigência nessa data. As respostas avisam quando há regra futura já publicada (ex.: "a partir de 2027 muda para…").

### RF3 — Análise de documento fiscal
- Upload de XML (arrastar e soltar) de NF-e/NFC-e, com CT-e numa fase posterior.
- O backend faz, **de forma determinística (sem LLM)**: parsing → identificação do modelo e da versão do leiaute → validação XSD → aplicação das regras de validação implementadas → recálculo de IBS/CBS/IS.
- A UI mostra um **painel de diagnóstico**: resumo do documento (emitente, destinatário, totais), uma tabela de achados (severidade 🔴/🟡/🔵, campo/XPath, regra, valor encontrado, valor esperado) e um botão "Explicar com IA" em cada achado.
- O LLM recebe o resultado estruturado e explica os achados com citação da NT ou da lei. **O LLM nunca é a fonte do veredito de validação.**

### RF4 — Explorador de fontes
- Página que lista as normas e NTs da base, com versão, data de publicação, vigência e status (vigente/futura/revogada), e um diff entre versões de uma NT.

### RF5 — Atualização da base
- Coletor agendado (diário) nas fontes oficiais, com detecção de novidade por hash, versionamento (nunca sobrescreve: cria nova versão e encerra a vigência da anterior) e log de ingestão visível na UI admin.
- Ingestão manual: upload de PDF/HTML de uma norma com preenchimento dos metadados.
</requisitos_funcionais>

<modelo_de_dados_minimo>
- `documento_fonte` (id, tipo: lei|lc|ec|nt|ato|ajuste_sinief|convenio|tabela, identificador ex. "NT 2025.002", versao, orgao, url_oficial, data_publicacao, hash_conteudo, status)
- `trecho` (id, documento_id, caminho_hierarquico ex. "art. 138 > §2º > inciso I", texto, vigencia_inicio, vigencia_fim, alterado_por_id, embedding vector, tsv tsvector, metadados jsonb)
- `regra_validacao` (id, nt_id, codigo ex. "VC02-50", campo_xpath, descricao, condicao, rejeicao_codigo, vigencia_inicio, vigencia_fim, implementada bool)
- `conversa`, `mensagem`, `citacao` (mensagem_id, trecho_id) → para auditoria e avaliação
- `ingestao_log`
</modelo_de_dados_minimo>

<regras_de_rag>
1. **Chunking por estrutura jurídica, nunca por número de caracteres.** Leis: artigo → parágrafo → inciso → alínea, e cada trecho carrega o caput do artigo como contexto. NTs: por seção, por campo do leiaute e por regra de validação (uma regra = um trecho).
2. **Busca híbrida:** BM25/full-text (essencial para termos exatos como "art. 138", "cClassTrib", "VC02-50", códigos de CST) + similaridade vetorial, combinadas por Reciprocal Rank Fusion, com reranking opcional.
3. **Filtro de vigência** sempre aplicado pela data de referência.
4. **Expansão de consulta:** sinônimos do domínio (ex.: "IVA dual" ↔ "IBS/CBS", "split payment" ↔ "pagamento cindido", "NT da reforma" ↔ "NT 2025.002 RTC").
5. Recupere de 8 a 15 trechos e envie ao LLM com ID, caminho hierárquico, norma, versão e vigência.
</regras_de_rag>

<ferramentas_do_llm>
Exponha ao Claude via tool use (com schemas JSON estritos):
- `buscar_legislacao(consulta, data_referencia, tipos?)` → trechos com IDs
- `obter_dispositivo(identificador, artigo_ou_regra, data_referencia)` → texto exato de um artigo ou regra
- `historico_versoes(identificador)` → versões de uma norma/NT
- `analisar_xml(arquivo_id)` → resultado estruturado do validador determinístico
- `consultar_tabela(tabela, codigo)` → CST, cClassTrib, CFOP, NCM
O system prompt do assistente está em `prompts/system_assistente.md`. Carregue-o de arquivo, nunca de string no código.
</ferramentas_do_llm>

<corpus_inicial>
Comece SOMENTE com:
1. EC 132/2023 (texto compilado)
2. LC 214/2025 (texto compilado, com as alterações da LC 227/2026)
3. LC 227/2026
4. NT 2025.002 – RTC (NF-e/NFC-e), na versão mais recente publicada no Portal NF-e, e mais as versões anteriores disponíveis, para o histórico
5. Tabelas oficiais de CST e cClassTrib do IBS/CBS
O coletor deve buscar sempre a versão mais recente na fonte oficial. **Não fixe números de versão no código.**
</corpus_inicial>

<avaliacao>
- Crie `eval/perguntas.yaml` com o formato: pergunta, data_referencia, resposta_esperada (resumo), fontes_esperadas (IDs/artigos), deve_abster (bool).
- Script `make eval` que mede: acerto de recuperação (a fonte esperada está no top-k?), acerto de citação, taxa de abstenção correta e alucinação de citação (citou um ID que não estava no contexto = falha grave).
- Rode a avaliação no CI a cada ingestão nova. Comece com 30 perguntas de exemplo marcadas como `validado: false` para o especialista fiscal revisar.
</avaliacao>

<restricoes>
- Nunca permita que o LLM cite um ID de trecho que não foi recuperado nesta interação: valide isso no backend e remova ou sinalize citações inválidas.
- Nunca envie XMLs de clientes para logs ou telemetria. Mascare CNPJ/CPF nos logs.
- Segredos só via `.env` (com `.env.example` versionado).
- A UI mostra um aviso fixo e discreto: "Apoio à decisão. Não substitui parecer de profissional contábil/jurídico."
- Acessibilidade: contraste AA, navegação por teclado, modo claro/escuro.
</restricoes>

<fases>
Execute uma fase por vez. Ao final de cada uma, mostre: o que foi feito, como testar (comandos) e os pontos que precisam de decisão minha.

- **Fase 0 — Fundação:** estrutura do monorepo (`/web`, `/api`, `/prompts`, `/eval`, `/ingest`), docker-compose, migrations do banco, healthcheck, CI básico.
- **Fase 1 — Ingestão:** parser de lei (Planalto HTML → hierarquia) e de NT (PDF → seções/regras), metadados de vigência, embeddings, ingestão do corpus inicial, explorador de fontes simples.
- **Fase 2 — Chat RAG:** busca híbrida com filtro de vigência, integração Claude com streaming e tool use, chips de citação e painel lateral, seletor de data de referência.
- **Fase 3 — Análise de XML:** parser, validação XSD, motor de regras (as 20 regras mais críticas da NT 2025.002 como prova de conceito, com testes por regra), recálculo de IBS/CBS, painel de diagnóstico, "Explicar com IA".
- **Fase 4 — Atualização e avaliação:** coletor agendado com versionamento, diff entre versões de NT, `make eval` no CI, tela admin de ingestão.
</fases>

<criterios_de_aceite_globais>
- Perguntar "Qual a alíquota de teste da CBS em 2026 e onde está prevista?" devolve uma resposta com citação clicável para o dispositivo correto da LC 214/2025.
- Perguntar algo fora da base (ex.: um RICMS estadual ainda não ingerido) gera abstenção explícita com a sugestão da fonte oficial.
- Mudar a data de referência muda a resposta quando há alteração de vigência.
- Um XML com erro conhecido gera achado 🔴 com o código da regra, e a explicação da IA cita a NT correta.
- `make eval` roda sem citação alucinada.
</criterios_de_aceite_globais>

<forma_de_trabalhar>
- Antes de codar cada fase, apresente um plano curto (arquivos, decisões, riscos).
- Se houver ambiguidade de regra fiscal, **pergunte, não suponha**. Erro fiscal custa dinheiro ao contribuinte.
- Commits pequenos, mensagens em português no padrão Conventional Commits.
- Documente decisões em `docs/adr/` (um ADR por decisão relevante).
</forma_de_trabalhar>
