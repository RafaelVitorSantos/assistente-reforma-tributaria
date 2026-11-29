# Eval de recuperação (sem LLM)

Gerado por `python -m chatrt_ingest avaliar-busca`. Acerto@k: algum trecho de alguma
fonte esperada (resolvida na data de referência) entre os k primeiros. Latência em CPU,
por consulta, depois do aquecimento do modelo. 27 perguntas (sem as de
abstenção).

| métrica | sem reranker | com reranker |
|---|---:|---:|
| acerto@1 | 0.37 | 0.33 |
| acerto@3 | 0.59 | 0.74 |
| acerto@5 | 0.78 | 0.78 |
| acerto@10 | 0.85 | 0.89 |
| MRR | 0.52 | 0.54 |
| latência p50 (ms) | 828 | 111498 |
| latência p95 (ms) | 2103 | 152147 |

## Por pergunta (sem reranker)

| id | posição | ms | 3 primeiros |
|---|---:|---:|---|
| rt-001 | 5 | 1231 | LC 214/2025 tabela 1 > linha 9; NT 2025.002 regra UB56-20; LC 214/2025 tabela 1 > linha 10 |
| rt-003 | 5 | 2095 | NT 2026.005 4 Regras de Validação; LC 214/2025 tabela 1 > linha 2; NT 2026.005 3 Leiaute da NF-e (Modelo 55 e 65) |
| rt-004 | 3 | 2369 | NT 2026.005 4 Regras de Validação; LC 214/2025 tabela 1 > linha 2; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º |
| rt-005 | 1 | 1096 | NT 2026.005 2.3 Orientação de preenchimento do grupo IBSCBS no forneci; LC 214/2025 tabela 1 > linha 2; NT 2026.007 regra UB12-11 |
| rt-006 | 1 | 772 | LC 214/2025 tabela 1 > linha 1; LC 214/2025 tabela 1 > linha 35; LC 214/2025 tabela 1 > linha 211 |
| rt-007 | 1 | 878 | LC 214/2025 inciso IV; LC 214/2025 tabela 1 > linha 10; LC 214/2025 § 3º |
| rt-008 | 1 | 1015 | LC 214/2025 art. 168; LC 214/2025 art. 171; LC 214/2025 art. 169 |
| rt-009 | — | 1862 | LC 214/2025 tabela 1 > linha 2; IT 2025.002 cClassTrib 620001; LC 214/2025 tabela 1 > linha 4 |
| rt-010 | 1 | 2103 | NT 2026.005 regra W59h-10; NT 2026.005 4 Regras de Validação; NT 2026.005 regra W59h-20 |
| rt-011 | 1 | 648 | NT 2026.008 regra VB01-10; NT 2025.002 regra VB01-10; NT 2025.002 regra W60-10 |
| rt-012 | 1 | 496 | NT 2025.002 regra UB16-10; NT 2025.002 regra UB14-10; NT 2025.002 regra UB66a-10 |
| rt-013 | 2 | 661 | NT 2025.002 regra UB120-10; NT 2025.002 regra 2P12-10; NT 2025.002 regra UB131-10 |
| rt-014 | — | 828 | NT 2026.002 regra W16-30; NT 2026.002 regra B25a-10; NT 2026.002 regra BA01-10 |
| rt-015 | — | 796 | LC 214/2025 tabela 1 > linha 10; NT 2026.010 2 Visão Geral; LC 214/2025 tabela 1 > linha 9 |
| rt-016 | 5 | 742 | NT 2026.006 regra YC05-10; NT 2025.002 regra Q01-20; NT 2025.002 regra S01-20 |
| rt-017 | 1 | 565 | NT 2026.008 regra NB01-30; NT 2026.008 regra NB01-10; NT 2026.008 regra NB01-20 |
| rt-018 | 2 | 877 | LC 214/2025 tabela 1 > linha 10; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso X; LC 214/2025 tabela 1 > linha 9 |
| rt-019 | 8 | 1744 | LC 214/2025 tabela 1 > linha 2; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso III > alínea e; LC 214/2025 tabela 1 > linha 4 |
| rt-020 | — | 2164 | NT 2026.007 regra UB12-11; LC 214/2025 tabela 1 > linha 10; NT 2026.005 2.3 Orientação de preenchimento do grupo IBSCBS no forneci |
| rt-021 | 2 | 1022 | LC 214/2025 tabela 1 > linha 10; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso II; LC 214/2025 tabela 1 > linha 9 |
| rt-022 | 1 | 633 | LC 214/2025 § 5º-A > inciso I > alínea b > item 3; LC 214/2025 tabela 1 > linha 10; LC 214/2025 § 5º-A > inciso I > alínea b |
| rt-023 | 5 | 698 | LC 214/2025 § 2º; LC 214/2025 tabela 1 > linha 10; LC 214/2025 parágrafo único > inciso II |
| rt-024 | 3 | 748 | LC 214/2025 § 3º > inciso II; LC 214/2025 tabela 1 > linha 10; LC 214/2025 art. 125 |
| rt-025 | 2 | 390 | LC 214/2025 art. 34; LC 214/2025 § 1º; LC 214/2025 art. 32 |
| rt-026 | 4 | 415 | LC 214/2025 art. 378; LC 214/2025 § 1º; LC 214/2025 § 7º |
| rt-027 | 9 | 447 | LC 214/2025 art. 424; LC 214/2025 art. 410; LC 214/2025 art. 414 |
| rt-028 | 1 | 1045 | LC 227/2026 inciso II; LC 227/2026 § 7º; LC 227/2026 § 6º |

