# ADR 0010 — Ingestão de Notas Técnicas (todas as versões)

- **Status:** aceito (item 4 confirmado pelo especialista em 28/11/2026)
- **Data:** 2026-11-28
- **Relacionados:** ADR 0006 (vigência por CRT × modelo), `docs/fontes-oficiais.md`

## Decisões

1. **Fonte e descoberta.** O coletor lê a lista "Notas Técnicas" do Portal NF-e com cookie jar e
   descobre **todas** as versões de cada NT (as vigentes e as "não vigentes"). Versões nunca são fixadas
   no código. O token de download é base64, às vezes vem com espaço no HTML, e por isso é sempre
   percent-encoded.
2. **Chave da NT = número + escopo** (`documento_fonte.escopo`, ex.: `nfe` para os modelos 55/65).
   Ingestão em ordem numérica de versão (1.9 < 1.10). A NT 2026.005 entra **antes** da 2025.002, porque
   define o CRT 1/2 e o MEI sem grupo IBSCBS.
3. **Por versão:** um documento, um trecho por regra (`chave = regra:<código>`), `regra_validacao` e
   8 linhas de `regra_vigencia`. Só a versão mais recente fica `ativo`.
4. **Vigência do TRECHO** (o texto da regra como a NT o escrevia): `[publicação de vN, publicação de
   vN+1)`. É **diferente** da vigência técnica da regra, que fica em `regra_vigencia` e usa a data de
   produção. Motivo: o trecho responde "o que a NT dizia nessa data"; a produção responde "quando a
   SEFAZ passou a aplicar". **Confirmado em 28/11/2026.** O filtro padrão da busca usa a janela do
   trecho. Toda resposta que citar uma regra de NT mostra, ao lado da citação, a situação da
   `regra_vigencia` para o CRT × modelo em questão (definida desde DD/MM/AAAA / implementação futura /
   não aplicável / incerta / sem efeitos). Assim "a regra existe no texto" não é lido como "a regra
   está rejeitando". Sem CRT ou modelo na pergunta, a resposta mostra as situações distintas ou
   pergunta.
5. **Data de produção de uma versão:** a maior data de produção das linhas **dessa versão** no próprio
   cronograma. Sem nenhuma, a data de publicação, com nota em `metadados.producao_fonte`. É a data usada
   para encerrar as regras que a versão removeu.
6. **Diferenças:** `nt_diferenca` registra, para cada versão, as regras criadas, alteradas (texto,
   mensagem ou modelos) e removidas. Relatório:
   `python -m chatrt_ingest relatorio-nt` → `docs/relatorios/nt-<número>-<escopo>-diferencas.md`.
7. **Grupo IBSCBS pelo leiaute da NT** (decide o CRT 4 `nao_aplicavel`, NT 2026.005 seção 2.3). Cada
   versão grava o seu leiaute em `nt_campo` (ID, tag, pai, tipo, ocorrência…) com o **XPath** de cada
   campo, montado pela cadeia de pais até um grupo do MOC geral (`RAIZES_MOC`: `M01` →
   `/NFe/infNFe/det/imposto`, `W01` → `/NFe/infNFe/total` …). Marcadores de escolha `-x-` não entram no
   caminho e não têm XPath próprio. A regra pertence ao grupo quando o XPath do seu campo (código da
   regra sem a sequência: `UB13-10` → `UB13`) está sob `/NFe/infNFe/det/imposto/IBSCBS`.
   `regra_validacao.campo_xpath` guarda o XPath, que o validador da Fase 3 usa. Substitui a heurística
   antiga (código ≥ `UB12` ou texto citando "IBSCBS"). Na v1.53 as duas divergem em 6 regras de
   totais e de item (`W34`, `W35`, `W47`, `W60`, `VB01`), que citam IBSCBS mas estão fora do grupo, e
   numa regra de evento (`2P30-20`, campo do leiaute do evento, sem modelo, que já fica `incerta`):
   `docs/relatorios/nt-2025.002-nfe-grupo-ibscbs.md`.
8. **Cache de parsing** por hash do PDF + `PARSER_VERSAO` (`data/cache/nt/`), porque cada versão leva
   cerca de 40 s de pdfplumber. Mudou a extração, muda `PARSER_VERSAO`, e o cache antigo deixa de ser
   usado. Os PDFs baixados ficam em `data/raw/portal_nfe/`. Os dois estão fora do git.
9. **Regra removida antes de produzir efeitos** (decisão do especialista em 28/11/2026, mesmo
   tratamento do art. 544 da LC 214, ADR 0008). Linha `definida` com início ≥ produção da versão que
   removeu a regra: situação `sem_efeitos`, sem datas, e a produção prevista vai para a nota. Se
   **nenhuma** linha da regra produziu efeitos (nem `definida` com efeito, nem `incerta`), a regra não
   fica como trecho com vigência. O trecho é apagado e o texto, a versão que removeu e a produção
   prevista vão para `regra_validacao.metadados.sem_efeitos`. Linha com início < produção da
   remoção: vigência encerrada nessa data, como antes. Escopo: a última versão que continha a regra.
   Cópias em versões ainda mais antigas ficam como estavam (cada versão é o retrato do que a NT
   dizia).
10. **Notas dentro da tabela de regras** são atribuídas pela geometria. Linhas e notas da página são
    processadas em ordem vertical, e a nota só vai para a regra corrente se estiver dentro da coluna
    "Regra de Validação". Notas de seção (largura total) não grudam na última regra.
