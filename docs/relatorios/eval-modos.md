# Avaliação por modo (Suporte e Desenvolvimento)

Gerado por `python -m chatrt_ingest avaliar-modos`. Casos em `eval/casos_modos.yaml`.

> Só os casos de **ferramenta** (sem LLM). Os 14 casos de **chat** não rodaram: exigem o LLM real (`--com-llm`, usa a credencial do `.env` e custa).

## Acertos e erros

| modo | casos | acertos | erros |
|---|---|---|---|
| suporte | 12 | 12 | 0 |
| desenvolvimento | 6 | 6 | 0 |

## Encaminhamento a uma pessoa

| | encaminhou | não encaminhou |
|---|---|---|
| deveria encaminhar | 5 (VP) | **0 (FN)** |
| não precisava | 0 (FP) | 13 (VN) |

Precisão: 1.0 · Recall: 1.0

**Deveria ter chamado uma pessoa e não chamou (FN):** nenhum

**Chamou sem precisar (FP):** nenhum

## Casos

| id | modo | tipo | encaminhar (esperado → obtido) | resultado |
|---|---|---|---|---|
| sup-f-01 | suporte | ferramenta | não → não | ✅ |
| sup-f-02 | suporte | ferramenta | não → não | ✅ |
| sup-f-03 | suporte | ferramenta | sim → sim | ✅ |
| sup-f-04 | suporte | ferramenta | não → não | ✅ |
| sup-f-05 | suporte | ferramenta | sim → sim | ✅ |
| sup-f-06 | suporte | ferramenta | não → não | ✅ |
| sup-f-07 | suporte | ferramenta | não → não | ✅ |
| sup-f-08 | suporte | ferramenta | não → não | ✅ |
| sup-f-09 | suporte | ferramenta | não → não | ✅ |
| sup-f-10 | suporte | ferramenta | não → não | ✅ |
| sup-f-11 | suporte | ferramenta | não → não | ✅ |
| sup-f-12 | suporte | ferramenta | sim → sim | ✅ |
| dev-f-01 | desenvolvimento | ferramenta | não → não | ✅ |
| dev-f-02 | desenvolvimento | ferramenta | não → não | ✅ |
| dev-f-03 | desenvolvimento | ferramenta | sim → sim | ✅ |
| dev-f-04 | desenvolvimento | ferramenta | sim → sim | ✅ |
| dev-f-05 | desenvolvimento | ferramenta | não → não | ✅ |
| dev-f-06 | desenvolvimento | ferramenta | não → não | ✅ |