## Por pergunta (com reranker)

| id | posição | ms | 3 primeiros |
|---|---:|---:|---|
| rt-001 | 1 | 110913 | LC 214/2025 art. 346; NT 2025.002 regra UB56-10; NT 2025.002 regra UB56-20 |
| rt-003 | 3 | 114113 | NT 2026.005 4 Regras de Validação; NT 2026.005 3 Leiaute da NF-e (Modelo 55 e 65); Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º |
| rt-004 | 4 | 123167 | NT 2026.007 regra C17-42; NT 2026.005 4 Regras de Validação; NT 2026.005 3 Leiaute da NF-e (Modelo 55 e 65) |
| rt-005 | 2 | 118127 | NT 2026.005 3 Leiaute da NF-e (Modelo 55 e 65); NT 2026.005 2.3 Orientação de preenchimento do grupo IBSCBS no forneci; NT 2026.007 regra N01-10 |
| rt-006 | 1 | 34072 | LC 214/2025 tabela 1 > linha 1; LC 214/2025 tabela 1 > linha 316; LC 214/2025 tabela 1 > linha 2 |
| rt-007 | 2 | 24717 | LC 227/2026 texto citado > art. 146 > § 3º; LC 214/2025 § 3º; LC 214/2025 art. 103 |
| rt-008 | 1 | 37827 | LC 214/2025 art. 168; LC 214/2025 art. 171; LC 214/2025 art. 169 |
| rt-009 | 10 | 152147 | IT 2025.002 cClassTrib 620001; IT 2025.002 cClassTrib 620002; IT 2025.002 cClassTrib 620006 |
| rt-010 | 3 | 147644 | NT 2026.005 4 Regras de Validação; NT 2026.007 regra C17-42; NT 2026.005 regra W59h-10 |
| rt-011 | 1 | 137175 | NT 2026.008 regra VB01-10; NT 2025.002 regra VB01-10; NT 2025.002 regra W60-10 |
| rt-012 | 1 | 124630 | NT 2025.002 regra UB16-10; NT 2025.002 regra UB12-10; NT 2025.002 regra UB126-10 |
| rt-013 | 7 | 149881 | IT 2025.002 cCredPres 8; IT 2025.002 04 Tabela de Classificação do Crédito Presumido do; NT 2026.005 1 Introdução |
| rt-014 | — | 145995 | NT 2026.002 regra W16-30; NT 2026.002 regra E01-20; NT 2026.002 regra B09-40 |
| rt-015 | — | 187838 | NT 2026.010 2 Visão Geral; NT 2026.010 1 Resumo; IT 2025.002 02 Tabela de Código de Classificação Tributária do IBS e |
| rt-016 | 6 | 165179 | NT 2026.002 regra I08-180; NT 2026.006 regra YC05-10; NT 2026.002 regra LA18-20 |
| rt-017 | 1 | 140402 | NT 2026.008 regra NB01-30; NT 2026.002 regra N12-30; NT 2026.002 regra I08-180 |
| rt-018 | 2 | 76412 | Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 4º; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso X; LC 214/2025 art. 43 |
| rt-019 | 1 | 46961 | Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 4º; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º; LC 214/2025 art. 60 |
| rt-020 | 3 | 125817 | NT 2025.002 regra UB12-10; NT 2026.005 2.3 Orientação de preenchimento do grupo IBSCBS no forneci; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 4º |
| rt-021 | 3 | 111498 | NT 2026.007 regra C17-42; NT 2026.005 3 Leiaute da NF-e (Modelo 55 e 65); Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso II |
| rt-022 | 1 | 32912 | LC 214/2025 § 5º-A; LC 214/2025 § 6º-A; LC 214/2025 art. 72 |
| rt-023 | — | 32283 | LC 214/2025 tabela 1 > linha 8; LC 214/2025 tabela 1 > linha 7; LC 214/2025 art. 237 |
| rt-024 | 1 | 24352 | LC 214/2025 art. 125; LC 227/2026 texto citado > art. 214 > § 3º; LC 214/2025 § 3º |
| rt-025 | 2 | 21776 | LC 214/2025 § 1º; LC 214/2025 art. 31; LC 214/2025 art. 471-D |
| rt-026 | 2 | 95710 | NT 2026.010 2 Visão Geral; EC 132/2023 texto citado > art. 129; LC 214/2025 § 1º |
| rt-027 | 2 | 15360 | LC 214/2025 art. 410; LC 214/2025 art. 409; LC 214/2025 art. 432 |
| rt-028 | 2 | 76961 | LC 227/2026 § 5º; LC 227/2026 inciso II; LC 227/2026 art. 52 |
