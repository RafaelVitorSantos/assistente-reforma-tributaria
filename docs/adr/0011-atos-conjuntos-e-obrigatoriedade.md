# ADR 0011 — Atos Conjuntos RFB/CGIBS e camada legal de obrigatoriedade

- **Status:** aceito
- **Data:** 2026-11-28
- **Relacionados:** ADR 0006 (camada legal × técnica), ADR 0008 (pipeline de leis)

## Contexto
A obrigatoriedade de emissão de NF-e e NFC-e com IBS/CBS vem do Ato Conjunto RFB/CGIBS nº 4/2026
(DOU 31/07/2026), alterado pelo nº 7/2026 (DOU 13/11/2026). O AC 7 usa "nova redação" ("(NR)"), com
linhas de pontos para os dispositivos mantidos. A fonte é o PDF oficial publicado no site do CGIBS.

## Decisões
1. **Parser de atos em PDF** (`parsers/ato_pdf.py`). Dispositivos por rótulo de linha (Art., §,
   Parágrafo único, inciso romano, alínea, item), com chaves no esquema das leis (`art1.par1.inc2`).
   O bloco entre aspas do ato alterador vira uma lista de dispositivos **da norma alterada**. Uma linha
   só de pontos significa "mantido" e não substitui nada.
2. **AC 4 compilado.** Cada dispositivo vale de `[publicação do AC 4, publicação do AC 7)` quando foi
   substituído ou revogado. A nova redação vale de `[publicação do AC 7, ∞)`, com `alterado_por_id`
   (AC 7) e `versao_anterior_id` (redação anterior). O item revogado (art. 1º, XVII, "b", 3) termina em
   13/11/2026 e não tem sucessor. Os dois atos entram em vigor na publicação (art. 3º de cada um).
3. **AC 7 também como documento próprio** (arts. 1º a 3º), para citar "quem alterou". O texto citado
   vai no art. 1º.
4. **Mapeamento curado** dispositivo → `obrigatoriedade_emissao` (`atos/pipeline_atos.py`,
   `OBRIGATORIEDADE`). Antes de gravar, o pipeline confere que o trecho contém a data mapeada. Se o PDF
   mudar, a ingestão falha em vez de gravar data errada.

   | dispositivo (redação) | modelo | CRT | condição | obrigatória desde |
   |---|---|---|---|---|
   | art. 1º, I (AC 4) | 55 | 3 | geral | 03/08/2026 |
   | art. 1º, II (AC 4) | 65 | 3 | geral | 03/08/2026 |
   | § 1º (AC 4, até 12/11/2026) | 55, 65 | 1, 2, 4 | geral | 01/01/2027 |
   | § 1º, II (AC 7, desde 13/11/2026) | 55, 65 | 1, 2, 4 | geral | 01/03/2027 |
   | § 2º (AC 4) | 55 | 3 | monofásica | 01/01/2027 |
   | § 4º (AC 4) | 55 | 3 | não contribuinte do ICMS | 01/12/2026 |
   | § 1º (AC 4) × § 2º | 55 | 1, 2, 4 | monofásica | 01/01/2027 (as duas leituras coincidem) |
   | § 1º, II (AC 7) × § 2º | 55 | 1, 2, 4 | monofásica | **incerta** (01/03/2027 × 01/01/2027) |
   | § 1º (AC 4) × § 4º | 55 | 1, 2, 4 | não contribuinte | **incerta** (01/01/2027 × 01/12/2026) |
   | § 1º, II (AC 7) × § 4º | 55 | 1, 2, 4 | não contribuinte | **incerta** (01/03/2027 × 01/12/2026) |

5. **Consulta por data de referência** (`obrigatoriedade_em`): linhas cujo trecho está vigente na data.
   Em 01/11/2026 o Simples na NF-e responde 01/01/2027; em 28/11/2026 responde 01/03/2027 (eval rt-004
   e rt-003).
6. **Simples × §§ 2º e 4º** (especialista, 28/11/2026: não escolher). Simples (CRT 1, 2, 4) com
   fornecimento monofásico na NF-e (§ 1º × § 2º) e Simples não contribuinte do ICMS (§ 1º × § 4º):
   com datas diferentes, a linha fica `situacao = 'incerta'`, sem início (migração 0007), com as
   candidatas em `metadados.candidatas` (dispositivo, trecho e data), `metadados.mais_cedo` e o
   motivo. Na redação original do § 1º (até 12/11/2026), Simples × § 2º dá 01/01/2027 nas duas
   leituras e fica `definida`, com os dois dispositivos em metadados. Busca em 28/11/2026: RFB e CGIBS
   **não** publicaram Perguntas e Respostas sobre o cronograma (o único Q&A oficial encontrado é o da
   DeRE). As notícias do CGIBS de 01/08/2026 (tabela do cronograma) e de 06/08/2026 (adiamento das
   validações, Ato Técnico Conjunto 1/2026) não tratam da combinação. Eval: rt-009 exige as duas
   leituras e a postura conservadora (preparar-se para a data mais cedo). Fica fora a importação de
   bens materiais (§ 3º remete ao prazo da Duimp), porque `condicao` ainda não tem esse caso.
7. **Idempotência:** hash dos dois PDFs + `VERSAO_PIPELINE`. Com o mesmo hash, a ingestão é pulada. Com
   `--forcar` ou hash diferente, os documentos e linhas dos dois atos são regravados. Quando houver
   citações gravadas (Fase 2), a regravação passa a exigir versionamento, como nas leis.

## Consequências
- A pergunta "o Simples já é obrigado?" tem resposta auditável e que muda com a data de referência.
- Outro ato alterador exige incluí-lo no catálogo e revisar o mapeamento (a conferência do texto
  acusa a mudança).
