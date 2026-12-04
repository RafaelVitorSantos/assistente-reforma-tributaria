# ADR 0024 — Decreto 12.955/2026 (regulamento da CBS) no corpus

- **Status:** aceito
- **Data:** 2026-12-04
- **Relacionados:** ADR 0008 (pipeline de leis), ADR 0012 (precedência e vigência), `docs/backlog.md`
  ("Expansão do corpus", prioridade 1)

## Decisões

1. **Novo tipo `decreto`** em `documento_fonte.tipo` (migração 0014, só amplia a lista). A busca, a
   ferramenta de fontes e os rótulos da interface passam a conhecê-lo. As siglas "Decreto N/AAAA" das
   anotações do Planalto deixam de cair em `ato`.
2. **O decreto entra pelo mesmo pipeline das leis** (página multivigente do Planalto, mesma
   análise de dispositivos). Fica em `ORDEM_CORPUS` depois da LC 214.
3. **A vigência é curada à mão** (`vigencia/dados/d12955.yaml`), com `validado: false`: o gerador de
   rascunho não entende intervalos ("do art. 245 ao art. 250") nem "primeiro dia do quarto mês
   subsequente ao da publicação". O decreto foi publicado em 30/04/2026:
   - Capítulo I do Título II do Livro I (arts. 104 a 111) e a exigência do art. 112: **01/08/2026**
     (maio, junho, julho e agosto);
   - arts. 245 a 250, 252 a 258, 518 a 528, 531 e 539, art. 105 § 3º VI "b" e "d" e art. 115 VI "b" e
     "c": **01/01/2027** (o seletor mais específico vence o artigo inteiro do Capítulo I);
   - demais dispositivos: publicação (regra `padrao`).
4. **Os decretos que alteram o 12.955** (13.075, 13.133 e 13.194) estão no catálogo **só para fornecer
   as datas de efeito** das alterações (YAML). Não estão em `ORDEM_CORPUS`, então a coleta não os
   ingere como documento próprio.
5. **Limite do motor, registrado como `incerta`**: o Decreto 13.194 manda as alterações dos arts. 528
   a 536 valerem em 01/01/2027 e as demais em 02/12/2026. Todas as alterações apontam para o art. 1º
   dele, e o motor só distingue efeitos pelos artigos do próprio decreto alterador. Por isso as
   alterações do 13.194 (314 trechos) ficam com `vigencia_incerta`, com a nota no YAML, em vez de
   receber uma data que valeria só para parte delas. Resolver exigiria seletores pelo artigo
   *alterado* (pendente).
6. **Hierarquia na busca.** O regulamento repete a lei e, sem ajuste, empurrava a lei para fora do
   topo (eval de recuperação, com o decreto: acerto@10 de 0,97 para 0,93; a pergunta rt-001 caiu do
   1º para o 7º lugar). Medido em 04/12/2026, na mesma base de 29 perguntas:

   | configuração | @1 | @3 | @5 | @10 | MRR |
   |---|---:|---:|---:|---:|---:|
   | sem o decreto (referência) | 0,66 | 0,79 | 0,93 | 0,97 | 0,75 |
   | com o decreto, sem ajuste | 0,66 | 0,79 | 0,86 | 0,93 | 0,72 |
   | decreto rebaixado 20 posições por canal, 50 candidatos | 0,66 | 0,79 | 0,90 | 0,93 | 0,74 |
   | **idem, 80 candidatos por canal (adotado)** | 0,66 | 0,76 | 0,90 | **0,97** | 0,74 |

   O decreto desce 20 posições em cada lista (texto, exato, vetor) antes da fusão RRF, e os
   candidatos por canal sobem de 50 para 80: o `LIMIT` do SQL cortava outras fontes antes do
   rebaixamento. Nada é excluído. A latência p50 da busca sobe cerca de 150 ms. Uma tentativa de
   multiplicar o score depois da fusão (fator 0,8) deu @10 = 0,93 e foi descartada. Os valores
   saíram de poucas medições, não de uma varredura; reavaliar com o eval completo ao entrar a
   Resolução CGIBS 6/2026.

## Consequências

- O assistente pode citar o regulamento da CBS, com a vigência por dispositivo e a incerteza
  explícita onde ela existe.
- `make validar-ingestao` passa a conferir o decreto contra o Planalto, como as leis.
- Próximo do backlog: Resolução CGIBS nº 6/2026 (regulamento do IBS).
