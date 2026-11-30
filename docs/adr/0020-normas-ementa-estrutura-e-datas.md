# ADR 0020 — Data da norma, ementa, estrutura e versões internas fora da resposta

- **Status:** aceito
- **Data:** 2026-11-30
- **Relacionados:** ADR 0007/0008 (leis), ADR 0011 (atos), ADR 0014 (busca), ADR 0015 (ferramentas)

## Contexto

Na pergunta "Me explique sobre a LC 227", a resposta veio honesta e citada, mas com quatro
problemas:
- chamou a norma de "lei complementar de 14/01/2026", quando a lei é de 13 de janeiro de 2026 (a
  publicação e o início da vigência são de 14/01);
- não tinha a ementa nem a estrutura da lei para dar um panorama;
- mostrou o identificador interno da coleta ("planalto-2026-11-28.3");
- disse que não tinha lido o caput de um dispositivo, em vez de lê-lo.

## Decisões

1. **Três datas distintas** em `documento_fonte`:
   - `data_norma` (coluna nova, migração 0010): a data da própria norma, lida do título ("LEI
     COMPLEMENTAR Nº 227, DE 13 DE JANEIRO DE 2026") ou da data por extenso do ato;
   - `data_publicacao`: a 1ª publicação no DOU;
   - `vigencia_inicio`: o início da vigência.

   Nas NTs, tabelas e avisos, a data da norma é a da publicação da versão. Na base hoje: LC 227
   (13/01, publicada e vigente em 14/01/2026), LC 214 (16/01/2025), EC 132 (20/12/2023, publicada
   em 21/12), AC 4 (30/07, publicado em 31/07/2026), AC 7 (11/11, publicado em 13/11/2026).
2. **As ferramentas devolvem `normas`:** para cada lei, emenda, ato ou aviso nos resultados,
   `{data_da_norma, publicacao, vigencia_desde}`. O prompt manda identificar a norma pela data da
   norma ("Lei Complementar nº 227, de 13 de janeiro de 2026") e citar publicação ou vigência só
   quando importarem, com o nome certo.
3. **Ementa e estrutura como trechos citáveis** (`ingest/chatrt_ingest/visao_geral.py`):
   - `ementa`: o texto oficial, com o título formal no contexto. Vale para as leis e os atos;
   - `estrutura`: livros, partes, títulos e capítulos, cada um com o intervalo de artigos, mais os
     anexos. É montada a partir do texto compilado (`metadados.derivado = true`) e só existe nas
     normas com títulos (LC 214: 8.479 caracteres; LC 227: 2.755). As seções ficam de fora;
   - as ferramentas devolvem até 9.000 caracteres desses dois tipos (os demais trechos: 2.500).
4. **Busca de visão geral:** a consulta é de visão geral quando cita uma norma pelo número (LC, EC,
   Ato Conjunto), não cita dispositivo e não sobra assunto depois de tirar a norma, o pedido de
   panorama ("explique", "resumo", "principais temas", "o que é a…") e as palavras vazias. Nesse
   caso, a ementa e a estrutura da norma vão para o topo dos resultados.
   - "Me explique sobre a LC 227" e "Quais os principais temas da LC 227/2026?" são visão geral.
   - "O que é o split payment na LC 214?" não é: sobra "split payment".
5. **Versões internas não vão para o modelo:** nas leis e nos atos, a "versão" é o identificador da
   coleta do texto oficial. As ferramentas só devolvem `versao` para NT e tabela (v1.53, 1.71), e o
   `historico_versoes` de uma lei devolve as redações do dispositivo com a vigência de cada uma, não
   as coletas. O painel da fonte continua mostrando a versão, para auditoria.
6. **Ancestrais:** o prompt manda ler o caput ou o dispositivo superior com `obter_dispositivo`
   quando precisar dele, e nunca dizer ao usuário que não o leu (ADR 0015, decisão 7).

## Consequências

- Reingestão das leis (motor `2026-11-30`) e dos atos (`VERSAO_PIPELINE` `2026-11-30`): novas
  versões com ementa, estrutura e data da norma. Só 39 textos novos precisaram de embedding; os
  outros 8.881 trechos vieram do cache (ADR 0016).
- O eval ganhou "Quais os principais temas da LC 227/2026?" (rt-032: ementa e estrutura, 1ª
  posição na recuperação).
