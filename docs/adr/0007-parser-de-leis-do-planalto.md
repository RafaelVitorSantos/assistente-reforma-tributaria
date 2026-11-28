# ADR 0007 — Parser de leis do Planalto e chunking jurídico

- **Status:** aceito
- **Data:** 2026-11-28

## Contexto

A regra de chunking exige um trecho por dispositivo (artigo › § › inciso › alínea), com o caput como
contexto. As páginas do Planalto são HTML antigo, em windows-1252, com redação anterior riscada, artigos
de outras leis citados e anexos em tabela. Detalhes das fontes em `docs/fontes-oficiais.md`.

## Decisões

1. **A fonte é a página multivigente (`lcp214.htm`), não o compilado.** Ela traz a redação atual e as
   anteriores, riscadas com `text-decoration: line-through`. O compilado serve de **checagem**: a redação
   atual extraída das duas páginas tem que ser idêntica. Em 2026-11-28 foram **4.257 de 4.257
   dispositivos** idênticos, e isso virou teste (`-m corpus_real`).
2. **Chave estável por dispositivo:** `art4.par4`, `art33.par2-a`, `art343.parunico.inc2`, `art81-a`.
   Ela é a mesma entre versões do documento e sustenta o histórico do dispositivo e o `obter_dispositivo`.
   Incisos romanos são convertidos para número, e sufixos (`-A`) são preservados.
3. **Redação anterior:** um parágrafo riscado vira `redacoes_anteriores` do dispositivo de mesma chave
   que vier depois. Se não vier nenhum (ex.: § antigo com incisos que a nova redação não tem), os
   incisos riscados viram dispositivos **revogados**, sem texto atual e com a redação antiga preservada.
4. **Anotações** ("Redação dada / Incluído / Revogado pela LC 227/2026", "Vigência: …") saem do texto e
   viram dados estruturados, com o **link para o dispositivo alterador** (`Lcp227.htm#art174`). Elas
   alimentam `alterado_por_id` e o rascunho do YAML de datas de efeito.
5. **Texto citado** (uma norma alterando outra: "passa a vigorar com as seguintes alterações:") vira
   trecho próprio com prefixo do artigo alterador (`art496.cit.art9.inc4.alb`) e `citado_de` (`CF`,
   `ADCT`, `Lei 5.172/1966`). Ele nunca vira artigo da própria norma.
   - O bloco termina no **próximo artigo da própria norma pela numeração sequencial**, porque as aspas
     do Planalto são inconsistentes (na EC 132, o "Art. 156-A" citado vem sem aspas de abertura).
   - Títulos e "ANEXO" dentro de uma citação ainda aberta pertencem à norma citada (ex.: a LC 227
     acrescentando "PARTE QUINTA" à Lei 1.079 e reescrevendo anexos da LC 214).
   - Na EC 132, o texto citado **é** o conteúdo da emenda (a CF alterada), então é indexado como trecho.
6. **Linhas só de reticências** ("I - ……", trechos não alterados da norma citada) mantêm a hierarquia,
   mas não geram trecho.
7. **Anexos:** cada linha de tabela vira um trecho `tabela_linha`, com o nome do anexo e o cabeçalho da
   tabela como contexto. Anexos que reproduzem anexos de outra norma ficam aninhados (o Anexo XVIII da
   LC 214 contém os anexos da LC 123: `anexo18.lc123-anexo1`).
8. **O parser não atribui datas de efeito.** Ele expõe o que a página diz (anotações, inclusive
   "Vigência: 1º/1/2027 a 31/12/2028"), e as datas por dispositivo vêm do YAML revisado (ADR 0002).
9. **Avisos em vez de descarte.** Uma chave duplicada vira `chave~2` e gera aviso. Nos documentos completos
   restam 2, ambos **erros da fonte oficial**: a LC 214 tem dois incisos "II" seguidos no art. 444, § 4º,
   e no art. 462, § 4º.

## Validação (2026-11-28, documentos completos)

| norma | artigos próprios | numeração | dispositivos | avisos |
|---|---|---|---|---|
| LC 214/2025 | 580 (1–544 + 36 com sufixo) | contínua | 4.565 + 1.323 linhas de anexo (78 revogados, 253 com redação anterior) | 2 (erros da fonte) |
| LC 227/2026 | 182 | contínua | 2.132 | 0 |
| EC 132/2023 | 23 (+ 327 dispositivos da CF/ADCT citados) | contínua | 486 | 0 |

## Consequências
- O parser é específico do Planalto. Outras fontes de lei (Senado, Câmara) precisariam de outro parser
  com a mesma saída (`Dispositivo`).
- Fixtures são recortes reais, byte a byte (`ingest/tests/fixtures/`), e os testes rodam sem rede no CI.
