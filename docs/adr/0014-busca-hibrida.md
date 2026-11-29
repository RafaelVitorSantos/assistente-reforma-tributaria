# ADR 0014 — Busca híbrida com filtro de vigência

- **Status:** aceito (reranker: aguarda decisão do especialista)
- **Data:** 2026-11-29
- **Relacionados:** ADR 0003 (índices), ADR 0005 (embeddings), ADR 0012 (situação das regras)

## Decisões

1. **Três canais**, combinados por Reciprocal Rank Fusion (k = 60, pesos iguais):
   - **texto completo** (`tsv`, `pt_unaccent`): OR dos lexemas da pergunta mais a expansão por
     sinônimos (`api/app/busca/sinonimos.yaml`, versionado), ordenado por `ts_rank_cd` com
     normalização pelo tamanho (`BUSCA_NORMA_TEXTO=34`);
   - **exato**: referências reconhecidas na pergunta viram chaves de dispositivo ("art. 346" →
     `art346`, "VC02-50" → `regra:VC02-50`, cClassTrib, CST, cCredPres) e o índice literal
     (`tsv_simples`) cobre códigos;
   - **vetor** (BGE-M3, cosseno, HNSW com `iterative_scan`), só com vetores do provedor ativo.
2. **Filtro sempre aplicado:** trecho vigente na data de referência, `busca_padrao`, versão ativa do
   documento; nas NTs a janela do texto já escolhe a versão.
3. **Retorno:** 12 trechos (`BUSCA_K`) com ID, norma, versão, caminho, vigência e link oficial. Para
   regra de NT, a situação por CRT × modelo, os alertas (adiamento ⚠️), a precedência entre NTs e a
   fonte do modelo.
4. **Normalização do texto** escolhida pelo eval de recuperação (27 perguntas, sem as de abstenção):

   | `ts_rank_cd` | acerto@1 | acerto@3 | acerto@5 | acerto@10 | MRR |
   |---|---:|---:|---:|---:|---:|
   | 32 (sem tamanho) | 0,37 | 0,48 | 0,59 | 0,81 | 0,48 |
   | **34 (÷ tamanho)** | 0,37 | **0,59** | **0,78** | **0,85** | **0,52** |
   | 40 (÷ palavras únicas) | 0,37 | 0,52 | — | 0,85 | 0,49 |
   | 35 / 42 | ≤ 0,30 | ≤ 0,56 | — | ≤ 0,81 | ≤ 0,46 |

5. **Reranker** (`BAAI/bge-reranker-v2-m3`, cross-encoder, 30 candidatos): atrás de
   `BUSCA_RERANKER=bge`, **desligado**. Melhora a recuperação, mas a latência em CPU é inviável para o
   chat:

   | | acerto@1 | acerto@3 | acerto@10 | MRR | latência p50 | latência p95 |
   |---|---:|---:|---:|---:|---:|---:|
   | sem reranker | 0,37 | 0,59 | 0,85 | 0,52 | 0,8 s | 2,1 s |
   | com reranker | 0,33 | 0,74 | 0,89 | 0,54 | 111 s | 152 s |

   Medido numa máquina sem GPU, com a ingestão concorrendo pela CPU em parte do tempo.

## Consequências

- Eval de recuperação reproduzível: `python -m chatrt_ingest avaliar-busca [--reranker]` →
  `docs/relatorios/eval-recuperacao.md`. Mudança em sinônimos, pesos ou normalização passa por ele.
- Pesos diferentes por canal ficam para quando o eval estiver validado pelo especialista (backlog).
