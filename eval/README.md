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

Métricas do `make eval` (Fase 4):

- **recuperação@k**: a fonte esperada aparece entre os k trechos recuperados?
- **acerto de citação**: as citações da resposta apontam para as fontes esperadas?
- **abstenção correta**: abstém quando `deve_abster`, e só nesses casos.
- **citação alucinada**: citou um ID que não estava no contexto. É falha grave e deve ser **zero**.

As fontes são referenciadas por dispositivo, não por ID de trecho, porque os IDs mudam a cada reingestão.
O runner resolve `"LC 214/2025 art. 343"` → `chave_dispositivo` na data de referência.

> Estado atual (Fase 0): só o formato e 2 exemplos. As 30 perguntas entram depois da ingestão do
> corpus (Fase 1), para que as `fontes_esperadas` possam ser conferidas contra a base.
