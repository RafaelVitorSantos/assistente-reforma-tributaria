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
- A redação **atual** alterada ou incluída pela norma A começa em `max(base, efeito(A))`. `efeito(A)` sai
  do YAML de A, aplicado ao **dispositivo alterador exato** (âncora `Lcp227.htm#art174` → art. 174 da
  LC 227). Sem YAML, usa a publicação de A, marcada como incerta.
- A redação **anterior** vale de `[base, início da atual)`. Se o intervalo for vazio (alterada antes de
  produzir efeitos), ela vai para `metadados.redacoes_sem_efeitos` e não vira trecho.
- **Revogado** pela norma R: a última redação vale de `[base, efeito(R))`.
- **Filho riscado sem anotação própria** herda o fim do ancestral revogado ou reescrito mais próximo
  (`metadados.fim_herdado_de`). Ex.: os incisos do art. 217, revogado pela LC 227.
- **Na dúvida, não grava.** Um texto revogado sem nenhuma pista de data de fim **não** é gravado (se
  fosse, apareceria como vigente). Fica em aviso no `ingestao_log`. Na ingestão de 2026-11-28 foram 92
  casos, em geral linhas de tabela da LC 123 substituídas e parágrafos renumerados.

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

## Pendências para o especialista
- Revisar os três YAMLs, principalmente:
  - LC 227 art. 182, II: efeito "a partir da eleição do Presidente do CGIBS", ainda não datado.
  - EC 132 art. 23: "em 2027" foi interpretado como 1º/1/2027.
- Os casos de redação alterada antes de produzir efeitos (LC 214 com efeitos em 2027 e alterada pela
  LC 227 em 2026) usam `max(base, efeito)`. Confirmar a leitura.
