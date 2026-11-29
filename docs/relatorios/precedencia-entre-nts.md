# Precedência entre NTs para o mesmo código de regra

Gerado por `python -m chatrt_ingest precedencia-nt` (ADR 0012). Prevalece a NT que **tratou** a regra por último (versão em que a criou ou alterou). A anterior é encerrada na data de produção da que prevalece, por CRT x modelo. Remoção por outra NT encerra a vigência; regra removida que nunca teve data vira `sem_efeitos`.

| código | prevalece |
|---|---|
| B25-80 | NT 2026.008 v1.01 |
| B25-90 | NT 2026.007 v1.11 |
| B25b-20 | NT 2026.002 v1.11 |
| VB01-10 | NT 2026.008 v1.01 |
| VB01-20 | NT 2026.008 v1.01 |
| VC02-04 | NT 2026.002 v1.11 |
| VC02-40 | NT 2025.002 v1.53 |

## Linhas de regra_vigencia alteradas pela precedência (11)

| código | linha | CRT | modelo | situação atual | vigência | motivo |
|---|---|---:|---:|---|---|---|
| B25-80 | NT 2025.002 v1.53 | 3 | 55 | definida | 2026-10-05 até 2026-11-16 | prevalece NT 2026.008 v1.01 (trata a regra desde 2026-10-30) a partir de 2026-11-16 |
| B25-90 | NT 2025.002 v1.53 | 3 | 55 | definida | 2025-11-17 até 2026-11-16 | prevalece NT 2026.007 v1.11 (trata a regra desde 2026-10-01) a partir de 2026-11-16 |
| B25-90 | NT 2025.002 v1.53 | 3 | 65 | definida | 2025-11-17 até 2026-11-16 | prevalece NT 2026.007 v1.11 (trata a regra desde 2026-10-01) a partir de 2026-11-16 |
| UB16-10 | NT 2025.002 v1.53 | 1 | 55 | sem_efeitos | — | removida por NT 2026.008 (histórico v1.00), produção 2026-11-16; era implementacao_futura: não produziu efeitos |
| UB16-10 | NT 2025.002 v1.53 | 2 | 55 | sem_efeitos | — | removida por NT 2026.008 (histórico v1.00), produção 2026-11-16; era implementacao_futura: não produziu efeitos |
| UB16-10 | NT 2025.002 v1.53 | 3 | 55 | sem_efeitos | — | removida por NT 2026.008 (histórico v1.00), produção 2026-11-16; era implementacao_futura: não produziu efeitos |
| UB16-10 | NT 2025.002 v1.53 | 1 | 65 | sem_efeitos | — | removida por NT 2026.008 (histórico v1.00), produção 2026-11-16; era implementacao_futura: não produziu efeitos |
| UB16-10 | NT 2025.002 v1.53 | 2 | 65 | sem_efeitos | — | removida por NT 2026.008 (histórico v1.00), produção 2026-11-16; era implementacao_futura: não produziu efeitos |
| UB16-10 | NT 2025.002 v1.53 | 3 | 65 | sem_efeitos | — | removida por NT 2026.008 (histórico v1.00), produção 2026-11-16; era implementacao_futura: não produziu efeitos |
| VC02-04 | NT 2025.002 v1.53 | 3 | 65 | definida | 2025-11-10 até 2026-10-05 | prevalece NT 2026.002 v1.11 (trata a regra desde 2026-08-04) a partir de 2026-10-05 |
| VC02-40 | NT 2026.002 v1.11 | 3 | 55 | sem_efeitos | — | prevalece NT 2025.002 v1.53 (trata a regra desde 2026-10-30) a partir de 2026-11-16; produção prevista 2026-12-14: não produziu efeitos |