11. **Coluna Modelo vazia** (UB88a-10, UB93a-10, UB98a-10, UB103a-10 na v1.53): a introdução da NT
    não define convenção para célula vazia. Todas as linhas ficam `incerta` ("modelo não identificado
    no PDF"). Recortes: `docs/relatorios/nt-2025.002-modelo-vazio/`.
12. **Colunas da tabela de regras pela geometria** (`PARSER_VERSAO` 2026-11-28.3). O x inicial de
    cada rótulo do cabeçalho define a coluna. Uma célula de uma coluna vale pelo centro. Uma célula
    que atravessa duas ou mais divisas (linha de seção como "*** Tributação Monofásica…") vale pela
    borda esquerda, cai na coluna do código e é descartada. Aceita "#" no lugar de "Campo", "Aplic"
    sem ponto, coluna "Efeito" (ignorada) e tabela **sem** "Modelo" (regras de evento). Efeito na NT
    2025.002: entre 18 e 33 regras de evento por versão (1P/2P), que antes se perdiam, passam a ser
    extraídas. Na v1.40, C22-20 e E18-30 também deixam de se perder. Nenhuma regra mudou de texto, a
    não ser o UB56-10 da v1.35/1.36, cuja tabela interna de municípios sai duas vezes (aceito).
13. **CRT nas NTs posteriores à 2025.002** (2026.002, .006, .007, .008, .010; especialista,
    28/11/2026): a data da NT vale para **todos** os CRTs, salvo restrição na própria regra. O CRT 4
    nas regras do grupo IBSCBS continua `nao_aplicavel` (NT 2026.005, seção 2.3), e a NT 2026.005
    tem precedência para o Simples. Hoje essa precedência só age pelo MEI: nenhuma regra da 2026.005
    (W59h-10, W59h-20, W59i-10, W59j-10) repete código das NTs novas.
14. **Produção pelo histórico de versões** (NTs 2026.006 e 2026.008): o cronograma tem
    "Implantação" sobre "Homologação/Produção" (e não "Teste/Produção"). Linhas **gerais** (sem regra
    citada, com data de produção, ex.: "Alteração das datas de implantação") valem para todas as
    regras, menos as excetuadas ("(exceto RV NB01-30)" vira `LinhaCronograma.excecoes`). Entre linhas
    gerais e linhas que citam a regra, vale a de versão mais recente; empate: a que cita. A
    observação da regra continua valendo antes de tudo. `fonte = "histórico de versões vX, linha '…'"`.
15. **NT sem regras de validação** (NT 2026.010, DANFE): trechos por **seção** (`tipo_trecho =
    'secao'`, chave `secao:<número>`), com a vigência do texto [publicação vN, vN+1) e sem
    `regra_vigencia`. Título de seção = linha em negrito, corpo ≥ 12, com numeração no início.
16. **Correções do parser** (`PARSER_VERSAO` 2026-11-28.5):
    - título da capa em linhas separadas (2026.007, 2026.010);
    - risco pelo **centro** do caractere: na 2026.002 v1.11 o "55/" riscado apagava também o "6"
      vizinho. Efeito na 2025.002: B25-80 e VC02-05 da v1.20 ganham o modelo 55 (antes `incerta`);
    - célula da regra **partida** pelo detector de tabela (célula < 50% da largura da coluna): o
      texto é lido por recorte da coluna. Recupera, por exemplo, VB01-10/VB01-20 da v1.30/1.31,
      N11-10 e VC02-20 da v1.53, que antes saíam truncadas.
17. **Mesmo código de regra em mais de uma NT** (resolvido no ADR 0012): o mesmo código aparece em mais de uma NT
    (B25b-20, VC02-04 e VC02-40 na 2026.002; B25-90 na 2026.007; B25-80, VB01-10 e VB01-20 na
    2026.008, todos também na 2025.002), e a 2026.008 v1.00 diz "Regras de validação removidas:
    UB16-10" (regra da 2025.002). A precedência entre NTs para a mesma regra ainda não está definida.
18. **Correções do parser em 29/11/2026** (`PARSER_VERSAO` 2026-11-29.2), achadas pela medição de
    cobertura (`docs/relatorios/cobertura-parser.md`):
    - **Modelo das regras de evento** pela descrição do evento ("8.4. Evento: …" / "• Modelo: NF-e
      modelo 55"), como `derivada: descrição do evento` (ADR 0012, item 3).
    - **Continuação sem cabeçalho** em outra grade de colunas (NT 2026.002 v1.11, BA10-30, BA10-40,
      BA10-50, BA20-30): vale a geometria do último cabeçalho, se a tabela tem linha começando por
      código de regra. Uma linha completa (Aplic./Msg preenchidos) sem código nessa continuação é
      outra regra com o código perdido: é descartada com aviso, e não grudada na anterior.
    - **Cabeçalho sem a célula "Modelo"** (NT 2026.007 v1.11, 1P10-30, 1P10-32, 1P10-40): "1P10-30
      55/65" na coluna do código é separado em código e modelo.
    - Aplic./Msg repetidos em subcélulas são deduplicados; Msg partida (". 924") vira o número.
    - Efeito na NT 2025.002: só acréscimos (regras que se perdiam: VC02/VC03 na v1.01, VC02-05/VC02-10
      na v1.10, BB01/BB02/BB05/C22-10 na v1.40 e v1.50). Nenhuma regra mudou de texto.

