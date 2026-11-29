# ADR 0006 — Vigência condicional (CRT × modelo) e obrigatoriedade legal × vigência técnica

- **Status:** aceito (decisões do especialista em 2026-11-28); tabelas implementadas no passo de ingestão das NTs/atos
- **Data:** 2026-11-28

## Contexto

1. As regras de validação das NTs têm datas de produção diferentes **por regime do emitente (CRT)**.
   Exemplo: até a v1.51 da NT 2025.002, a UB12-10 entrava em produção em 03/08/2026 para CRT 3 e em
   04/01/2027 para CRT 1, 2 e 4. Uma data única por regra não representa isso.
2. A data em que a **lei** obriga um documento (Atos Conjuntos RFB/CGIBS) e a data em que o **sistema**
   passa a rejeitar (cronograma da NT) são fatos diferentes, de fontes diferentes, e podem divergir:

   | NF-e do Simples Nacional | Obrigatoriedade legal | Vigência técnica (UB12-10, CRT 1/2/4) |
   |---|---|---|
   | até a NT v1.51 | 01/01/2027 (Ato Conjunto 4/2026, § 1º) | 04/01/2027 |
   | NT v1.52 e v1.53 | 01/01/2027; **01/03/2027** desde o Ato Conjunto 7/2026 (DOU 13/11/2026) | "implementação futura para produção" (sem data; vale também para CRT 3) |

   Na v1.52 a observação com 04/01/2027 aparece **riscada em vermelho**, que é como a NT marca o texto
   removido.

## Decisões

### 1. `regra_validacao.vigencia_inicio` = data de produção para o **CRT 3 (Regime Normal)**
Vira **anulável**: quando a própria NT diz "implementação futura", não há data. Migration no passo das NTs.

### 2. Exceções em tabela relacional, com o schema garantido pelo banco (não texto livre em `metadados`)

```sql
CREATE TABLE regra_vigencia (
    regra_validacao_id  bigint   NOT NULL REFERENCES regra_validacao(id),
    crt                 smallint NOT NULL CHECK (crt IN (1, 2, 3, 4)),
    modelo              smallint NOT NULL CHECK (modelo IN (55, 65)),
    situacao            text     NOT NULL CHECK (situacao IN
                                     ('definida', 'implementacao_futura', 'incerta', 'nao_aplicavel',
                                      'sem_efeitos')),            -- sem_efeitos: migração 0006
    vigencia_inicio     date,    -- produção
    vigencia_fim        date,    -- exclusivo
    homologacao_inicio  date,
    trecho_id           bigint   REFERENCES trecho(id),   -- observação da NT que fundamenta a data
    PRIMARY KEY (regra_validacao_id, crt, modelo),
    CHECK ((situacao = 'definida') = (vigencia_inicio IS NOT NULL)),
    CHECK (vigencia_fim IS NULL OR vigencia_fim > vigencia_inicio)
);
```

- **Mapeamento explícito:** toda regra ingerida tem **as 8 linhas** (CRT 1, 2, 3, 4 × modelos 55, 65).
  Linha ausente é erro de ingestão, não "herda o padrão". Um teste de pipeline garante isso.
- `situacao` separa dois casos: a NT diz que **não há data** (`implementacao_futura`) ou o parser **não
  conseguiu determinar** a data (`incerta`, que equivale a `vigencia_incerta = true` e entra na fila de
  revisão).
- **CRT 2 (Simples, excesso de sublimite):** se a NT não citar o CRT 2 explicitamente, `situacao = 'incerta'`.
  O parser não estende ao CRT 2 uma data dada para "Simples Nacional" de forma genérica.
- **`nao_aplicavel`:** a regra não se aplica àquela combinação, por determinação expressa da NT. Não é
  "sem data": a exigência não existe ali. Primeiro caso: **CRT 4 (MEI) nas regras do grupo IBSCBS**, porque
  a NT 2026.005 v1.00, seção 2.3 (p. 7), diz que "o Simples Nacional - Microempreendedor Individual - MEI
  (CRT = 4) não deve informar o grupo IBSCBS". `trecho_id` aponta para esse trecho. Pertencer ao grupo
  é decidido pelo XPath do campo no leiaute da NT (ADR 0010, item 7). O validador **não
  exige** o grupo para CRT 4 (em vez de tratar a regra como pendente).
- **`sem_efeitos`** (migração 0006): a regra saiu da NT antes da data de produção prevista para aquela
  combinação. Não tem datas. A produção prevista e a versão que removeu a regra ficam na nota. Detalhes
  no ADR 0010, item 9.
- `CHECK ((situacao = 'definida') = (vigencia_inicio IS NOT NULL))` vale para todas as situações:
  `nao_aplicavel` e `sem_efeitos` também não têm data.
- **No chat**, a citação de uma regra de NT vem sempre acompanhada da situação da linha
  correspondente (ADR 0010, item 4).

### 3. Obrigatoriedade legal separada da vigência técnica

```sql
CREATE TABLE obrigatoriedade_emissao (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    documento_id    bigint   NOT NULL REFERENCES documento_fonte(id),  -- o ato (tipo = 'ato')
    trecho_id       bigint   NOT NULL REFERENCES trecho(id),            -- dispositivo citável
    modelo          smallint NOT NULL,
    crt             smallint NOT NULL CHECK (crt IN (1, 2, 3, 4)),
    condicao        text     NOT NULL DEFAULT 'geral'
                        CHECK (condicao IN ('geral', 'monofasica', 'nao_contribuinte_icms')),
    vigencia_inicio date     NOT NULL,      -- início da obrigatoriedade
    vigencia_fim    date,
    vigencia        daterange GENERATED ALWAYS AS (daterange(vigencia_inicio, vigencia_fim, '[)')) STORED
);
```

