# ADR 0008 — Pipeline de ingestão de leis e motor de vigência

- **Status:** aceito
- **Data:** 2026-11-28

## Contexto

A partir do parser (ADR 0007), cada dispositivo precisa virar trecho no banco com o **período de
produção de efeitos** (ADR 0002), sem inventar datas e de forma reprocessável quando o especialista
validar o YAML.

## Decisões

### Fluxo
`baixar (Planalto) → parse → checagem cruzada com o compilado → hash → [sem novidade?] → normas
alteradoras → motor de vigência → documento_fonte + trechos (1 transação) → ingestao_log`.
**Embeddings ficam num passo separado e retomável** (`embutir`). Uma falha da API de embeddings não
desfaz a ingestão, e reprocessar não paga embeddings de novo.

### Datas: de onde vem cada uma (ordem de precedência)
1. **Anotação explícita do Planalto** "(Vigência: 1º/1/2027 a 31/12/2028)", por exemplo nas tabelas do
   Simples, uma por período.
2. **Regra do YAML da própria norma** (`ingest/chatrt_ingest/vigencia/dados/<norma>.yaml`), gerada em
   rascunho a partir da cláusula de efeitos (LC 214 art. 544, LC 227 art. 182, EC 132 art. 23) e revisada
   pelo especialista (`validado: true`). Vence a regra mais específica (`art450.par1` > `art450` > `*`).
3. **Data de publicação no DOU**, como base **provisória**, com `vigencia_incerta = true`.

### Alterações e revogações
- A redação **atual** alterada ou incluída pela norma A começa em `max(base, efeito(A))` (regra
  confirmada pelo especialista em 28/11/2026). `efeito(A)` é a **data de efeito do dispositivo
  alterador**, não a publicação de A: a âncora `Lcp227.htm#art174` é resolvida pelo YAML da LC 227, que
  aplica o art. 182 dela. Só quando A não tem YAML, ou quando a regra do alterador é não interpretada,
  usa-se a publicação de A, como data provisória marcada `vigencia_incerta`.
- **Alteração na própria cláusula de efeitos** (ex.: LC 227 alterando o art. 544 da LC 214): os trechos
  datados pela regra afetada ficam com `vigencia_incerta` e `fonte_vigencia = …:clausula-alterada`,
  **sem recálculo**. Se o caput da cláusula foi alterado, todas as regras ficam incertas (decisão do
  especialista em 28/11/2026).
- A redação **anterior** vale de `[base, início da atual)`. Se o intervalo for vazio (alterada antes de
  produzir efeitos), ela vai para `metadados.redacoes_sem_efeitos` e não vira trecho.
- **Revogado** pela norma R: a última redação vale de `[base, efeito(R))`.
- **Filho riscado sem anotação própria** herda o fim do ancestral revogado ou reescrito mais próximo
  (`metadados.fim_herdado_de`). Ex.: os incisos do art. 217, revogado pela LC 227.
- **Revogado sem data de fim:** é gravado com `vigencia_incerta` e `metadados.fim_desconhecido`, e
  **fora da busca padrão** (`trecho.busca_padrao = false`, migration 0004). Fica visível no explorador e
  no histórico do dispositivo, mas o RAG não o trata como vigente (decisão do especialista em
  28/11/2026; antes ele era descartado). Em geral são linhas de tabela da LC 123 substituídas e
  parágrafos renumerados.
- **Revogado antes de produzir efeitos** (intervalo vazio) continua não gravado e gera aviso.

### Normas alteradoras fora do corpus
São registradas **só com metadados** (`somente_metadados = true`; migration 0003): sigla, link do
Planalto, ementa e data do DOU lidos da própria página. Em 2026-11-28 isso cobriu a LC 235/2026 (DOU
28/08/2026). Quando a norma for ingerida por completo, `trecho.alterado_por_id` é reapontado para ela.

### Versionamento
- Uma versão nova recebe uma linha nova em `documento_fonte`, e a anterior vira `substituido`. Nunca há
  sobrescrita.
- **O hash da versão cobre o texto normalizado e os YAMLs de vigência usados** (da norma e das
  alteradoras). Quando o especialista valida ou corrige uma data, a próxima ingestão gera versão nova
  sozinha. Se nada mudou, o resultado é `sem_novidade`.
- Ordem do corpus: EC 132 → LC 227 → LC 214. A alteradora vem antes da alterada, para que as datas das
  alterações venham do YAML e não da publicação provisória.

### Embedding contextual
O texto embutido é `"<norma> › <caminho>\n<contexto (caput › …)>\n<texto>"`, com o marcador
"[redação anterior, não mais vigente]" quando for o caso. No banco, `trecho.texto` fica só com a
redação do dispositivo.

## Resultado (corpus em 2026-11-28)

| norma | trechos | avisos |
|---|---|---|
| EC 132/2023 | 486 | 0 |
| LC 227/2026 | 2.132 | 0 |
| LC 214/2025 | 5.935 | 95 (92 revogados sem data, não gravados; 1 revogado antes de produzir efeitos; 2 incisos duplicados na fonte) |
| LC 235/2026 | só metadados | — |

## Estado da revisão dos YAMLs (28/11/2026)
- **EC 132 art. 23:** validado ("em AAAA" = 1º/1/AAAA).
- **LC 227 art. 182, II:** `vigencia_incerta` por decisão do especialista, com nota no YAML. Data
  candidata 10/03/2026 (eleição publicada na Portaria CGIBS 1/2026, mandato até 31/03/2027), mas a
  imprensa descreve a presidência como interina, com o mandato efetivo em 2027. Ambíguo; aguarda
  revisão. A nota é copiada para `metadados.vigencia_nota` dos trechos.
- **LC 214 art. 544 e demais regras da LC 227:** rascunho, ainda não validados.
