# ADR 0003 — Índices de busca (full-text + vetorial)

- **Status:** aceito
- **Data:** 2026-11-28

## Contexto

A busca híbrida precisa achar tanto linguagem natural ("alíquota de teste") quanto termos exatos
("art. 138", "cClassTrib", "VC02-50", "CST 410"). O `ts_debug` no Postgres 16 mostrou:

| entrada      | tokens do parser `default`                          | problema                         |
|--------------|-----------------------------------------------------|----------------------------------|
| `alíquota`   | `alíquot` (com acento)                              | "aliquota" digitado não casa     |
| `IBS/CBS`    | um único token `file`: `ibs/cbs`                    | busca por "CBS" não casa         |
| `VC02-50`    | `vc02` + `-50`                                      | ok com `phraseto_tsquery`        |
| `2025.002`   | `float` `2025.002`                                  | ok                               |

## Decisões

1. **Duas configurações de text search:**
   - `pt_unaccent`: `portuguese_stem` + `unaccent`. Coluna `tsv`, com pesos A (caminho hierárquico),
     B (texto) e C (contexto/caput). Serve à linguagem natural.
   - `pt_simples`: `simple` + `unaccent`, sem stemming. Coluna `tsv_simples`. Serve a códigos e termos
     técnicos, que o stemmer pode mutilar.
2. **`/` vira espaço antes de indexar**, nas duas colunas e também na consulta. Isso resolve `IBS/CBS`.
3. **Colunas geradas (`STORED`)**: o índice não fica dessincronizado do texto.
4. **Embedding `vector(1024)` com HNSW (`vector_cosine_ops`).** 1024 é a dimensão de modelos multilíngues
   fortes em português (BGE-M3, multilingual-e5-large, Voyage). Trocar para outra dimensão exige uma nova
   migration. `embedding_modelo` registra o modelo que gerou cada vetor, e um check exige que vetor e
   modelo estejam ambos presentes ou ambos ausentes.
5. **Filtro de vigência + HNSW:** o filtro `vigencia @> data` é aplicado junto com a busca vetorial. Com o
   pgvector 0.8 (instalado: 0.8.7) há iterative index scan (`SET hnsw.iterative_scan = relaxed_order`),
   que evita o problema de o HNSW devolver k vizinhos que o filtro depois descarta. A configuração será
   feita na Fase 2.

## Consequências

- Duas colunas `tsvector` dobram o espaço do índice FTS. O corpus é pequeno (milhares de trechos), então
  isso é irrelevante.
- O RRF da Fase 2 combina três listas: `tsv`, `tsv_simples` e a busca vetorial.
