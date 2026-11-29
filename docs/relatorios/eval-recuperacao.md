# Eval de recuperação (sem LLM)

Gerado por `python -m chatrt_ingest avaliar-busca`. Acerto@k: algum trecho de alguma
fonte esperada (resolvida na data de referência) entre os k primeiros. Latência em CPU,
por consulta, depois do aquecimento do modelo. 27 perguntas (sem as de
abstenção).

| métrica | sem reranker |
|---|---:|
| acerto@1 | 0.70 |
| acerto@3 | 0.81 |
| acerto@5 | 0.93 |
| acerto@10 | 0.96 |
| MRR | 0.78 |
| latência p50 (ms) | 876 |
| latência p95 (ms) | 1836 |

## Por pergunta (sem reranker)

| id | posição | ms | 3 primeiros |
|---|---:|---:|---|
| rt-001 | 1 | 905 | LC 214/2025 art. 346; LC 214/2025 § 3º > inciso II; EC 132/2023 texto citado > art. 125 > § 4º |
| rt-003 | 1 | 916 | Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º > inciso I; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º > inciso II; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso I |
| rt-004 | 3 | 971 | Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso I; NT 2026.005 4 Regras de Validação; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º |
| rt-005 | 1 | 851 | NT 2026.005 2.3 Orientação de preenchimento do grupo IBSCBS no forneci; NT 2026.007 regra N01-10; NT 2025.002 regra UB12-10 |
| rt-006 | 1 | 1376 | LC 214/2025 tabela 1 > linha 1; LC 214/2025 tabela 1 > linha 35; LC 214/2025 tabela 1 > linha 211 |
| rt-007 | 4 | 1444 | LC 214/2025 inciso III; LC 214/2025 inciso II; LC 214/2025 parágrafo único |
| rt-008 | 1 | 1012 | LC 214/2025 § 5º > inciso II > alínea a; LC 214/2025 § 5º > inciso II > alínea b; LC 214/2025 § 5º > inciso II |
| rt-009 | 9 | 1503 | IT 2025.002 cClassTrib 620001; IT 2025.002 cClassTrib 620006; IT 2025.002 cClassTrib 620002 |
| rt-010 | 1 | 1292 | NT 2026.005 regra W59h-10; NT 2026.005 4 Regras de Validação; NT 2026.005 regra W59h-20 |
| rt-011 | 1 | 794 | NT 2025.002 regra VB01-10; NT 2026.008 regra VB01-10; NT 2026.002 regra I17b-10 |
| rt-012 | 1 | 732 | NT 2025.002 regra UB16-10; NT 2025.002 regra UB14-10; NT 2025.002 regra UB70-10 |
| rt-013 | 1 | 715 | NT 2025.002 regra 2P12-10; NT 2025.002 regra UB120-10; NT 2025.002 regra UB131-10 |
| rt-014 | — | 913 | NT 2026.002 regra W16-30; NT 2026.002 regra E01-20; NT 2026.002 regra C18-10 |
| rt-015 | 1 | 854 | NT 2026.010 1 Resumo; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso III > alínea b; NT 2026.010 2 Visão Geral |
| rt-016 | 4 | 876 | NT 2026.006 histórico de alterações / cronograma; NT 2026.006 regra YC04-20; NT 2026.006 regra YC05-10 |
| rt-017 | 1 | 492 | NT 2026.008 regra NB01-30; NT 2026.008 histórico de alterações / cronograma; NT 2026.002 regra N12-30 |
| rt-018 | 1 | 748 | Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso X; LC 214/2025 § 2º; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso II |
| rt-019 | 2 | 1877 | Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso III > alínea e; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 4º; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º > inciso II |
| rt-020 | 3 | 1877 | LC 214/2025 § 6º-A > inciso I > alínea b; LC 214/2025 § 6º-A > inciso I > alínea a; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 4º |
| rt-021 | 1 | 809 | Ato Conjunto RFB/CGIBS 4/2026 art. 1º > inciso II; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º > inciso II; Ato Conjunto RFB/CGIBS 4/2026 art. 1º > § 1º > inciso I |
| rt-022 | 1 | 591 | LC 214/2025 § 5º-A > inciso I > alínea b; LC 214/2025 § 5º; LC 214/2025 § 6º |
| rt-023 | 4 | 798 | LC 214/2025 parágrafo único > inciso II; LC 214/2025 parágrafo único; LC 214/2025 parágrafo único > inciso I |
| rt-024 | 1 | 746 | LC 214/2025 art. 125; LC 214/2025 § 3º > inciso I; LC 214/2025 parágrafo único |
| rt-025 | 1 | 554 | LC 214/2025 § 1º; LC 214/2025 § 1º > inciso I; LC 214/2025 § 1º > inciso II |
| rt-026 | 1 | 1836 | EC 132/2023 texto citado > art. 126 > inciso II; EC 132/2023 texto citado > art. 130 > § 3º > inciso II; LC 214/2025 § 3º > inciso III |
| rt-027 | 1 | 410 | LC 214/2025 § 1º > inciso I; LC 214/2025 § 1º > inciso VI; LC 214/2025 § 1º > inciso II |
| rt-028 | 1 | 1075 | LC 227/2026 inciso II; LC 227/2026 inciso I > alínea b; LC 214/2025 inciso III |
