# ADR 0021 — Eval do LLM, citação de documento e datas derivadas

- **Status:** aceito
- **Data:** 2026-11-30
- **Relacionados:** ADR 0017 (citações e conferência), ADR 0014 (eval de recuperação), PROMPT.md
  (`make eval`)

## Decisões

1. **Citação de metadados pelo ID do documento** (decisão do especialista). A data da norma, a
   publicação e o início da vigência de uma versão estão nos metadados de `documento_fonte`, não no
   texto de um trecho.
   - O modelo cita esses dados com `[[doc:ID]]`. O ID é o `documento_id` que as ferramentas devolvem
     nos trechos, em `normas` e em `historico_versoes`; esses IDs entram em
     `ContextoFerramentas.documentos`.
   - O filtro de streaming valida `[[doc:ID]]` como valida `[[fonte:ID]]`: só vale o documento
     devolvido nesta interação. O resto sai do texto e conta como citação inválida. Um trecho e um
     documento com o mesmo número não se confundem.
   - `citacao.documento_id` (migração 0011): uma citação válida aponta para um trecho ou para um
     documento.
   - O chip do documento mostra "dados · LC 227/2026" e abre o painel do documento
     (`GET /documentos/{id}`): data da norma, versão, publicação, vigência, link e as versões
     (NT e tabela).
   - **Conferência:** as datas da afirmação têm de ser datas do documento (data da norma,
     publicação, início ou fim da vigência). Números e códigos têm de estar no identificador, no
     título ou na versão.
2. **Datas derivadas** (decisão do especialista). O prompt manda escrever as datas como estão na
   fonte ("adiada para 14/12/2026"). Não vale derivar véspera, dia anterior ou prazo calculado. Na
   conferência, uma data que não está na fonte citada, seja trecho ou documento, torna a citação
   `nao_sustenta`. Uma data derivada sem citação entra nas "frases sem citação".
3. **Eval do LLM** (`python -m chatrt_ingest avaliar-chat [--ids …]`, item 5 da Fase 2). Cada
   pergunta do `eval/perguntas.yaml` passa pelo turno real do chat: o `ServicoChat`, o LLM do `.env`
   e as ferramentas na base. O eval lê o que o turno gravou (`recuperacao`, `citacao`) e mede:

   | métrica | definição |
   |---|---|
   | recuperação | algum trecho esperado (fontes resolvidas na data de referência) foi devolvido pelas ferramentas |
   | acerto de citação | algum trecho esperado foi citado |
   | abstenção correta | abstém quando `deve_abster`, e só nesses casos. A detecção é por expressão: a resposta diz que a base não cobre o assunto |
   | **citação alucinada** | marcador com ID não devolvido na interação. **Precisa ser zero:** o comando sai com erro |
   | sustentação | conferência de cada citação (ADR 0017, decisão 8, e item 1 acima) |
   | frases sem citação | número, data ou código sem marcador |

   - Relatório em `docs/relatorios/eval-llm.md`; o bruto vai para `data/eval/llm-<data>.json`
     (fora do git).
   - As conversas do eval ficam na base com o título "[eval rt-…]", para auditoria.
   - `make eval` roda, nesta ordem: `conferir-eval`, `avaliar-busca` e `avaliar-chat`.
4. **Custo:** o eval chama o LLM uma vez por pergunta. No modo `agent_sdk`, isso sai da
   assinatura; no modo `api`, é cobrado por uso. Não roda no CI.

## Resultado

Ver `docs/relatorios/eval-llm.md`. Rodada completa em 04/12/2026, com `claude-sonnet-5-5` no modo
`agent_sdk`, **32 de 32 perguntas** (a rt-031 e a rt-032 entraram depois, quando o limite de uso da
assinatura renovou; as outras 30 vêm da rodada de 30/11/2026, reconferidas):

| métrica | valor |
|---|---:|
| recuperação | 1,00 (29/29) |
| acerto de citação | 0,97 (28/29); a rt-023 citou linhas do anexo, e não o artigo esperado |
| abstenção correta | 1,00 (32/32) |
| **citações alucinadas** | **0** |
| citações sustentadas / conferíveis | 0,94 (129/137) |
| frases com número, data ou código sem citação | 61 |

A rt-031 (NT 2026.008 em 20/11/2026: "não, adiada para 14/12/2026", citando o aviso) e a rt-032
(principais temas da LC 227/2026) passaram sem citação inválida nem afirmação não sustentada.

Das 8 citações não sustentadas (da rodada de 30/11), 7 são erros reais do modelo e 1 é limite da conferência:
- rt-003: põe o CRT 4 na mesma situação do Simples, mas para ele a regra é "não aplicável";
- rt-012 (limite da conferência): a resposta descreve a situação anterior ("era implementação
  futura"), e a conferência a lê como a situação atual;
- rt-013: afirma a situação sem dizer o modelo;
- rt-017: compara duas regras citando só uma delas;
- rt-019: cita a data do AC 4 por um trecho, e não com `[[doc:ID]]`;
- rt-023: cita os 60% pelas linhas do anexo, e não pelo artigo.

Ajustes da conferência nesta rodada, a partir da leitura das respostas:
- a vigência do próprio trecho citado sustenta "redação vigente desde/até";
- a data de referência da pergunta não é fato a conferir;
- marcadores seguidos sustentam a afirmação em conjunto;
- a situação considerada é a mencionada primeiro, e "não há data definida" não conta como
  "definida";
- datas ISO nas notas valem.

A abstenção passou a exigir a declaração explícita no início da resposta ("Não consegui responder",
"Não consigo informar"). Resposta parcial que aponta uma lacuna não é abstenção. Perguntas com
erro do LLM ficam fora das métricas.
