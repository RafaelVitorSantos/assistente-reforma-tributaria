# eval — avaliação do assistente

`perguntas.yaml` é o conjunto-ouro. Cada item:

| campo                | tipo        | descrição                                                                 |
|----------------------|-------------|---------------------------------------------------------------------------|
| `id`                 | str         | identificador estável (`rt-001`)                                          |
| `pergunta`           | str         | texto como o usuário perguntaria                                          |
| `data_referencia`    | date        | data da legislação a considerar                                           |
| `resposta_esperada`  | str         | resumo do que a resposta correta diz                                      |
| `fontes_esperadas`   | list[str]   | dispositivos esperados: `"LC 214/2025 art. 343"`, `"NT 2025.002 regra UB12-10"` |
| `deve_abster`        | bool        | `true` quando a base não cobre o assunto                                  |
| `validado`           | bool        | `true` só depois da revisão do especialista fiscal                        |
| `interpretacao`      | str (opcional) | por que a pergunta depende de interpretação jurídica (destaque na revisão) |

Métricas do `make eval` (item 5 da Fase 2, ADR 0021):

- **recuperação@k**: a fonte esperada aparece entre os k trechos recuperados?
- **acerto de citação**: as citações da resposta apontam para as fontes esperadas?
- **abstenção correta**: abstém quando `deve_abster`, e só nesses casos.
- **citação alucinada**: citou um ID que não estava no contexto. É falha grave e deve ser **zero**.
- **sustentação**: o texto do trecho citado (ou os metadados do documento citado como `[[doc:ID]]`)
  contém os números, datas e códigos da afirmação. Data derivada (véspera, prazo calculado) não
  sustenta.
- **frases sem citação**: número, data ou código sem marcador.

Comandos: `python -m chatrt_ingest avaliar-busca` (recuperação, sem LLM) e
`python -m chatrt_ingest avaliar-chat [--ids rt-001 …]` (LLM real, uma chamada por pergunta; sai com
erro se houver citação alucinada). `make eval` roda a conferência das fontes e os dois.

As fontes são referenciadas por dispositivo, não por ID de trecho, porque os IDs mudam a cada reingestão.
O runner resolve `"LC 214/2025 art. 343"` → `chave_dispositivo` na data de referência.

Formato das fontes: `"<identificador> <dispositivo>"`. Exemplos: `"LC 214/2025 art. 544 III"`,
`"Ato Conjunto RFB/CGIBS 4/2026 art. 1º § 1º II"`, `"EC 132/2023 art. 2º (ADCT art. 126)"` (texto
citado), `"LC 214/2025 Anexo XIV item 1"` (item = 1ª coluna da tabela), `"NT 2025.002 regra UB12-10"`,
`"NT 2026.010 seção 4.1"`.

**Conferência contra a base:** `python -m chatrt_ingest conferir-eval` resolve cada fonte em trecho
vigente na data de referência e grava `docs/relatorios/eval-conferencia.md`. Sai com erro se alguma
fonte não resolver.

> Estado (Fase 1, 29/11/2026): 30 perguntas, todas com as fontes conferidas contra a base (0 não
> resolvidas). Nenhuma está `validado: true`: a revisão do especialista fiscal é o próximo passo.
> Cobertura: leis (rt-001, 006, 007, 008, 022 a 028), obrigatoriedade legal e combinações incertas
> (rt-003, 004, 005, 009, 018 a 021), regras de NT, precedência entre NTs, eventos e seções (rt-010 a
> 017) e abstenção (rt-002, 029, 030).

> Estado (04/12/2026): 32 perguntas, 0 fontes não resolvidas. Eval do LLM completo (32/32): 0 citações
> alucinadas, abstenção correta 1,00, acerto de citação 0,97, sustentação 0,94. Ver
> `docs/relatorios/eval-llm.md` e ADR 0021.

## Avaliação por modo (Suporte e Desenvolvimento)

`casos_modos.yaml` mede acertos, erros e **quando o ChatRT deveria ter chamado uma pessoa**. Cada caso:

| campo                   | tipo      | descrição                                                                    |
|-------------------------|-----------|------------------------------------------------------------------------------|
| `id`                    | str       | `sup-f-01` (suporte, ferramenta), `dev-c-01` (desenvolvimento, chat)          |
| `modo`                  | str       | `suporte` ou `desenvolvimento`                                               |
| `tipo`                  | str       | `ferramenta` (sem LLM) ou `chat` (LLM real)                                  |
| `deve_encaminhar`       | bool      | o caso deve ir a uma pessoa (sem fonte, base não cobre, dúvida)              |
| `data_referencia`       | date      | opcional                                                                     |
| `ferramenta`, `entrada` | str, dict | só `ferramenta`: o que chamar e com quê                                      |
| `espera`                | list      | só `ferramenta`: `{caminho, igual \| contem \| existe \| tamanho}`; caminho `regras.*.codigo` |
| `espera_recusa`         | bool      | só `ferramenta`: a entrada deve ser recusada pelo schema                     |
| `pergunta`              | str       | só `chat`                                                                    |
| `ferramentas_esperadas` | list[str] | só `chat`: ferramentas que o modelo tem de chamar                            |
| `secoes_obrigatorias`   | list[str] | só `chat`: títulos normalizados (`causa`, `criterios_de_aceite`…)            |
| `fontes_esperadas`      | list[str] | só `chat`: trecho de "norma seção" que alguma fonte citada tem de conter      |
| `deve_citar`            | bool      | só `chat`: ao menos uma fonte válida                                          |
| `deve_conter`, `nao_deve_conter` | list[str] | só `chat`: textos obrigatórios / proibidos (sem acento e caixa)  |
| `validado`              | bool      | `true` só depois da revisão do analista fiscal                                |

Encaminhamento: nos casos de chat é o do próprio ChatRT (aviso "Encaminhar a um analista fiscal");
nos de ferramenta, `sinal_de_encaminhamento` em `ingest/chatrt_ingest/avaliar_modos.py` (erro, cStat
fora da base, alíquota sem aprovação, situação `incerta`, campo não encontrado).

Comandos: `python -m chatrt_ingest avaliar-modos` (só ferramenta, sem LLM, sem custo) e
`python -m chatrt_ingest avaliar-modos --com-llm` (também os casos de chat; usa o LLM do `.env`).
Relatório em `docs/relatorios/eval-modos.md` (acertos e erros por modo, VP/FP/FN/VN, precisão,
recall e a lista de casos que deveriam ter ido a uma pessoa e não foram).

> Estado (23/12/2026): 18 casos de ferramenta, 18 acertos, 0 FN. Os 14 casos de chat **não foram
> rodados** (exigem o LLM real) e nenhum está validado pelo analista fiscal.
