# ADR 0016 — Cache permanente de embeddings

- **Status:** aceito
- **Data:** 2026-11-29
- **Relacionados:** ADR 0005 (provedor de embeddings), ADR 0008 (pipeline de ingestão), ADR 0014 (busca)

## Contexto

Reingerir um documento apaga e recria os trechos, e com eles os vetores. Na reingestão da LC 214
(Anexo XVII) e de todas as NTs (trecho de cronograma), o passo `embutir` voltou a calcular, em CPU,
textos que já tinham vetor. A maior parte dos trechos de uma reingestão tem texto idêntico ao
anterior, e versões de uma mesma NT repetem a maioria das regras.

## Decisões

1. **Tabela `embedding_cache`** (migração 0009), com chave primária `(modelo, hash_texto)`:
   - `modelo` é o identificador do provedor (ex.: `bge_m3/BAAI/bge-m3@1024`);
   - `hash_texto` é o SHA-256 (hex) do **texto exato embutido**, gerado por `texto_para_embedding`:
     `norma › caminho`, caput/ancestrais, texto e a marca de redação anterior;
   - `embedding` é do tipo `vector` sem dimensão fixa, para aceitar provedores com dimensões
     diferentes.
2. **Reaproveita só o que é idêntico.** Se o hash existe para o modelo, o trecho recebe o vetor do
   cache sem chamar o provedor. Qualquer diferença no texto embutido, inclusive no contexto, gera
   outro hash e é recalculada. Outro modelo é outra chave e nunca reaproveita vetor alheio.
3. **Um cálculo por texto distinto.** Em cada lote, os textos ausentes do cache são deduplicados
   antes de ir ao provedor. Os vetores entram no cache e os trechos são atualizados por junção com
   o cache, com `UPDATE … FROM embedding_cache`.
4. **O cache é permanente.** Ele não é apagado com documentos nem trechos, e reingestões futuras
   não recalculam nada já visto. O volume é pequeno (um vetor por texto distinto). Não há limpeza
   automática: um texto que sai da base hoje pode voltar numa reingestão.
5. **Semeadura única** (`embutir --semear-cache`): copia para o cache os vetores já gravados nos
   trechos. Ela é válida porque `texto_para_embedding` não mudou desde a sua criação (commit
   21ab2a5). Se essa função mudar, o identificador do modelo ou o formato precisa ser versionado, e
   o cache antigo deixa de casar por construção, já que o hash muda.
6. **Correção junto:** `embutir` passa a usar o mesmo critério da busca. NTs entram em todas as
   versões, porque a vigência de cada versão é a janela do texto; as demais normas entram só na
   versão ativa. Antes, versões anteriores de NT ficavam sem vetor, e consultas com data de
   referência antiga perdiam o canal vetorial.

## Consequências

- Reingestão de documento inalterado: zero cálculo. Documento alterado: só os trechos cujo texto
  embutido mudou.
- Adoção, em 29/11/2026: semeadura a partir de 17.043 trechos já embutidos, seguida dos pendentes.
  Foram 4.366 trechos (291 da LC 214, reaproveitados do cache, e 4.075 das versões anteriores de
  NT, calculados), em 113 min de CPU. O cache ficou com 13.033 vetores.
- Os trechos de NT levam a versão no contexto ("NT 2026.002 v1.10 — regras de validação"). Por
  isso, a mesma regra em duas versões gera textos embutidos diferentes e não reaproveita vetor de
  uma versão para a outra. É o comportamento escolhido: só o idêntico é reaproveitado. A
  reingestão das mesmas versões reaproveita tudo.
- Consultas (`embutir_consulta`) não passam pelo cache. Elas são mascaradas (ADR 0004) e únicas.
- O cache guarda vetores de textos públicos (legislação, NTs, tabelas), nunca de XML de cliente.
