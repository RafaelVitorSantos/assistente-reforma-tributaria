# Fontes oficiais: reconhecimento (2026-11-28)

Levantamento feito com `curl` e um cliente automatizado (User-Agent genérico) antes de escrever o
coletor. As versões abaixo são **o que estava publicado nesta data**. O coletor nunca as fixa no código:
ele as descobre sempre na fonte.

## Resumo por fonte

| Fonte | Como acessar | Formato | Observações para o coletor |
|---|---|---|---|
| Planalto (EC 132, LC 214, LC 227, LC 235) | GET direto | HTML **windows-1252** sem `charset` no header | Âncoras `name="art343"`, `name="art4§4"`. Redação anterior marcada com `style="text-decoration: line-through"`, não com `<strike>` |
| Portal NF-e (NTs, Informes, ATCs espelhados) | Exige **cookie** (`AspxAutoDetectCookieSupport`): sem cookie jar, entra em loop de redirect | Listas em HTML; arquivos via `exibirArquivo.aspx?conteudo=<token>` | O token é opaco, mas o `Content-Disposition` traz o nome real do arquivo. A lista separa "vigentes" de "Documentos não vigentes" |
| Portal DF-e SVRS: tabelas do IT 2025.002 | GET direto | **JSON embutido** (`var dadosOriginais = [...]`) | Melhor fonte para automatizar as tabelas (ver abaixo) |
| CGIBS: Atos Técnicos Conjuntos | GET direto em `/atos-tecnicos-conjuntos` | PDFs em `/upload/arquivos/AAAAMM/...pdf` (texto extraível) | Índice oficial das versões aprovadas. Lista os ATCs 1 a 12/2026; o Portal NF-e espelha só os que tratam de NF-e |

## Planalto
- `lcp214.htm` (5,4 MB) é o texto **multivigente**: contém a redação atual e a anterior, riscada
  (~1.950 ocorrências de `line-through`). `lcp214compilado.htm` (4,6 MB) tem menos texto riscado
  (~575). **O parser usa `lcp214.htm`** para reconstruir o histórico por dispositivo e o compilado
  como checagem: o texto não riscado do primeiro tem que bater com o compilado.
- Anotações úteis para vigência e para `alterado_por`: `(Redação dada pela Lei Complementar nº 227, de 2026)`,
  `(Incluído pela …)`, `(Revogado pela …)` e, em dispositivos de transição,
  `(Vigência: 1º/1/2027 a 31/12/2028)`.
- Normas alteradoras encontradas nas anotações da LC 214: **LC 227/2026** (centenas de dispositivos),
  **LC 235/2026** (27/08/2026; poucos dispositivos) e LC 123/2006 (referência). Cabeçalho:
  "(Vide Decreto nº 12.955, de 2026)".
- Atenção: as tags se intercalam com o número da norma (`nº</span> 235`). O parser trabalha sobre o
  texto já sem tags, não sobre o HTML cru.

## NT 2025.002 (NF-e/NFC-e, RTC)
- Mais recente: **v1.53**, publicada em 30/10/2026 (PDF, 96 páginas). Histórico no portal: v1.00
  (28/03/2025), 1.01, 1.10, 1.20, 1.30, 1.31, 1.32, 1.33, 1.34, 1.35, 1.36, 1.40, 1.50, 1.51, 1.52 e
  1.53, ou seja, **16 versões**, todas baixáveis.
