# Fixtures

Recortes **reais**, byte a byte, de páginas do Planalto, para testar o parser sem rede. Texto de lei
não tem proteção de direito autoral (Lei 9.610/98, art. 8º, IV).

| arquivo | origem | baixado em | o que cobre |
|---|---|---|---|
| `lc214_recorte.html` | <https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp214.htm> (página multivigente) | 2026-11-28 | cabeçalho e ementa; títulos; arts. 1º–4º (alíneas, § com incisos, redação riscada); art. 33 (§ antigo com incisos riscados, § revogado em duas linhas, § 2º-A); art. 81-A; arts. 343–347 (alíquotas de teste); arts. 494–498 (VETADO, texto citado do CTN e do DL 37); assinatura; Anexo I (tabela) |
| `ec132_recorte.html` | <https://www.planalto.gov.br/ccivil_03/constituicao/emendas/emc/emc132.htm> | 2026-11-28 | art. 1º citando a CF (incl. art. 156-A sem aspas de abertura); art. 2º citando o ADCT |

Os recortes foram gerados selecionando blocos `<p>`/`<table>` do HTML original, sem editar a marcação.
Testes contra as páginas completas: `CHATRT_CORPUS_DIR=<pasta com lcp214.htm, lcp214compilado.htm,
lcp227.htm, emc132.htm> pytest -m corpus_real`.

## PDFs de Notas Técnicas

Páginas **reais** dos PDFs oficiais do Portal NF-e (NT 2025.002), extraídas sem edição
(`pypdfium2`, `import_pages`). A marcação em vermelho riscado das versões é preservada.

| arquivo | origem | o que cobre |
|---|---|---|
| `nt2025002_v153_recorte.pdf`, `nt2025002_v152_recorte.pdf` | v1.53 e v1.52 | regras de validação (colunas, notas separadas, continuação de página, texto riscado, tabela com colunas extras) |
| `nt2025002_v153_versao.pdf`, `nt2025002_v152_versao.pdf` | v1.53 e v1.52 | recortes com regras + cronograma, para a ingestão de versões |
| `nt2025002_v153_cronograma.pdf` | v1.53 | cronograma (datas por linha, implementação futura, data riscada) |
| `nt2025002_v153_leiaute.pdf` | v1.53, p. 18 | leiaute: grupos IS e IBSCBS, marcadores `-x-`, pais do MOC (`I01`, `M01`) |
| `nt2025002_v153_eventos.pdf` | v1.53, p. 78-79 | regras de evento: tabela sem coluna Modelo; "Modelo:" na descrição do evento |
| `nt2026002_v111_continuacao.pdf` | NT 2026.002 v1.11, p. 9-11 | continuação sem cabeçalho em outra grade de colunas |
| `nt2026007_v111_eventos.pdf` | NT 2026.007 v1.11, p. 11 | cabeçalho sem a célula "Modelo" |
| `nt2026002_v111_regras.pdf` | NT 2026.002 v1.11, p. 8 e 24 | cabeçalho com "#", coluna "Efeito", cabeçalho mesclado |
| `nt2026002_v111_w16.pdf` | NT 2026.002 v1.11, p. 19 | "55/" riscado junto do "6", célula da regra partida pelo detector |
| `nt2026007_v111_capa.pdf` | NT 2026.007 v1.11, p. 1 | título e versão em linhas separadas |
| `nt2026008_v101_historico.pdf` | NT 2026.008 v1.01, p. 3 | histórico com "Homologação/Produção", linha geral e "(exceto RV NB01-30)" |
| `nt2026010_v100_secoes.pdf` | NT 2026.010 v1.00, p. 1, 4 e 5 | seções por título em negrito (NT sem regras) |

## Atos Conjuntos RFB/CGIBS

PDFs oficiais completos (3 páginas cada), baixados em 28/11/2026 da página "Atos Conjuntos" do site
do CGIBS. Atos oficiais não têm proteção de direito autoral (Lei 9.610/98, art. 8º, IV).

| arquivo | ato |
|---|---|
| `ato_conjunto_rfb_cgibs_4_2026.pdf` | AC 4/2026 (DOU 31/07/2026): datas de obrigatoriedade dos DF-e |
| `ato_conjunto_rfb_cgibs_7_2026.pdf` | AC 7/2026 (DOU 13/11/2026): altera o AC 4 ("(NR)", com linhas de pontos) |

## Tabelas do IT 2025.002

| arquivo | origem | o que cobre |
|---|---|---|
| `it2025002_v171_recorte.pdf` | IT 2025.002 v1.71 (Portal NF-e), p. 1 e 4 | capa e seções 01/02 |
| `svrs_credito_presumido.html` | SVRS `/DFE/TabelaCreditoPresumido`, 29/11/2026, **arquivo completo** | 13 cCredPres, vigência por tributo, "Não informado" |
| `svrs_classificacao_recorte.html` | SVRS `/DFE/ClassificacaoTributaria`, 29/11/2026 | **DERIVADO**: só o JSON `dadosOriginais` com 3 CSTs e até 3 cClassTrib de cada (o original tem 4 MB); objetos de navegação removidos |

