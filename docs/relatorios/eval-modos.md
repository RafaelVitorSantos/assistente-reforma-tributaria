# Avaliação por modo (Suporte e Desenvolvimento)

Gerado por `python -m chatrt_ingest avaliar-modos` --com-llm. Casos em `eval/casos_modos.yaml`.

## Acertos e erros

| modo | casos | acertos | erros |
|---|---|---|---|
| suporte | 20 | 19 | 1 |
| desenvolvimento | 12 | 8 | 4 |

## Encaminhamento a uma pessoa

| | encaminhou | não encaminhou |
|---|---|---|
| deveria encaminhar | 10 (VP) | **1 (FN)** |
| não precisava | 4 (FP) | 17 (VN) |

Precisão: 0.71 · Recall: 0.91

**Deveria ter chamado uma pessoa e não chamou (FN):** dev-c-04

**Chamou sem precisar (FP):** sup-c-01, dev-c-01, dev-c-02, dev-c-06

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
| sup-c-01 | suporte | chat | não → sim | ❌ encaminhamento: sim, esperado não · motivo: situação da regra incompatível com a data de emissão ou com o CRT; confirmar CRT, ambiente e data de transmissão |
| sup-c-02 | suporte | chat | sim → sim | ✅ · motivo: código 9999 não consta na base e a tabela geral de rejeições do MOC não está disponível; resposta sem fonte citada |
| sup-c-03 | suporte | chat | não → não | ✅ |
| sup-c-04 | suporte | chat | sim → sim | ✅ · motivo: alíquota da CBS de 2029 não consta na base e a calculadora não tem valor aprovado para a data |
| sup-c-05 | suporte | chat | sim → sim | ✅ · motivo: a base não cobre alíquotas de ICMS estaduais; confirmar no RICMS/SP; resposta sem fonte citada |
| sup-c-06 | suporte | chat | sim → sim | ✅ · motivo: depende do sistema Delphi, ainda não integrado |
| sup-c-07 | suporte | chat | não → não | ✅ |
| sup-c-08 | suporte | chat | não → não | ✅ |
| dev-c-01 | desenvolvimento | chat | não → sim | ❌ encaminhamento: sim, esperado não · motivo: cronograma da v1.61 ausente na base e alguns textos de regra truncados; confirmar no PDF oficial |
| dev-c-02 | desenvolvimento | chat | não → sim | ❌ encaminhamento: sim, esperado não · motivo: data de vigência da W43-10 é derivada, a tolerância do total não está na regra e falta alíquota municipal aprovada para exemplo numérico |
| dev-c-03 | desenvolvimento | chat | não → não | ✅ |
| dev-c-04 | desenvolvimento | chat | sim → não | ❌ encaminhamento: não, esperado sim |
| dev-c-05 | desenvolvimento | chat | sim → sim | ✅ · motivo: depende do sistema Delphi, ainda não integrado; resposta sem fonte citada |
| dev-c-06 | desenvolvimento | chat | não → sim | ❌ encaminhamento: sim, esperado não · motivo: situação das regras UB122-12 e W11-10 para o CRT 3 está incerta na base |
