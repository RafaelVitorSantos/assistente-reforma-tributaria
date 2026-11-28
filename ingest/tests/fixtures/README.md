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