- A própria NT traz a tabela **"Histórico de Alterações / Cronograma"**, com datas de Teste e de
  Produção **por grupo de regras** (ex.: v1.52 "alteração da data de implantação da VC02-14 em Produção:
  de 05/10/2026 para 03/11/2026"). Ela é a fonte primária para o YAML de datas das regras.
- **O cronograma varia por CRT**: a seção "Detalhamento do Cronograma" tem "Datas para CRT 3=Regime
  Normal", e as observações de cada regra trazem as datas para os demais CRTs. Na v1.53 o texto diz que
  as orientações para CRT 1, 2 e 4 e para a monofásica "serão publicadas em NT futura". As observações
  "a partir de 04/01/2027" para CRT 1/2/4 existiram da v1.30 até a v1.51 e aparecem **riscadas** na
  v1.52. Detalhes e modelagem no ADR 0006.
- **Texto removido aparece em vermelho e riscado** no PDF (cor do caractere `(0.933, 0, 0)` + linha
  horizontal sobre a palavra). O `pypdf` extrai esse texto como se fosse normal. O parser usa
  `pdfplumber` e descarta o texto riscado.
- **UB12-10** (grupo IBSCBS obrigatório), situação na v1.53: homologação para CRT 3 desde 01/07/2026;
  produção em "implementação futura", sem data.

## Tabelas do IT 2025.002
- Mais recente: **IT 2025.002 v1.71** (30/10/2026, PDF de 13 páginas). A v1.70, de 01/10/2026, já
  está em "não vigentes". O próprio IT remete às páginas da SVRS para as tabelas.
- SVRS `/DFE/TabelaClassificacaoTributaria` (redireciona para `/DFE/ClassificacaoTributaria`) traz um JSON
  com **18 CSTs** e **173 cClassTrib**. Por código: `DthIniVig`/`DthFimVig` (o IT define como "início e
  final de vigência deste cClassTrib"), `DthPublicacao`, indicadores por modelo de DF-e (`IndNfe`,
  `IndNfce`, …), `PercRedIbs/Cbs` e **`TexUrlLegislacao`**, um link para o dispositivo no Planalto
  (ex.: `lcp214.htm#art4`). Esse link permite ligar o cClassTrib ao trecho da lei.
- O `DthPublicacao` máximo do JSON (30/10/2026) bate com a data do IT v1.71. O coletor usa essa
  coincidência como checagem: se não bater, a ingestão para e registra a divergência.
- `/DFE/TabelaCreditoPresumido` é uma tabela HTML (27 linhas) com vigência **por tributo** (IBS e CBS
  separadamente).
- Decisão: o **PDF do IT é o documento citável** (`documento_fonte`). O **JSON da SVRS é a fonte
  estruturada** das linhas da tabela, ligada à versão do IT.

## Atos Técnicos Conjuntos (índice de versões aprovadas)
Conjunto **vigente para NF-e/NFC-e (modelos 55/65)**, montado acumulando os ATCs, em que o mais novo
substitui a versão anterior da mesma NT:

| Documento | Versão aprovada | ATC |
|---|---|---|
| NT 2025.002: RTC, adequações NF-e/NFC-e | 1.53 | 10/2026 (DOU 29/10/2026) |
| NT 2026.005: atualizações para o Simples Nacional | 1.00 | 10/2026 |
| NT 2026.006: vinculação com a transação de pagamento (split payment) | 1.01 | 10/2026 |
| NT 2026.007: emissão por contribuinte exclusivo do IBS/CBS (LCC/CCC) | 1.11 | 10/2026 |
| NT 2026.008: valor líquido do produto | 1.01 | 10/2026 |
| NT 2026.002: DANFE Simplificado Tipo 2 / emissão offline | 1.11 | 8/2026 |
| NT 2026.010: DANFE da Reforma Tributária | 1.00 | 8/2026 |
| IT 2025.002: tabelas cClassTrib, CST, cCredPres | 1.71 | 10/2026 |

- **A numeração se repete entre modelos.** O ATC 1/2026 aprova a "NT 2026.002 v1.10" para NF-e e a
  "NT 2026.002 v1.01" para NF3e, NFCom e BP-e, que são documentos diferentes. A chave de uma NT é
  **número + modelo**.
- Os ATCs 3, 5, 6, 7, 9, 11 e 12 não tratam de NF-e/NFC-e (DeRE, NFS-e, split, Duimp, DIR…).

## Datas de 03/08/2026
- **NF-e e NFC-e:** obrigatoriedade de emissão em 03/08/2026, pelo **Ato Conjunto RFB/CGIBS nº 4/2026**
  (DOU 31/07/2026), art. 1º, I e II. O cronograma da NT 2025.002 também tem produção em 03/08/2026
  para as regras da v1.40 e para a UB12-10 (v1.51).
- Exceções no mesmo ato: § 2º (NF-e com **tributação monofásica**: 01/01/2027) e § 1º (**Simples
  Nacional**).
  - O **Ato Conjunto nº 7/2026** (DOU 13/11/2026) reescreveu o § 1º. Antes, para o Simples, todos os
    documentos começavam em 01/01/2027. Agora: 01/01/2027 só para as hipóteses de NFS-e do inciso III,
    "d" a "h", e **01/03/2027 para as "demais hipóteses"**.
  - NF-e/NFC-e do Simples estão nas "demais hipóteses" (§ 1º, II): **01/03/2027**. Confirmado pelo
    especialista em 28/11/2026.
  - Textos oficiais (PDF no site do CGIBS, página "Atos Conjuntos"):
    [AC 4/2026](https://www.cgibs.gov.br/upload/arquivos/202607/31091735-20260730-16h30-ato-conjunto-rfb-cgibs-na-c2-ba-4-260731-090909.pdf),
    [AC 7/2026](https://www.cgibs.gov.br/upload/arquivos/202611/13061456-ato-conjunto-7-rfb-cgibs-alteracao-ato-4.pdf).
    Ingestão: `python -m chatrt_ingest ingerir-atos` (ADR 0011).
- **NFCom:** a obrigatoriedade é em **01/10/2026** (mesmo Ato Conjunto 4/2026).
- A "NT 2026.002 v1.00, homologação 01/07/2026 e produção 03/08/2026, obrigatoriedade dos campos da RTC",
  citada por terceiros, é da **NF3-e (modelo 66)**, e não da NF-e nem da NFCom.
