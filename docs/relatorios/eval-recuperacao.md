# Eval de recuperação (sem LLM)

Gerado por `python -m chatrt_ingest avaliar-busca`. Acerto@k: algum trecho de alguma
fonte esperada (resolvida na data de referência) entre os k primeiros. Latência em CPU,
por consulta, depois do aquecimento do modelo. 34 perguntas (sem as de
abstenção).

| métrica | sem reranker |
|---|---:|
| acerto@1 | 0.53 |
| acerto@3 | 0.71 |
| acerto@5 | 0.85 |
| acerto@10 | 0.94 |
| MRR | 0.65 |
| latência p50 (ms) | 2860 |
| latência p95 (ms) | 35285 |

## Por pergunta (sem reranker)

| id | posição | ms | 3 primeiros |
|---|---:|---:|---|
| rt-001 | 4 | 3048 | Decreto 12.955/2026 parágrafo único > inciso I; Decreto 12.955/2026 inciso I; Decreto 12.955/2026 parágrafo único |
| rt-003 | 1 | 4969 | Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º > inciso II; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º > inciso I; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso I |
| rt-004 | 3 | 5602 | Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso I; NT 2026.005 4 Regras de Validação; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º |
| rt-005 | 1 | 11495 | NT 2026.005 2.3 Orientação de preenchimento do grupo IBSCBS no forneci; NT 2026.007 regra N01-10; NT 2026.007 regra I08-191 |
| rt-006 | 1 | 377 | LC 214/2025 tabela 1 > linha 1; LC 214/2025 tabela 1 > linha 316; LC 214/2025 tabela 1 > linha 35 |
| rt-007 | 4 | 469 | LC 214/2025 inciso III; LC 214/2025 inciso II; LC 214/2025 parágrafo único |
| rt-008 | 1 | 2061 | LC 214/2025 § 5º > inciso II > alínea a; LC 214/2025 § 1º > inciso II; LC 214/2025 § 5º > inciso II > alínea b |
| rt-009 | 8 | 5071 | IT 2025.002 cClassTrib 620001; IT 2025.002 cClassTrib 620006; IT 2025.002 cClassTrib 620002 |
| rt-010 | 1 | 8790 | NT 2026.005 regra W59h-10; NT 2026.005 4 Regras de Validação; NT 2026.005 regra W59h-20 |
| rt-011 | 1 | 1111 | NT 2025.002 regra VB01-10; NT 2026.008 regra VB01-10; NT 2026.002 regra I17b-10 |
| rt-012 | 1 | 727 | NT 2025.002 regra UB16-10; NT 2025.002 regra UB14-10; NT 2025.002 regra UB70-10 |
| rt-013 | 1 | 624 | NT 2025.002 regra 2P12-10; NT 2025.002 regra UB120-10; NT 2025.002 regra UB131-10 |
| rt-014 | — | 3847 | NT 2026.002 regra W16-30; NT 2026.002 regra E01-20; NT 2026.002 regra C18-10 |
| rt-015 | 1 | 3367 | NT 2026.010 1 Resumo; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso III > alínea b; NT 2026.010 2 Visão Geral |
| rt-016 | 3 | 3057 | NT 2026.006 histórico de alterações / cronograma; NT 2026.006 regra YC04-20; NT 2026.006 regra YC03-10 |
| rt-017 | 1 | 639 | NT 2026.008 regra NB01-30; NT 2026.008 histórico de alterações / cronograma; NT 2026.002 regra N12-30 |
| rt-018 | 2 | 1382 | LC 214/2025 § 2º; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso X; LC 214/2025 § 9º > inciso II |
| rt-019 | 2 | 23382 | Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso III > alínea e; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 4º; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º > inciso II |
| rt-020 | 8 | 35285 | NT 2026.005 2.3 Orientação de preenchimento do grupo IBSCBS no forneci; LC 214/2025 § 3º > inciso II; NT 2026.005 3 Leiaute da NF-e (Modelo 55 e 65) |
| rt-021 | 1 | 2672 | Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso II; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º > inciso I; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º > inciso II |
| rt-022 | 1 | 2599 | LC 214/2025 § 5º-A > inciso I > alínea b; LC 214/2025 § 5º; LC 214/2025 § 6º |
| rt-023 | 4 | 2378 | LC 214/2025 parágrafo único; LC 214/2025 parágrafo único > inciso II; LC 214/2025 parágrafo único > inciso I |
| rt-024 | 1 | 2602 | LC 214/2025 art. 125; LC 214/2025 § 3º > inciso I; LC 214/2025 parágrafo único |
| rt-025 | 1 | 1758 | LC 214/2025 § 1º > inciso I; LC 214/2025 § 1º; LC 214/2025 inciso I |
| rt-026 | 1 | 41802 | EC 132/2023 texto citado > art. 126 > inciso II; EC 132/2023 texto citado > art. 129; EC 132/2023 texto citado > art. 130 > § 3º > inciso II |
| rt-027 | 1 | 1688 | LC 214/2025 § 1º > inciso I; LC 214/2025 § 1º > inciso VI; LC 214/2025 § 1º > inciso III |
| rt-028 | 1 | 4850 | LC 227/2026 inciso II; LC 214/2025 inciso III; LC 214/2025 inciso IV |
| rt-031 | 2 | 1622 | NT 2026.008 histórico de alterações / cronograma; Aviso Portal DF-e 3022 Aviso de 12/11/2026; NT 2026.002 regra I08-180 |
| rt-032 | 1 | 1760 | LC 227/2026 ementa; LC 227/2026 estrutura; LC 214/2025 inciso I |
| rt-033 | 7 | 33213 | LC 227/2026 texto citado > art. 233 > § 10 > inciso V; LC 214/2025 § 10 > inciso II; LC 227/2026 texto citado > art. 233 > § 10 > inciso II |
| rt-034 | 5 | 33246 | LC 214/2025 § 4º > inciso I; LC 227/2026 texto citado > art. 233 > § 10 > inciso III; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso III > alínea e |
| rt-035 | 4 | 28899 | LC 214/2025 § 1º > inciso II > alínea b; LC 214/2025 § 1º > inciso II > alínea c; LC 214/2025 § 1º > inciso II |
| rt-036 | — | 39770 | LC 227/2026 texto citado > art. 233 > § 10 > inciso II; LC 214/2025 § 10 > inciso II; LC 227/2026 texto citado > art. 233 > § 10 > inciso III |
| rt-037 | 3 | 2112 | LC 227/2026 texto citado > art. 362 > § 1º > inciso I > alínea b; LC 214/2025 § 1º > inciso I > alínea b; LC 214/2025 parágrafo único |