- O § 1º "optantes pelo Simples Nacional" vira linhas para **CRT 1, 2 e 4**, e o caput vira linhas para o
  CRT 3. *(Equivalência confirmada pelo especialista em 2026-11-28: o CRT 2, excesso de sublimite, e o
  MEI continuam optantes pelo Simples.)*
- As duas camadas podem dizer coisas diferentes para o mesmo CRT, e isso é esperado. Exemplo: o MEI
  (CRT 4) está **legalmente** obrigado a emitir o documento a partir de 01/03/2027 (camada legal), mas
  **tecnicamente** não informa o grupo IBSCBS (`regra_vigencia.situacao = 'nao_aplicavel'`).
- Quando um ato altera outro (o 7/2026 altera o 4/2026), o versionamento é feito pelo **trecho**, e
  não pela linha. Cada linha aponta para a redação que a fundamenta (`trecho_id`). A redação antiga do
  § 1º vale de `[31/07/2026, 13/11/2026)` e a nova de `[13/11/2026, ∞)`. A consulta "qual a
  obrigatoriedade na data D" filtra `trecho.vigencia @> D`, e `obrigatoriedade_emissao.vigencia_inicio`
  continua sendo o início da obrigação (por isso `vigencia_fim` fica nulo enquanto a obrigação não
  acaba). *(Revisto na implementação, 28/11/2026: encerrar a linha na data do ato alterador daria
  intervalo invertido, como 01/01/2027 até 13/11/2026.)* O histórico é preservado, e "mudar a data de
  referência muda a resposta". Detalhes no ADR 0011.

### 4. Quem usa o quê
- **Validador (Fase 3):** usa **só a vigência técnica** (`regra_vigencia`) pelo CRT e modelo do XML. É o
  que a SEFAZ aplica.
- **Chat (Fase 2):** a ferramenta devolve **as duas** vigências quando ambas existem para a mesma
  pergunta, e o system prompt manda mostrar as duas e **sinalizar a divergência** ("a lei obriga a partir
  de X, mas a rejeição técnica só entra em produção em Y" ou "ainda não tem data").
- **Eval:** perguntas `rt-003` e `rt-004` cobrem esse caso em duas datas de referência.

### 5. Requisito para o parser de NT
O texto **vermelho e riscado** nos PDFs das NTs é a redação removida naquela versão. O parser descarta
esse texto (detecção por cor do caractere + linha horizontal sobre a palavra, via pdfplumber). Se ele
fosse lido como texto normal, a regra misturaria a data antiga com a nova.

## Consequências
- Mais trabalho de ingestão: cada regra tem 8 linhas de vigência e cada inciso de ato vira linhas por CRT.
- Em troca, perguntas como "o Simples já é obrigado?" passam a ter uma resposta auditável, e a
  divergência fica explícita em vez de escondida.

## Decisões complementares (especialista, 28/11/2026)

- **Precisão da data:** quando a NT dá só o mês ou o ano ("01/2026", "a partir de 2027"), `inicio` é o
  primeiro dia do período e `precisao` registra `dia | mes | ano`. O chat respeita a precisão ao
  responder ("a partir de janeiro de 2026"), sem inventar dia.
- **Precedência para CRT 1/2/4:**
  1. uma NT específica posterior (ex.: NT 2026.005, Simples Nacional) que defina o CRT;
  2. sem definição, `implementacao_futura`;
  3. CRT 4 nas regras do grupo IBSCBS, `nao_aplicavel`.

  A NT 2026.005 é ingerida **antes** de gravar esses padrões.
- **"Somente deverá ser informado a partir de 2027/2033":** 1º/1 do ano, com `precisao = ano`,
  combinado com a vigência de cada CRT pela **maior** data. Não sobrescreve `implementacao_futura` nem
  `nao_aplicavel`.
- **Regras removidas entre versões** não somem: a vigência é encerrada na data de produção da versão
  que as removeu. Criadas, alteradas e removidas por versão ficam em `nt_diferenca` (migration 0005) e
  alimentam o diff do explorador de fontes.
- **Schema (migration 0005):**
  - `documento_fonte.escopo`: a chave de NT é número + escopo, como `nfe` para os modelos 55/65.
  - `regra_validacao.vigencia_inicio` passa a aceitar nulo.
  - Tabelas novas: `regra_vigencia` (com `precisao` e `fonte`), `obrigatoriedade_emissao` e `nt_diferenca`.
  - Sem início, a coluna gerada `vigencia` é **vazia**, não ilimitada.

## Convenção de intervalos: semiabertos `[início, fim)` (conferido em 28/11/2026)

Todas as vigências (trecho, regra_validacao, regra_vigencia, obrigatoriedade_emissao) são
`daterange(inicio, fim, '[)')`:

- **`inicio` é incluso.** É o primeiro dia de efeito.
- **`fim` é exclusivo.** É o primeiro dia **sem** efeito, e o último dia de efeito é `fim - 1`.
- **`fim` nulo** significa sem fim. **`inicio` nulo** (implementação futura) gera intervalo **vazio**.
- A consulta de vigência numa data é sempre `vigencia @> :data`.
- **Na virada não há dia com duas redações:** a anterior termina em `[…, D)` e a nova começa em `[D, …)`.

Exemplo conferido no banco: o 1º período dos 157 trechos da LC 214 que mudaram de inciso no art. 544,
III, é `[2026-01-01, 2026-01-14)`. Vale em 13/01/2026 e não vale em 14/01/2026: termina em
**13/01/2026 inclusive**, porque a LC 227 produz efeitos desde 14/01/2026.

Ao exibir datas para pessoas, o chat converte `fim` em "até `fim - 1`" (ex.: "de 1º/1/2026 a
13/1/2026").
