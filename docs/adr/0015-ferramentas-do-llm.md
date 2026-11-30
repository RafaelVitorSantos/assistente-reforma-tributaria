# ADR 0015 — Ferramentas do Claude

- **Status:** aceito
- **Data:** 2026-11-29
- **Relacionados:** ADR 0009 (LLMProvider), ADR 0014 (busca), PROMPT.md (`<ferramentas_do_llm>`)

## Decisões

1. **Seis ferramentas** (`api/app/ferramentas/`), com schema JSON estrito (`additionalProperties:
   false`) validado antes da execução (`app.llm.base.executar_ferramenta`). A entrada vem do modelo e
   é tratada como dado não confiável: entrada inválida volta como erro para o modelo corrigir.

   | ferramenta | o que devolve |
   |---|---|
   | `buscar_legislacao(consulta, data_referencia?, tipos?)` | busca híbrida (ADR 0014): até 12 trechos com ID, norma, versão, vigência, link; regra de NT com a situação por modelo × CRT, alertas e precedência |
   | `obter_dispositivo(identificador, artigo_ou_regra, data_referencia?)` | texto exato do dispositivo (e filhos) vigente na data: artigo, regra, seção, cronograma, linha de tabela |
   | `historico_versoes(identificador, artigo_ou_regra?)` | versões do documento e, se pedido, as redações do dispositivo no tempo |
   | `consultar_obrigatoriedade(modelo, crt, condicao?, data_referencia?)` | camada legal (ADR 0006/0011), pela redação vigente na data; `incerta` com as candidatas |
   | `consultar_tabela(tabela, codigo, data_referencia?)` | linha do IT 2025.002 (ADR 0013) vigente na data |
   | `analisar_xml(arquivo_id)` | esqueleto; o validador determinístico é da Fase 3 |

2. **Consulta nova, aprovada pelo especialista:** `consultar_obrigatoriedade` não está na lista do
   PROMPT.md. O prompt de sistema diz quando usá-la.
3. **Rastro de citação:** todo ID de trecho devolvido por uma ferramenta, inclusive os das datas
   candidatas de uma obrigatoriedade incerta, entra em `ContextoFerramentas.recuperados`. A validação
   de citações do chat (próximo passo) só aceita `[[fonte:ID]]` desse conjunto.
4. **Data de referência:** opcional em todas; sem ela, vale a data da conversa.
5. **Referência a dispositivo:** `app/busca/dispositivo.py` converte "art. 1º § 1º II", "regra
   UB12-10", "seção 4.2", "cClassTrib 000001", "cronograma" etc. em `chave_dispositivo`; o eval usa o
   mesmo módulo.
6. **Tamanho:** cada trecho devolvido é cortado em 2.500 caracteres; as 8 linhas de vigência de uma
   regra vão compactadas (só situação, datas, precisão e nota).
7. **Dispositivos superiores com ID próprio** (29/11/2026, após o critério de aceite).
   `buscar_legislacao` e `obter_dispositivo` devolvem, para cada parágrafo, inciso, alínea ou item,
   o caput e os dispositivos acima dele, vigentes na data:
   - os superiores vêm em `dispositivos_superiores`, cada um com ID citável que entra em
     `recuperados`;
   - o trecho filho aponta para eles em `superiores` e deixa de levar o campo `contexto`;
   - no texto citado por uma emenda (`art2.cit.art125.par4`), a hierarquia começa no dispositivo
     citado (art. 125), não no artigo da emenda.

   Motivo: com o caput só no contexto do inciso, o modelo lia "0,1%" no caput do art. 343 e citava
   o inciso II ("compor o Fundo de Compensação…"). O ID era válido, mas o texto não sustentava a
   frase. O prompt passou a dizer: "cite o trecho cujo próprio texto sustenta a afirmação; o
   contexto serve para entender, não para citar".
