# ADR 0010 — Ingestão de Notas Técnicas (todas as versões)

- **Status:** aceito (o item 4 aguarda confirmação do especialista)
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
   SEFAZ passou a aplicar". As duas aparecem no chat. *(A confirmar pelo especialista.)*
5. **Data de produção de uma versão:** a maior data de produção das linhas **dessa versão** no próprio
   cronograma. Sem nenhuma, a data de publicação, com nota em `metadados.producao_fonte`. É a data usada
   para encerrar as regras que a versão removeu.
6. **Diferenças:** `nt_diferenca` registra, para cada versão, as regras criadas, alteradas (texto,
   mensagem ou modelos) e removidas. Relatório:
   `python -m chatrt_ingest relatorio-nt` → `docs/relatorios/nt-<número>-<escopo>-diferencas.md`.
7. **Heurística do grupo IBSCBS** (para o CRT 4 `nao_aplicavel`): o código começa em `UB12` ou acima, ou o
   texto da regra cita "IBSCBS". Fica registrada na nota de cada linha de vigência.
8. **Cache de parsing** por hash do PDF (`data/cache/nt/`), porque cada versão leva cerca de 40 s de
   pdfplumber. Os PDFs baixados ficam em `data/raw/portal_nfe/`. Os dois estão fora do git.
