# Eval de recuperação (sem LLM)

Gerado por `python -m chatrt_ingest avaliar-busca`. Acerto@k: algum trecho de alguma
fonte esperada (resolvida na data de referência) entre os k primeiros. Latência em CPU,
por consulta, depois do aquecimento do modelo. 29 perguntas (sem as de
abstenção).

| métrica | sem reranker |
|---|---:|
| acerto@1 | 0.66 |
| acerto@3 | 0.76 |
| acerto@5 | 0.90 |
| acerto@10 | 0.97 |
| MRR | 0.74 |
| latência p50 (ms) | 741 |
| latência p95 (ms) | 1664 |

## Por pergunta (sem reranker)

| id | posição | ms | 3 primeiros |
|---|---:|---:|---|
| rt-001 | 1 | 580 | LC 214/2025 art. 346; Decreto 12.955/2026 parágrafo único > inciso I; Decreto 12.955/2026 inciso I |
| rt-003 | 1 | 814 | Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º > inciso I; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º > inciso II; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso I |
| rt-004 | 3 | 782 | Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso I; NT 2026.005 4 Regras de Validação; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º |
| rt-005 | 1 | 723 | NT 2026.005 2.3 Orientação de preenchimento do grupo IBSCBS no forneci; NT 2026.007 regra N01-10; NT 2025.002 regra UB12-10 |
| rt-006 | 1 | 391 | LC 214/2025 tabela 1 > linha 1; LC 214/2025 tabela 1 > linha 35; LC 214/2025 tabela 1 > linha 211 |
| rt-007 | 10 | 428 | LC 214/2025 inciso III; LC 214/2025 inciso II; LC 214/2025 inciso I |
| rt-008 | 1 | 487 | LC 214/2025 § 5º > inciso II > alínea a; LC 214/2025 § 5º > inciso II > alínea b; LC 214/2025 § 5º > inciso II |
| rt-009 | 9 | 922 | IT 2025.002 cClassTrib 620001; IT 2025.002 cClassTrib 620006; IT 2025.002 cClassTrib 620002 |
| rt-010 | 1 | 1383 | NT 2026.005 regra W59h-10; NT 2026.005 4 Regras de Validação; NT 2026.005 regra W59h-20 |
| rt-011 | 1 | 644 | NT 2025.002 regra VB01-10; NT 2026.008 regra VB01-10; NT 2026.002 regra I17b-10 |
| rt-012 | 1 | 515 | NT 2025.002 regra UB16-10; NT 2025.002 regra UB14-10; NT 2025.002 regra UB70-10 |
| rt-013 | 1 | 507 | NT 2025.002 regra 2P12-10; NT 2025.002 regra UB120-10; NT 2025.002 regra UB131-10 |
| rt-014 | — | 765 | NT 2026.002 regra W16-30; NT 2026.002 regra E01-20; NT 2026.002 regra C18-10 |
| rt-015 | 1 | 741 | NT 2026.010 1 Resumo; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso III > alínea b; NT 2026.010 2 Visão Geral |
| rt-016 | 4 | 604 | NT 2026.006 histórico de alterações / cronograma; NT 2026.006 regra YC04-20; NT 2026.006 regra YC05-10 |
| rt-017 | 1 | 521 | NT 2026.008 regra NB01-30; NT 2026.008 histórico de alterações / cronograma; NT 2026.002 regra N12-30 |
| rt-018 | 2 | 744 | LC 214/2025 § 2º; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso X; LC 214/2025 § 9º > inciso II |
| rt-019 | 2 | 1664 | Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso III > alínea e; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 4º; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º > inciso II |
| rt-020 | 4 | 2257 | LC 214/2025 § 6º-A > inciso I > alínea b; LC 214/2025 § 6º-A > inciso I > alínea a; LC 227/2026 texto citado > art. 26 > § 6º-A > inciso I > alínea a |
| rt-021 | 1 | 1392 | Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso II; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º > inciso II; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º > inciso I |
| rt-022 | 1 | 749 | LC 214/2025 § 5º-A > inciso I > alínea b; LC 214/2025 § 5º; LC 214/2025 § 6º |
| rt-023 | 4 | 903 | LC 214/2025 parágrafo único > inciso II; LC 214/2025 parágrafo único; LC 214/2025 parágrafo único > inciso I |
| rt-024 | 1 | 904 | LC 214/2025 art. 125; LC 214/2025 § 3º > inciso I; LC 214/2025 parágrafo único |
| rt-025 | 1 | 610 | LC 214/2025 § 1º > inciso I; LC 214/2025 § 1º; LC 214/2025 inciso I |
| rt-026 | 1 | 1929 | EC 132/2023 texto citado > art. 126 > inciso II; EC 132/2023 texto citado > art. 130 > § 3º > inciso II; LC 214/2025 § 3º > inciso III |
| rt-027 | 1 | 350 | LC 214/2025 § 1º > inciso I; LC 214/2025 § 1º > inciso VI; LC 214/2025 § 1º > inciso II |
| rt-028 | 1 | 828 | LC 227/2026 inciso II; LC 227/2026 inciso I > alínea b; LC 214/2025 inciso III |
| rt-031 | 4 | 402 | NT 2026.008 histórico de alterações / cronograma; NT 2026.002 regra I08-180; NT 2026.008 regra I11c-20 |
| rt-032 | 1 | 350 | LC 227/2026 ementa; LC 227/2026 estrutura; LC 227/2026 inciso II |
