# ADR 0019 — Avisos do Portal DF-e como fonte e camada de precedência

- **Status:** aceito
- **Data:** 2026-11-30
- **Relacionados:** ADR 0010 (NTs), ADR 0012 (precedência entre NTs), ADR 0017 (citações)

## Contexto

Em 12/11/2026, o Portal DF-e da SVRS publicou um aviso (Comitê Gestor do IBS e Receita Federal)
que adiava de 16/11/2026 para 14/12/2026 a produção das NTs 2026.005 v1.00, 2026.006 v1.01 e
2026.008 v1.00/v1.01 de NF-e/NFC-e. A base ainda mostrava 16/11. Conferido em 30/11/2026 na página
oficial https://dfe-portal.svrs.rs.gov.br/Nfe/Avisos: o aviso é o nº 3022. A Obs. 4 do aviso
confirma que as NTs 2025.002 v1.50/1.52/1.53 e 2026.007 v1.00/1.10 não foram adiadas.

## Decisões

1. **Avisos do Portal DF-e são fonte** (`documento_fonte.tipo = 'aviso'`, migração 0010).
   - Cada aviso vira um documento (`Aviso Portal DF-e 3022`). O órgão é o autor do aviso; a URL é
     a do aviso (`/Nfe/Avisos/3022`); data da norma, publicação e vigência são a data do aviso.
   - Cada aviso tem um trecho citável (`tipo_trecho = 'aviso'`) com o título e o corpo. O contexto
     traz o resumo do efeito curado, para a busca e para o embedding.
   - A página lista os 32 avisos de NF-e (2019 a 2026), todos ingeridos.
   - O portal declara UTF-8, mas serve o corpo em Windows-1252; o parser aceita os dois.
2. **O efeito é curado** em `ingest/chatrt_ingest/avisos/efeitos.yaml`, porque o texto dos avisos
   não tem formato fixo. Cada efeito liga um aviso a uma versão de NT: `adia` (de, para) ou
   `suspende`. Os efeitos vão para `aviso_efeito`, e são sincronizados a cada ingestão, porque a
   curadoria pode vir depois do aviso.
   - Aviso recente (2026 em diante) que fala de produção ou adiamento de NT e não tem efeito curado
     aparece como "curadoria pendente" na saída da ingestão (e no coletor da Fase 4).
3. **Camada mais alta da precedência técnica** (decisão do especialista):
   `ato ou aviso que adia/suspende > observação da regra > cronograma > histórico/derivada`.
   - `aplicar_avisos` move para a nova data as linhas `definida` com início anterior a ela, cuja
     data vem da versão adiada. **Um adiamento só move para frente.**
   - **Versão de origem da linha:** é a versão citada na fonte (`cronograma v1.52`, `histórico de
     versões v1.01`, `derivada: linha da v1.50`). Se a fonte não cita versão (observação da regra),
     vale a versão em que a data surgiu na sequência da regra. Exemplo: a VC02-14, com 01/09/2026
     desde a v1.40, não é afetada pelo adiamento da v1.50.
   - A linha guarda a fonte do aviso, a data anterior na nota e `aviso_efeito_id`.
   - Os encerramentos por precedência que apontam para a versão adiada também se movem (ex.: a
     B25-80 da NT 2025.002, que a NT 2026.008 v1.01 encerrava em 16/11, agora termina em 14/12).
   - O início de vigência da versão da NT no explorador também se move.
   - Roda no `ingerir-nt` **antes** da precedência entre NTs, para que um recálculo do zero já
     encerre as regras na data adiada. Também roda em `ingerir-avisos`. É idempotente.
4. **Citação:** a regra devolvida pelas ferramentas aponta para os avisos que fixaram a sua data
   (`regra.avisos`). O texto e o ID de cada aviso vêm em `avisos_portal_dfe`, e o ID entra nos
   recuperados. O prompt manda citar o aviso ao lado da regra. O painel da fonte mostra "data
   fixada por aviso do Portal DF-e de dd/mm/aaaa", com o link.
5. **Coletor da Fase 4:** a página de avisos entra no coletor diário (backlog), com detecção de
   aviso novo por hash do texto e a lista de curadoria pendente.

## Efeito na base (30/11/2026)

| aviso | efeito | linhas de `regra_vigencia` |
|---|---|---:|
| 3022 (12/11/2026) | NT 2026.005 v1.00, 2026.006 v1.01, 2026.008 v1.01: 16/11 → 14/12 (versões ativas) | 116 |
| 3022 | NT 2026.008 v1.00 (versão anterior, mostrada nas datas em que o texto dela valia) | 40 |
| 3022 | encerramento por precedência (B25-80, NT 2025.002) | 1 |
| 3014 (27/10) e 3008 (05/10), ENCAT | versões anteriores com 03/11 → 16/11 (2025.002 v1.50–1.52, 2026.006 v1.00, 2026.007 v1.00/1.10) | 680 |

As versões ativas das NTs adiadas para 16/11 pelos avisos de outubro já tinham 16/11 pelo próprio
histórico; os avisos 3008 e 3014 só corrigiram as versões anteriores.

## Consequências

- Remover um efeito do YAML apaga o registro, mas não desfaz datas já movidas. Para isso, é preciso
  recalcular a vigência das NTs (reingestão), que aplica os avisos de novo antes da precedência.
- O alerta da notícia do CGIBS de 06/08/2026 (ADR 0012, seção 2) continua valendo. Aquela notícia
  fala de validações sem listar NTs nem regras; este aviso lista as NTs.
