# ADR 0014 — Busca híbrida com filtro de vigência

- **Status:** aceito
- **Data:** 2026-11-29
- **Relacionados:** ADR 0003 (índices), ADR 0005 (embeddings), ADR 0012 (situação das regras)

## Decisões

1. **Três canais**, combinados por Reciprocal Rank Fusion (k = 60, pesos iguais):
   - **texto completo** (`tsv`, `pt_unaccent`): OR dos lexemas da pergunta mais a expansão por
     sinônimos (`api/app/busca/sinonimos.yaml`, versionado). A ordem é:
     1. cobertura: quantos lexemas distintos da consulta o trecho contém, dividido por
        `1 + ln(1 + tamanho/800)` (`BUSCA_ESCALA_TAMANHO`);
     2. desempate por `ts_rank_cd` normalizado pelo tamanho (`BUSCA_NORMA_TEXTO=34`).

     A cobertura evita que um trecho longo, com um termo repetido muitas vezes, vença o trecho
     curto que tem todos os termos;
   - **exato**: referências reconhecidas na pergunta viram chaves de dispositivo ("art. 346" →
     `art346`, "VC02-50" → `regra:VC02-50`, cClassTrib, CST, cCredPres) e o índice literal
     (`tsv_simples`) cobre códigos;
   - **vetor** (BGE-M3, cosseno, HNSW com `iterative_scan`), só com vetores do provedor ativo.
2. **Filtro sempre aplicado:** trecho vigente na data de referência, `busca_padrao`, versão ativa do
   documento; nas NTs a janela do texto já escolhe a versão.
3. **Retorno:** 12 trechos (`BUSCA_K`) com ID, norma, versão, caminho, vigência e link oficial. Para
   regra de NT, a situação por CRT × modelo, os alertas (adiamento ⚠️), a precedência entre NTs e a
   fonte do modelo.
4. **Sinônimos direcionais** (`sinonimos.yaml` v3). A expansão vai do termo específico para os
   equivalentes. Termos genéricos (`nao_expandem`: IBS, CBS, NF-e, Simples, CST, validação…)
   aparecem em quase toda a base e não disparam o grupo. Os tributos atuais entram como a
   Constituição os cita: ICMS ↔ "art. 155, II", ISS ↔ "art. 156, III", PIS ↔ "art. 239", Cofins
   ↔ "art. 195, I, b", IPI ↔ "art. 153, IV". Também entram as variantes de extinção.
5. **Escolhas medidas no eval de recuperação** (27 perguntas, sem as de abstenção, em CPU no host).
   Cada linha inclui as anteriores:

   | configuração | acerto@1 | acerto@3 | acerto@5 | acerto@10 | MRR |
   |---|---:|---:|---:|---:|---:|
   | `ts_rank_cd` 32 (sem tamanho) | 0,37 | 0,48 | 0,59 | 0,81 | 0,48 |
   | `ts_rank_cd` 34 (÷ tamanho) | 0,37 | 0,59 | 0,78 | 0,85 | 0,52 |
   | ordem por cobertura + sinônimos direcionais | 0,48 | — | — | — | 0,58 |
   | + tributos atuais nos sinônimos, escala 800 | 0,63 | 0,78 | — | 0,93 | 0,72 |
   | **+ Anexo XVII remontado, cronograma da NT citável, fontes do rt-015 ampliadas (final)** | **0,70** | **0,81** | **0,93** | **0,96** | **0,78** |

   Normalizações 35, 40 e 42 ficaram abaixo da 34. Latência final sem reranker: p50 0,82 s, p95
   1,7 s.
