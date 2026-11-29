# Cobertura dos parsers

Gerado por `python -m chatrt_ingest cobertura`. Cada linha compara o que o parser extraiu com uma contagem independente feita na própria fonte (ver o docstring de `chatrt_ingest/cobertura.py`). A contagem independente é aproximada: serve para achar perdas, não é verdade absoluta.

## Leis (Planalto)

| norma | artigos no HTML | extraídos (próprios + citados) | no HTML e não extraídos | dispositivos | avisos do parser |
|---|---:|---:|---|---:|---:|
| EC 132/2023 | 68 | 68 | nenhum | 486 | 0 |
| LC 227/2026 | 209 | 209 | nenhum | 2132 | 0 |
| LC 214/2025 | 580 | 580 | nenhum | 5888 | 2 |

## Notas Técnicas (versão ativa)

| NT | linhas de regra no PDF | extraídas | no PDF e não extraídas | extraídas a mais | modelo: coluna / derivado / sem | leiaute (com XPath) | seções |
|---|---:|---:|---|---|---|---|---:|
| NT 2025.002 v1.53 | 295 | 306 | nenhuma | nenhuma | 273 / 29 / 4 | 224 (218) | 0 |
| NT 2026.002 v1.11 | 89 | 89 | nenhuma | nenhuma | 89 / 0 / 0 | 0 (0) | 0 |
| NT 2026.005 v1.00 | 4 | 4 | nenhuma | nenhuma | 4 / 0 / 0 | 12 (2) | 13 |
| NT 2026.006 v1.01 | 7 | 7 | nenhuma | nenhuma | 4 / 3 / 0 | 7 (7) | 0 |
| NT 2026.007 v1.11 | 36 | 36 | nenhuma | nenhuma | 36 / 0 / 0 | 2 (2) | 0 |
| NT 2026.008 v1.01 | 10 | 10 | nenhuma | nenhuma | 10 / 0 / 0 | 7 (4) | 0 |
| NT 2026.010 v1.00 | 0 | 0 | nenhuma | nenhuma | 0 / 0 / 0 | 0 (0) | 10 |

Situação das linhas de `regra_vigencia` (8 por regra):

| NT | definida | implementação futura | não aplicável | incerta | sem efeitos |
|---|---:|---:|---:|---:|---:|
| NT 2025.002 | 304 | 1194 | 832 | 112 | 6 |
| NT 2026.002 | 539 | 12 | 88 | 72 | 1 |
| NT 2026.005 | 24 | 8 | 0 | 0 | 0 |
| NT 2026.006 | 56 | 0 | 0 | 0 | 0 |
| NT 2026.007 | 164 | 0 | 100 | 24 | 0 |
| NT 2026.008 | 40 | 20 | 20 | 0 | 0 |
| NT 2026.010 | 0 | 0 | 0 | 0 | 0 |

## Atos Conjuntos

| ato | linhas com rótulo no PDF | dispositivos extraídos | nova redação (NR) |
|---|---:|---:|---:|
| Ato Conjunto RFB/CGIBS 4/2026 | 47 | 47 | 0 |
| Ato Conjunto RFB/CGIBS 7/2026 | 37 | 37 | 34 |