6. **Reranker** (`BAAI/bge-reranker-v2-m3`, cross-encoder): atrás de `BUSCA_RERANKER=bge`,
   **desligado**. A condição para ligar por padrão era latência abaixo de ~3 s por consulta, com
   ganho no acerto@3. Nenhuma das medições cumpre essa condição:

   | medição | candidatos | acerto@1 | acerto@3 | acerto@10 | MRR | p50 | p95 |
   |---|---:|---:|---:|---:|---:|---:|---:|
   | final, sem reranker (host) | — | 0,70 | 0,81 | 0,96 | 0,78 | 0,82 s | 1,7 s |
   | eval completo (host) | 10 | 0,41 | 0,81 | 0,96 | 0,62 | 17,5 s | 30,1 s |
   | eval anterior (host, ingestão concorrendo) | 30 | 0,33 | 0,74 | 0,89 | 0,54 | 111 s | 152 s |
   | só o reranker (container) | 10 | — | — | — | — | 13,1 s | 44,9 s |
   | só o reranker (container, concorrendo) | 10 | — | — | — | — | 15,3 s | 60,3 s |

   - Com 10 candidatos, o reranker não ganha acerto@3, e o acerto@1 cai de 0,70 para 0,41: ele
     tira do topo dispositivos curtos do AC 4 (rt-003, rt-018, rt-021) e põe regras longas de NT
     (C17-42) e seções gerais (NT 2026.005 "Leiaute", "Visão Geral" da 2026.010).
   - Configuração da medição: lote único (`predict(batch_size=len(pares))`), entrada limitada a
     512 tokens (`max_length`).
   - Recursos do container (`nproc` e `/proc/meminfo`; a imagem não tem `free`): 12 vCPU, 7,97 GB
     de RAM (6,8 GB disponíveis), 2 GB de swap, torch com 6 threads.
   - Reavaliar se houver GPU ou um reranker menor; o eval já tem a opção `--reranker`.
7. **Perguntas fora do top-10** e o motivo provável de cada uma:

   | pergunta | motivo | o que foi feito | posição final |
   |---|---|---|---:|
   | rt-026 (tributos extintos) | sinônimo faltando: o ADCT diz "art. 155, II", não "ICMS" | sinônimos dos tributos atuais | 1 |
   | rt-009, rt-020 | outro (ordenação): seções longas e expansão genérica venciam | ordem por cobertura e `nao_expandem` | 9 e 3 |
   | Anexo XVII (produtos do IS) | trecho mal quebrado: categoria e código NCM em células separadas | parser junta categoria e códigos | — |
   | rt-015 (NT 2026.010) | outro: cronograma da NT não era citável, e o eval esperava só a seção 1 | trecho `cronograma` por versão; fontes ampliadas | 1 |
   | **rt-014** (DANFE Simplificado Tipo 2, modelos 55/65) | pergunta com dois focos: "DANFE simplificado" casa dezenas de regras da NT 2026.002, e a W16-40 é a 2ª só no canal vetorial | **sem correção na busca**: o modelo deve refinar com `buscar_legislacao` ou `obter_dispositivo` (prompt de sistema) | fora |

   O rt-009 (cClassTrib de monofásicos, 9º) é empurrado pelas linhas da tabela 620xxx. Ele fica
   dentro do top-10 e é atendido por `consultar_tabela`.

8. **Canal vetorial exato** (30/11/2026). A reingestão das leis deixou no índice HNSW 17.029
   vetores de versões substituídas, que a busca nunca usa e que eram cópias dos vetores ativos.
   Numa pergunta do eval, o HNSW devolvia só 4 dos 10 vizinhos certos, e o acerto@1 caiu de 0,70
   para 0,55. Decisões:
   - versões substituídas de lei ficam sem vetor: o pipeline limpa ao substituir, e o cache de
     embeddings guarda os vetores (ADR 0016);
   - o canal vetorial faz busca **exata** sobre o conjunto já filtrado (vigência, tipo, versão
     ativa), numa CTE materializada.

   | estratégia (29 perguntas, ~13 mil vetores) | recall@10 médio | pior pergunta | p50 |
   |---|---:|---:|---:|
   | HNSW, `ef_search` 200 | 0,994 | 0,8 | 95 ms |
   | HNSW, `ef_search` 1000 | 1,000 | 1,0 | 82 ms |
   | **exata sobre o filtrado** | **1,000** | **1,0** | **86 ms** |

   Reavaliar o HNSW se a base crescer muito (Fase 5). Eval depois da mudança: acerto@1 0,66,
   acerto@3 0,79, acerto@10 0,97, MRR 0,75, em 29 perguntas. Das 27 perguntas anteriores, só a
   rt-018 mudou (do 1º para o 2º lugar, pelos vizinhos exatos). As novas: rt-032 em 1º e rt-031 em
   4º.

## Consequências

- Eval de recuperação reproduzível: `python -m chatrt_ingest avaliar-busca [--reranker]` →
  `docs/relatorios/eval-recuperacao.md`. Mudança em sinônimos, pesos ou normalização passa por ele.
- Pesos diferentes por canal ficam para quando o eval estiver validado pelo especialista (backlog).
