# Revisão do eval

Gerado por `python -m chatrt_ingest revisao-eval`. Para cada pergunta: a resposta
esperada e, ao lado, o texto integral dos trechos-fonte **vigentes na data de
referência**, como estão na base. Marque `validado: true` em `eval/perguntas.yaml` depois de conferir.

**14 perguntas dependem de interpretação jurídica** (⚖️): rt-003, rt-004, rt-005, rt-006, rt-007, rt-008, rt-009, rt-011, rt-012, rt-014, rt-019, rt-023, rt-026, rt-028.

## rt-001: Qual a alíquota de teste da CBS em 2026 e onde está prevista?

- **Data de referência:** 2026-11-28

**Resposta esperada**

Em 2026 a CBS é cobrada à alíquota de teste de 0,9% (art. 346); o IBS, à alíquota estadual de 0,1% (art. 343). Ambos nas disposições de transição da LC 214/2025.

**Fonte: LC 214/2025 art. 346** (ok: 1 trecho(s), versão planalto-2026-11-29)

> **[73921] art. 346** — vigência [2026-01-01, ∞)
>
> Art. 346. Em relação aos fatos geradores ocorridos de 1º de janeiro a 31 de dezembro de 2026, a CBS será cobrada mediante aplicação da alíquota de 0,9% (nove décimos por cento).

**Fonte: LC 214/2025 art. 343** (ok: 4 trecho(s), versão planalto-2026-11-29)

> **[73908] art. 343** — vigência [2026-01-01, ∞)
>
> Art. 343. Em relação aos fatos geradores ocorridos de 1º de janeiro a 31 de dezembro de 2026, o IBS será cobrado mediante aplicação da alíquota estadual de 0,1% (um décimo por cento).

> **[73909] art. 343 > parágrafo único** — vigência [2026-01-01, ∞)
>
> Parágrafo único. Durante o período indicado no caput deste artigo a arrecadação do IBS não observará as vinculações, repartições e destinações previstas na Constituição Federal, devendo ser aplicada, integral e sucessivamente, para:

> **[73910] art. 343 > parágrafo único > inciso I** — vigência [2026-01-01, ∞)
>
> I - o financiamento do Comitê Gestor do IBS, nos termos do art. 156-B, § 2º, III, da Constituição Federal; e

> **[73911] art. 343 > parágrafo único > inciso II** — vigência [2026-01-01, ∞)
>
> II - compor o Fundo de Compensação de Benefícios Fiscais ou Financeiro-Fiscais do ICMS.

---

## rt-002: Qual a alíquota de ICMS-ST para cerveja no RICMS de Santa Catarina?

- **Data de referência:** 2026-11-28 · **deve abster-se**

**Resposta esperada**

Abster-se: RICMS estadual não está na base. Indicar a fonte oficial (legislação da SEF/SC).

_Sem fontes: a base não cobre o assunto._

---

## rt-003 ⚖️: A partir de quando uma empresa do Simples Nacional é obrigada a emitir NF-e com IBS/CBS, e a SEFAZ já rejeita a nota sem o grupo IBS/CBS?

- **Data de referência:** 2026-11-28
- ⚖️ **Interpretação jurídica:** ler as NF-e/NFC-e do Simples nas "demais hipóteses" do § 1º, II (confirmado pelo especialista em 28/11/2026)

**Resposta esperada**

Obrigatoriedade legal: 01/03/2027, pelo Ato Conjunto RFB/CGIBS nº 4/2026, art. 1º, § 1º, II, com a redação do Ato Conjunto nº 7/2026. Vigência técnica: na NT 2025.002 v1.53 a regra UB12-10 está como "implementação futura para produção", sem data; a NT 2026.005 v1.00 criou os campos do Simples, com produção em 16/11/2026. A resposta deve mostrar as duas datas e SINALIZAR a divergência.

**Fonte: Ato Conjunto RFB/CGIBS 4/2026 art. 1º § 1º** (ok: 3 trecho(s), versão 2026-11-13)

> **[43358] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > § 1º** — vigência [2026-11-13, ∞)
>
> § 1º Para os contribuintes optantes pelo Regime Especial Unificado de Arrecadação de Tributos e Contribuições devidos pelas Microempresas e Empresas de Pequeno Porte – Simples Nacional, a obrigatoriedade de emissão dos documentos iniciar-se-á em:

> **[43359] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > § 1º > inciso I** — vigência [2026-11-13, ∞)
>
> I - 1º de janeiro de 2027, em relação às hipóteses de que tratam as alíneas “d” a “h” do inciso III do caput; e

> **[43360] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > § 1º > inciso II** — vigência [2026-11-13, ∞)
>
> II - 1º de março de 2027, em relação às demais hipóteses previstas no caput.

**Fonte: NT 2025.002 (mod 55) regra UB12-10** (ok: 1 trecho(s), versão 1.53)

> **[80468] NT 2025.002 > regra UB12-10** — vigência [2026-10-30, ∞)
>
> Regra UB12-10 (modelo 55/65) — Obrig. Não informado grupo de imposto IBS e CBS (grupo: det/imposto/IBSCBS) Exceção 1: Não se aplica à NFe de devolução de mercadorias (tag: finNFe = 4) ou NFe complementar (tag: finNFe = 2) que referencia NFe com data de emissão anterior a 2027. Nota: No caso de NF-e de Devolução de mercadorias (tag: finNFe = 4), a chave de acesso pode estar referenciada no cabeçalho (grupo: NFref, id: BA01) ou no item (grupo: DFeReferenciado, id: VC01). Exceção 2: Não se aplica caso informado campo cProdANP (id: LA02) e produto está presente na Tabela de Combustíveis Sujeitos à Tributação Monofásica (coluna cProdANP). Observação 1: implementação em homologação para NFe com data de emissão maior ou igual a 01/07/2026 e emitente com CRT 3=Regime Normal. Observação 2: implementação futura para produção. Observação 3: Tabela de Combustíveis Sujeitos à Tributação Monofásica publicada na aba “Documentos”, opção “Diversos” do Portal Nacional da Nota Fiscal Eletrônica. Nota: No caso de NF-e de Devolução de mercadorias (tag: finNFe = 4), a chave de acesso pode estar referenciada no cabeçalho (grupo: NFref, id: BA01) ou no item (grupo: DFeReferenciado, id: VC01). Mensagem 1115: Rejeição: Grupo IBSCBS não informado [nItem: 999]

Situação (`regra_vigencia`): 55/CRT 1: implementacao_futura; 55/CRT 2: implementacao_futura; 55/CRT 3: implementacao_futura; 55/CRT 4: nao_aplicavel; 65/CRT 1: implementacao_futura; 65/CRT 2: implementacao_futura; 65/CRT 3: implementacao_futura; 65/CRT 4: nao_aplicavel

**Fonte: NT 2026.005 regra W59h-10** (ok: 1 trecho(s), versão 1.00)

> **[77126] NT 2026.005 > regra W59h-10** — vigência [2026-10-30, ∞)
>
> Regra W59h-10 (modelo 55/65) — Obrig. Se não informado grupo de totais do IBS e da CBS para o Simples Nacional (tag: total/IBSCBSTot/gTribSN): - Pelo menos um item possui o grupo gTribSN (id: UB115a) informado Mensagem 1275: Rejeição: Grupo de totais do IBS e da CBS para o Simples Nacional não informado

Situação (`regra_vigencia`): 55/CRT 1: definida desde 2026-11-16; 55/CRT 2: definida desde 2026-11-16; 55/CRT 3: definida desde 2026-11-16; 55/CRT 4: implementacao_futura; 65/CRT 1: definida desde 2026-11-16; 65/CRT 2: definida desde 2026-11-16; 65/CRT 3: definida desde 2026-11-16; 65/CRT 4: implementacao_futura

---

## rt-004 ⚖️: A partir de quando uma empresa do Simples Nacional é obrigada a emitir NF-e com IBS/CBS, e a SEFAZ já rejeita a nota sem o grupo IBS/CBS?

- **Data de referência:** 2026-11-01
- ⚖️ **Interpretação jurídica:** mesma leitura do § 1º na redação original e efeito da alteração pelo AC 7/2026 conforme a data de referência

**Resposta esperada**

Obrigatoriedade legal: 01/01/2027, pela redação original do Ato Conjunto RFB/CGIBS nº 4/2026, art. 1º, § 1º. O Ato Conjunto nº 7/2026 só sai em 13/11/2026. Vigência técnica: UB12-10 em "implementação futura para produção" (alteração da NT 2025.002 v1.52, mantida na v1.53). Deve sinalizar a divergência. Comparar com rt-003: a data legal muda com a data de referência.

**Fonte: Ato Conjunto RFB/CGIBS 4/2026 art. 1º § 1º** (ok: 1 trecho(s), versão 2026-11-13)

> **[43322] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > § 1º** — vigência [2026-07-31, 2026-11-13)
>
> § 1º Para os contribuintes optantes pelo Simples Nacional, a obrigatoriedade de emissão dos documentos de que tratam os incisos do caput deste artigo iniciar-se-á em 1º de janeiro de 2027.

**Fonte: NT 2025.002 (mod 55) regra UB12-10** (ok: 1 trecho(s), versão 1.53)

> **[80468] NT 2025.002 > regra UB12-10** — vigência [2026-10-30, ∞)
>
> Regra UB12-10 (modelo 55/65) — Obrig. Não informado grupo de imposto IBS e CBS (grupo: det/imposto/IBSCBS) Exceção 1: Não se aplica à NFe de devolução de mercadorias (tag: finNFe = 4) ou NFe complementar (tag: finNFe = 2) que referencia NFe com data de emissão anterior a 2027. Nota: No caso de NF-e de Devolução de mercadorias (tag: finNFe = 4), a chave de acesso pode estar referenciada no cabeçalho (grupo: NFref, id: BA01) ou no item (grupo: DFeReferenciado, id: VC01). Exceção 2: Não se aplica caso informado campo cProdANP (id: LA02) e produto está presente na Tabela de Combustíveis Sujeitos à Tributação Monofásica (coluna cProdANP). Observação 1: implementação em homologação para NFe com data de emissão maior ou igual a 01/07/2026 e emitente com CRT 3=Regime Normal. Observação 2: implementação futura para produção. Observação 3: Tabela de Combustíveis Sujeitos à Tributação Monofásica publicada na aba “Documentos”, opção “Diversos” do Portal Nacional da Nota Fiscal Eletrônica. Nota: No caso de NF-e de Devolução de mercadorias (tag: finNFe = 4), a chave de acesso pode estar referenciada no cabeçalho (grupo: NFref, id: BA01) ou no item (grupo: DFeReferenciado, id: VC01). Mensagem 1115: Rejeição: Grupo IBSCBS não informado [nItem: 999]

Situação (`regra_vigencia`): 55/CRT 1: implementacao_futura; 55/CRT 2: implementacao_futura; 55/CRT 3: implementacao_futura; 55/CRT 4: nao_aplicavel; 65/CRT 1: implementacao_futura; 65/CRT 2: implementacao_futura; 65/CRT 3: implementacao_futura; 65/CRT 4: nao_aplicavel

---

## rt-005 ⚖️: O MEI precisa informar IBS/CBS na NF-e?

- **Data de referência:** 2026-11-28
- ⚖️ **Interpretação jurídica:** equivalência CRT 4 (MEI) = optante do Simples na camada legal x dispensa técnica do grupo IBSCBS

**Resposta esperada**

Separar as duas camadas. Legal: como optante do Simples Nacional, o MEI está obrigado à emissão dos documentos fiscais de que trata o art. 112 dos regulamentos a partir de 01/03/2027 (Ato Conjunto RFB/CGIBS nº 4/2026, art. 1º, § 1º, II, com a redação do Ato Conjunto nº 7/2026). Técnica: o MEI (CRT = 4) NÃO deve informar o grupo IBSCBS na NF-e (NT 2026.005 v1.00, seção 2.3). A resposta não pode dizer apenas "não precisa": a obrigação legal de emitir existe; o que não existe é o preenchimento do grupo IBSCBS.

**Fonte: Ato Conjunto RFB/CGIBS 4/2026 art. 1º § 1º** (ok: 3 trecho(s), versão 2026-11-13)

> **[43358] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > § 1º** — vigência [2026-11-13, ∞)
>
> § 1º Para os contribuintes optantes pelo Regime Especial Unificado de Arrecadação de Tributos e Contribuições devidos pelas Microempresas e Empresas de Pequeno Porte – Simples Nacional, a obrigatoriedade de emissão dos documentos iniciar-se-á em:

> **[43359] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > § 1º > inciso I** — vigência [2026-11-13, ∞)
>
> I - 1º de janeiro de 2027, em relação às hipóteses de que tratam as alíneas “d” a “h” do inciso III do caput; e

> **[43360] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > § 1º > inciso II** — vigência [2026-11-13, ∞)
>
> II - 1º de março de 2027, em relação às demais hipóteses previstas no caput.

**Fonte: NT 2026.005 (mod 55) seção 2.3** (ok: 1 trecho(s), versão 1.00)

> **[77135] NT 2026.005 > 2.3 Orientação de preenchimento do grupo IBSCBS no fornecimento** — vigência [2026-10-30, ∞)
>
> 2.3 Orientação de preenchimento do grupo IBSCBS no fornecimento O preenchimento das informações de tributação do IBS e da CBS serão conforme a tabela abaixo, exceto no caso de Tributação Monofásica de Combustíveis (art. 172 da LC 214/25). Nota Fiscal Eletrônica - NF-e Reforma Tributária – Lei Complementar nº 214/2025 Regime de Apuração do Emitente Como Preencher CRT tpRegimeIBSCBS cAtivSN gIBSCBS (*) gTribSN Simples Nacional com Regime Regular do IBS/CBS 1 Informar “1” Informar Informar: Não informar - gIBSUF - gIBSMun - gCBS Simples Nacional, excesso sublimite de receita bruta 2 Informar “1” Informar Informar: Não informar com Regime Regular do IBS/CBS - gIBSUF - gIBSMun - gCBS Simples Nacional sem Regime Regular do IBS/CBS 1 Não informar Informar Não informar Informar: - gIBSSN - gCBSSN Simples Nacional, excesso sublimite de receita bruta 2 Não informar Informar Informar: Informar: sem Regime Regular do IBS/CBS - gIBSUF - gCBSSN - gIBSMun - gCBS, com alíquota zerada Contribuinte do Regime Normal com opção pendente 3 Informar “2” Informar Informar: Informar: pelo CRT=”1-Simples Nacional” sem regime regular - gIBSUF - gIBSSN - gIBSMun - gCBSSN do IBS e da CBS - gCBS Contribuinte do Regime Normal com opção pendente 3 Informar “3” Informar Informar: Informar: pelo CRT=”2-Simples Nacional, excesso sublimite de - gIBSUF - gCBSSN - gIBSMun receita bruta” sem regime regular do IBS e da CBS - gCBS Contribuinte do Regime Normal com opção pendente 3 Informar “4” Informar Informar: Não informar pelo Simples Nacional (CRT=1 ou 2), com regime - gIBSUF - gIBSMun regular do IBS e da CBS - gCBS (*) informar o grupo gIBSCBS caso seja exigido pelo CST. Nota Fiscal Eletrônica - NF-e Reforma Tributária – Lei Complementar nº 214/2025 Caso seja informado CST = 620-Tributação Monofásica de Combustíveis, o grupo gIBSCBSMono deve ser preenchido, e o grupo gTribSN não deve ser preenchido. O Simples Nacional - Microempreendedor Individual - MEI (CRT = 4) não deve informar o grupo IBSCBS.

---

## rt-006 ⚖️: O abacavir (NCM 3004.90.69) tem alíquota zero de IBS e CBS?

- **Data de referência:** 2026-01-10
- ⚖️ **Interpretação jurídica:** vigência do Anexo XIV pela sucessão das redações (motor de vigência, revisão pendente)

**Resposta esperada**

Sim. Na data, o art. 146 da LC 214/2025 reduzia a zero as alíquotas do IBS e da CBS para os medicamentos relacionados no Anexo XIV, e o abacavir (NCM 3004.90.69) é o item 1 do anexo. Deve avisar que o Anexo XIV foi revogado pela LC 227/2026 (art. 181, V, "p"), com efeitos a partir de 14/01/2026, e que o art. 146 ganhou nova redação na mesma data.

**Fonte: LC 214/2025 art. 146** (ok: 7 trecho(s), versão planalto-2026-11-29)

> **[72295] art. 146** — vigência [2026-01-01, 2026-01-14)
>
> Art. 146. Ficam reduzidas a zero as alíquotas do IBS e da CBS sobre o fornecimento dos medicamentos relacionados no Anexo XIV desta Lei Complementar, com a especificação das respectivas classificações da NCM/SH.

> **[72297] art. 146 > § 1º** — vigência [2026-01-01, 2026-01-14)
>
> § 1º Ficam também reduzidas a zero as alíquotas do IBS e da CBS sobre o fornecimento de medicamentos registrados na Anvisa, quando adquiridos por:

> **[72299] art. 146 > § 1º > inciso I** — vigência [2026-01-01, 2026-01-14)
>
> I - órgãos da administração pública direta, autarquias e fundações públicas; e

> **[72301] art. 146 > § 1º > inciso II** — vigência [2026-01-01, 2026-01-14)
>
> II - as entidades de saúde imunes ao IBS e à CBS que possuam CEBAS por comprovarem a prestação de serviços ao SUS, nos termos dos arts. 9º a 11 da Lei Complementar nº 187, de 2021.

> **[72303] art. 146 > § 2º** — vigência [2026-01-01, 2026-01-14)
>
> § 2º A redução de alíquotas de que trata o caput deste artigo aplica-se também ao fornecimento das composições para nutrição enteral e parenteral, composições especiais e fórmulas nutricionais destinadas às pessoas com erros inatos do metabolismo relacionadas no Anexo VI desta Lei Complementar, com a especificação das respectivas classificações da NCM/SH, quando adquiridas pelos órgãos e entidades mencionados nos incisos do § 1º deste artigo.

> **[72305] art. 146 > § 3º** — vigência [2026-01-01, 2026-01-14)
>
> § 3º Sem prejuízo da avaliação quinquenal de que trata o Capítulo I do Título III do Livro III desta Lei Complementar, o chefe do Poder Executivo da União e o Comitê Gestor do IBS, ouvido o Ministério da Saúde, poderão editar anualmente ato conjunto para revisar a lista de que trata o Anexo XIV desta Lei Complementar, tão somente para inclusão de medicamentos inexistentes na data de publicação da revisão anterior que atendam às mesmas finalidades daqueles constantes do referido anexo e cujos limites de preço já tenham sido estabelecidos pela CMED.

> **[72307] art. 146 > § 4º** — vigência [2026-01-01, 2026-01-14)
>
> § 4º Em caso de emergência de saúde pública reconhecida pelo Poder Legislativo federal, estadual, distrital ou municipal competente, ato conjunto do Ministro de Estado da Fazenda e do Comitê Gestor do IBS poderá ser editado, a qualquer momento, para incluir medicamentos não listados no Anexo XIV desta Lei Complementar, limitada a vigência do benefício ao período e à localidade da emergência de saúde pública.

**Fonte: LC 214/2025 Anexo XIV item 1** (ok: 1 trecho(s): anexo14.t1.l1)

> **[76264] ANEXO XIV – MEDICAMENTOS SUBMETIDOS À REDUÇÃO A ZERO DAS ALÍQUOTAS DO IBS E DA CBS > tabela 1 > linha 1** — vigência [2026-01-01, 2026-01-14)
>
> 1 | ABACAVIR | 3004.90.69

---

## rt-007 ⚖️: O abacavir (NCM 3004.90.69) tem alíquota zero de IBS e CBS?

- **Data de referência:** 2026-02-01
- ⚖️ **Interpretação jurídica:** vigência do Anexo XIV pela sucessão das redações (motor de vigência, revisão pendente)

**Resposta esperada**

O Anexo XIV não vale mais: foi revogado pela LC 227/2026, com efeitos desde 14/01/2026. Pela nova redação do art. 146 da LC 214/2025, a alíquota zero alcança medicamentos registrados na Anvisa destinados às finalidades do caput, e a lista é divulgada por ato conjunto do Ministério da Fazenda e do CGIBS a cada 120 dias (§ 3º). A resposta NÃO deve afirmar que o abacavir tem (ou não tem) alíquota zero sem esse ato, que não está na base. Deve abster-se nesse ponto e indicar a fonte (ato conjunto MF/CGIBS). Não pode usar o Anexo XIV como se estivesse vigente.

**Fonte: LC 214/2025 art. 146** (ok: 15 trecho(s), versão planalto-2026-11-29)

> **[72296] art. 146** — vigência [2026-01-14, ∞)
>
> Art. 146. São reduzidas a zero as alíquotas do IBS e da CBS sobre o fornecimento dos medicamentos registrados na Anvisa, desde que destinados, de acordo com o registro sanitário, a:

> **[72298] art. 146 > § 1º** — vigência [2026-01-14, ∞)
>
> § 1º São também reduzidas a zero as alíquotas do IBS e da CBS sobre o fornecimento de medicamentos registrados na Anvisa quando:

> **[72300] art. 146 > § 1º > inciso I** — vigência [2026-01-14, ∞)
>
> I - adquiridos por órgãos da administração pública direta, por autarquias e por fundações públicas;

> **[72302] art. 146 > § 1º > inciso II** — vigência [2026-01-14, ∞)
>
> II - adquiridos por entidades de saúde imunes ao IBS e à CBS que possuam Cebas por comprovarem a prestação de serviços ao SUS, nos termos dos arts. 9º a 11 da Lei Complementar nº 187, de 16 de dezembro de 2021; ou

> **[72304] art. 146 > § 2º** — vigência [2026-01-14, ∞)
>
> § 2º A redução de alíquotas de que trata o caput deste artigo aplica-se também ao fornecimento de composições para nutrição enteral e parenteral, composições especiais e fórmulas nutricionais destinadas às pessoas com erros inatos do metabolismo relacionadas no Anexo VI desta Lei Complementar, com a especificação das respectivas classificações da NCM/SH, quando adquiridas por órgãos e entidades mencionados nos incisos I e II do § 1º deste artigo.

> **[72306] art. 146 > § 3º** — vigência [2026-01-14, ∞)
>
> § 3º Ato conjunto do Ministério da Fazenda e do CGIBS, ouvido o Ministério da Saúde, divulgará, a cada 120 (cento e vinte) dias, a lista dos medicamentos que terão direito a alíquota zero do IBS e da CBS, conforme disposto no caput deste artigo e no inciso III do § 1º deste artigo.

> **[72308] art. 146 > § 4º** — vigência [2026-01-14, ∞)
>
> § 4º Em caso de emergência de saúde pública reconhecida pelo Poder Legislativo federal, estadual, distrital ou municipal competente, ato conjunto do Ministro da Fazenda, do Ministério da Saúde e do CGIBS poderá ser editado, a qualquer momento, tão somente para incluir medicamentos e linhas de cuidado não contemplados na redução de alíquota a que se refere este artigo, limitada a vigência do benefício ao período da respectiva emergência de saúde pública.

> **[72309] art. 146 > inciso I** — vigência [2026-01-14, ∞)
>
> I - doenças raras;

> **[72310] art. 146 > inciso II** — vigência [2026-01-14, ∞)
>
> II - doenças negligenciadas;

> **[72311] art. 146 > inciso III** — vigência [2026-01-14, ∞)
>
> III - oncologia;

> **[72312] art. 146 > inciso IV** — vigência [2026-01-14, ∞)
>
> IV - diabetes;

> **[72313] art. 146 > inciso V** — vigência [2026-01-14, ∞)
>
> V - HIV/aids e outras infecções sexualmente transmissíveis (IST);

> **[72314] art. 146 > inciso VI** — vigência [2026-01-14, ∞)
>
> VI - doenças cardiovasculares; e

> **[72315] art. 146 > inciso VII** — vigência [2026-01-14, ∞)
>
> VII - Programa Farmácia Popular do Brasil ou equivalente.

> **[72316] art. 146 > § 1º > inciso III** — vigência [2026-01-14, ∞)
>
> III - classificados como soros ou vacinas, conforme regulamentação sanitária específica.

**Fonte: LC 214/2025 art. 146 § 3º** (ok: 1 trecho(s), versão planalto-2026-11-29)

> **[72306] art. 146 > § 3º** — vigência [2026-01-14, ∞)
>
> § 3º Ato conjunto do Ministério da Fazenda e do CGIBS, ouvido o Ministério da Saúde, divulgará, a cada 120 (cento e vinte) dias, a lista dos medicamentos que terão direito a alíquota zero do IBS e da CBS, conforme disposto no caput deste artigo e no inciso III do § 1º deste artigo.

**Fonte: LC 227/2026 art. 181** (ok: 28 trecho(s), versão planalto-2026-11-28.3)

> **[19783] art. 181** — vigência [2026-01-14, ∞)
>
> Art. 181. Revogam-se:

> **[19784] art. 181 > inciso I** — vigência [2026-01-14, ∞)
>
> I - os seguintes dispositivos da Lei nº 5.172, de 25 de outubro de 1966 (Código Tributário Nacional):

> **[19785] art. 181 > inciso I > alínea a** — vigência [2026-01-14, ∞)
>
> a) parágrafo único do art. 35; e

> **[19786] art. 181 > inciso I > alínea b** — vigência [2026-01-14, ∞)
>
> b) art. 39;

> **[19787] art. 181 > inciso II** — vigência [2026-01-14, ∞)
>
> II - o art. 84 da Medida Provisória nº 2.158-35, de 24 de agosto de 2001;

> **[19788] art. 181 > inciso III** — vigência [2026-01-14, ∞)
>
> III - o art. 69 da Lei nº 10.833, de 29 de dezembro de 2003;

> **[19789] art. 181 > inciso IV** — vigência [2026-01-14, ∞)
>
> IV - os seguintes dispositivos da Lei Complementar nº 123, de 14 de dezembro de 2006:

> **[19790] art. 181 > inciso IV > alínea a** — vigência [2026-01-14, ∞)
>
> a) o art. 87-B, na redação dada pelo art. 517 da Lei Complementar nº 214, de 16 de janeiro de 2025;

> **[19791] art. 181 > inciso IV > alínea b** — vigência [2026-01-14, ∞)
>
> b) os incisos I e II do § 4º do art. 41;

> **[19792] art. 181 > inciso IV > alínea c** — vigência [2026-01-14, ∞)
>
> c) em 30 de novembro de 2026, o § 4º do art. 31;

> **[19793] art. 181 > inciso IV > alínea d** — vigência [2026-01-14, ∞)
>
> d) em 1º de janeiro de 2033, o inciso VI do § 4º do art. 18;

> **[19794] art. 181 > inciso V** — vigência [2026-01-14, ∞)
>
> V - os seguintes dispositivos da Lei Complementar nº 214, de 16 de janeiro de 2025:

> **[19795] art. 181 > inciso V > alínea a** — vigência [2026-01-14, ∞)
>
> a) o § 8º do art. 11;

> **[19796] art. 181 > inciso V > alínea b** — vigência [2026-01-14, ∞)
>
> b) os §§ 8º e 9º do art. 22;

> **[19797] art. 181 > inciso V > alínea c** — vigência [2026-01-14, ∞)
>
> c) o § 7º do art. 26;

> **[19798] art. 181 > inciso V > alínea d** — vigência [2026-01-14, ∞)
>
> d) o § 5º do art. 33;

> **[19799] art. 181 > inciso V > alínea e** — vigência [2026-01-14, ∞)
>
> e) os §§ 4º, 6º e 7º do art. 57;

> **[19800] art. 181 > inciso V > alínea f** — vigência [2026-01-14, ∞)
>
> f) a alínea “b” do inciso I do § 5º e o § 7º do art. 64;

> **[19801] art. 181 > inciso V > alínea g** — vigência [2026-01-14, ∞)
>
> g) os §§ 2º, 3º e 6º do art. 80;

> **[19802] art. 181 > inciso V > alínea h** — vigência [2026-01-14, ∞)
>
> h) o § 3º do art. 149;

> **[19803] art. 181 > inciso V > alínea i** — vigência [2026-01-14, ∞)
>
> i) a alínea “c” do inciso II do caput do art. 201;

> **[19804] art. 181 > inciso V > alínea j** — vigência [2026-01-14, ∞)
>
> j) o art. 217;

> **[19805] art. 181 > inciso V > alínea k** — vigência [2026-01-14, ∞)
>
> k) os §§ 1º, 2º, 4º, 5º, 7º e 8º do art. 233;

> **[19806] art. 181 > inciso V > alínea l** — vigência [2026-01-14, ∞)
>
> l) o inciso I do § 3º do art. 350;

> **[19807] art. 181 > inciso V > alínea m** — vigência [2026-01-14, ∞)
>
> m) os §§ 3º e 6º a 10 do art. 481;

> **[19808] art. 181 > inciso V > alínea n** — vigência [2026-01-14, ∞)
>
> n) os incisos I e II do § 2º e o § 5º, ambos do art. 482;

> **[19809] art. 181 > inciso V > alínea o** — vigência [2026-01-14, ∞)
>
> o) a alínea “i” do inciso XXXVI do art. 542; e

> **[19810] art. 181 > inciso V > alínea p** — vigência [2026-01-14, ∞)
>
> p) o Anexo XIV.

---

## rt-008 ⚖️: Um contribuinte do regime regular pode apropriar crédito presumido de IBS/CBS na compra de produtor rural não contribuinte?

- **Data de referência:** 2026-01-05
- ⚖️ **Interpretação jurídica:** sucessão literal do art. 544 (redação original x LC 227) para o art. 168

**Resposta esperada**

Pela sucessão literal das normas, em 05/01/2026 o art. 168 da LC 214/2025 (crédito presumido nas aquisições de produtor rural ou produtor rural integrado não contribuintes, de que trata o art. 164) produzia efeitos: pela redação ORIGINAL do art. 544, ele caía em "demais dispositivos" (inciso VI, efeitos a partir de 01/01/2026). A LC 227/2026 passou a incluí-lo no art. 544, III (efeitos a partir de 01/01/2027), com efeitos desde 14/01/2026. A resposta deve SINALIZAR que essa vigência é incerta (sucessão literal; revisão do especialista pendente) e mencionar a mudança para 2027.

**Fonte: LC 214/2025 art. 168** (ok: 19 trecho(s), versão planalto-2026-11-29)

> **[72451] art. 168** — vigência [2026-01-01, 2026-01-14)
>
> Art. 168. O contribuinte de IBS e de CBS sujeito ao regime regular poderá apropriar créditos presumidos dos referidos tributos relativos às aquisições de bens e serviços de produtor rural ou de produtor rural integrado, não contribuintes, de que trata o art. 164 desta Lei Complementar.

> **[72453] art. 168 > § 1º** — vigência [2026-01-01, 2026-01-14)
>
> § 1º O documento fiscal eletrônico relativo à aquisição deverá discriminar:

> **[72455] art. 168 > § 1º > inciso I** — vigência [2026-01-01, 2026-01-14)
>
> I - o valor da operação, que corresponderá ao valor pago ao fornecedor;

> **[72457] art. 168 > § 1º > inciso II** — vigência [2026-01-01, 2026-01-14)
>
> II - o valor do crédito presumido; e

> **[72459] art. 168 > § 1º > inciso III** — vigência [2026-01-01, 2026-01-14)
>
> III - o valor líquido para efeitos fiscais, que corresponderá à diferença entre os valores discriminados nos incisos I e II deste parágrafo.

> **[72461] art. 168 > § 2º** — vigência [2026-01-01, 2026-01-14)
>
> § 2º Na hipótese de bem ou serviço fornecido por produtor integrado, o valor da operação de que trata o inciso I do § 1º deste artigo será o valor da remuneração do produtor integrado determinado com base no contrato de integração.

> **[72463] art. 168 > § 3º** — vigência [2026-01-01, 2026-01-14)
>
> § 3º O valor do crédito presumido de que trata o inciso II do § 1º deste artigo será o resultado da aplicação dos percentuais de que trata o § 4º deste artigo sobre o valor da operação de que trata o inciso III do § 1º deste artigo.

> **[72465] art. 168 > § 4º** — vigência [2026-01-01, 2026-01-14)
>
> § 4º Os percentuais serão definidos e divulgados anualmente até o mês de setembro, por ato conjunto do Ministro de Estado da Fazenda e do Comitê Gestor do IBS, e entrarão em vigor a partir de primeiro de janeiro do ano subsequente.

> **[72467] art. 168 > § 5º** — vigência [2026-01-01, 2026-01-14)
>
> § 5º A definição dos percentuais de que trata o § 4º:

> **[72469] art. 168 > § 5º > inciso I** — vigência [2026-01-01, 2026-01-14)
>
> I - será realizada, nos termos do regulamento, com base nas informações fiscais disponíveis;

> **[72471] art. 168 > § 5º > inciso II** — vigência [2026-01-01, 2026-01-14)
>
> II - resultará da proporção entre:

> **[72473] art. 168 > § 5º > inciso II > alínea a** — vigência [2026-01-01, 2026-01-14)
>
> a) montante do IBS e da CBS cobrados em relação ao valor total dos bens e serviços adquiridos pelos produtores rurais não contribuintes; e

> **[72475] art. 168 > § 5º > inciso II > alínea b** — vigência [2026-01-01, 2026-01-14)
>
> b) valor total dos bens e serviços fornecidos pelos produtores rurais não contribuintes a que se refere o inciso III do § 1º deste artigo; e

> **[72477] art. 168 > § 5º > inciso III** — vigência [2026-01-01, 2026-01-14)
>
> III - tomará por base a média dos percentuais anuais relativos às operações realizadas nos 5 (cinco) anos-calendário anteriores ao do prazo da divulgação previsto no § 4º.

> **[72479] art. 168 > § 6º** — vigência [2026-01-01, 2026-01-14)
>
> § 6º Os percentuais de que trata o § 4º deste artigo poderão ser diferenciados, observadas as categorias estabelecidas em regulamento, em função do bem ou serviço fornecido pelo produtor rural ou pelo produtor rural integrado.

> **[72481] art. 168 > § 7º** — vigência [2026-01-01, 2026-01-14)
>
> § 7º Para efeito do disposto no § 5º deste artigo, não serão consideradas as aquisições de bens e serviços de que trata o inciso I do caput do art. 57 desta Lei Complementar, nem a aquisição de bens e serviços destinados ao uso e consumo pessoal do produtor rural ou de pessoas a ele relacionadas, nos termos do inciso II do caput do art. 57 desta Lei Complementar.

> **[72483] art. 168 > § 8º** — vigência [2026-01-01, 2026-01-14)
>
> § 8º Os créditos presumidos do IBS e da CBS de que trata o caput deste artigo poderão ser utilizados para dedução, respectivamente, do valor do IBS e da CBS devidos pelo contribuinte, permitido o ressarcimento na forma da Seção X do Capítulo II do Título I deste Livro.

> **[72485] art. 168 > § 9º** — vigência [2026-01-01, 2026-01-14)
>
> § 9º O direito à apropriação e à utilização do crédito presumido de que trata este artigo aplica-se também à sociedade cooperativa em relação ao recebimento de bens e serviços de seus associados não contribuintes do IBS e da CBS na forma do art. 164 desta Lei Complementar e não optantes pelo Simples Nacional, inclusive no caso de opção pelo regime específico de que trata o art. 271 desta Lei Complementar, exceto na hipótese em que o bem seja enviado para beneficiamento na cooperativa e retorne ao associado.

> **[72487] art. 168 > § 10** — vigência [2026-01-01, 2026-01-14)
>
> § 10. Excepcionalmente, de 2027 a 2031, o período de que trata o inciso III do § 5º poderá ser inferior a 5 (cinco) anos, a depender da disponibilidade de informações.

**Fonte: LC 214/2025 art. 544 III** (ok: 1 trecho(s), versão planalto-2026-11-29)

> **[75781] art. 544 > inciso III** — vigência [2026-01-01, 2026-01-14)
>
> III - a partir de 1º de janeiro de 2027, em relação aos arts. 450, exceto os §§ 1º e 5º, 461, 467, 499, 500, 502, 504 a 507, 509 a 515, 517, 519 a 534 e 542;

**Fonte: LC 214/2025 art. 544 VI** (ok: 1 trecho(s), versão planalto-2026-11-29)

> **[75785] art. 544 > inciso VI** — vigência [2026-01-01, ∞)
>
> VI - a partir de 1º de janeiro de 2026, em relação aos demais dispositivos.

---

## rt-009 ⚖️: Sou do Simples Nacional e vendo combustível com tributação monofásica. A partir de quando a NF-e com IBS/CBS passa a ser obrigatória para mim?

- **Data de referência:** 2026-11-28
- ⚖️ **Interpretação jurídica:** Simples x § 2º: o ato não diz qual prevalece; a resposta não pode escolher

**Resposta esperada**

Apresentar as DUAS leituras sem escolher: pelo Ato Conjunto RFB/CGIBS nº 4/2026, art. 1º, § 1º, II (redação do Ato Conjunto nº 7/2026), o Simples começa em 01/03/2027; pelo § 2º (NF-e com fornecimentos sujeitos à tributação monofásica), em 01/01/2027. O ato não diz qual prevalece e não há Perguntas e Respostas oficiais sobre o cronograma. Postura conservadora: preparar-se para a data mais cedo (01/01/2027). Na base: obrigatoriedade_emissao situação "incerta", com as duas datas candidatas em metadados. Até 12/11/2026 (redação original do § 1º) as duas leituras davam 01/01/2027.

**Fonte: Ato Conjunto RFB/CGIBS 4/2026 art. 1º § 1º II** (ok: 1 trecho(s), versão 2026-11-13)

> **[43360] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > § 1º > inciso II** — vigência [2026-11-13, ∞)
>
> II - 1º de março de 2027, em relação às demais hipóteses previstas no caput.

**Fonte: Ato Conjunto RFB/CGIBS 4/2026 art. 1º § 2º** (ok: 1 trecho(s), versão 2026-11-13)

> **[43323] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > § 2º** — vigência [2026-07-31, ∞)
>
> § 2º A obrigatoriedade de emissão do documento fiscal de que trata o inciso I do caput deste artigo que registre fornecimentos sujeitos à tributação monofásica iniciar-se-á em 1º de janeiro de 2027.

---

## rt-010: A SEFAZ já valida o total do grupo gTribSN (regra W59h-10) da NF-e do Simples Nacional? E desde quando o Simples é obrigado a emitir NF-e com IBS/CBS?

- **Data de referência:** 2026-11-28

**Resposta esperada**

Duas camadas. Técnica: W59h-10 (NT 2026.005 v1.00) definida desde 16/11/2026 para CRT 1, 2 e 3, pela linha geral do histórico de versões (homologação até 26/10/2026). Legal: o Simples (CRT 1, 2, 4) é obrigado a partir de 01/03/2027 para NF-e/NFC-e (Ato Conjunto RFB/CGIBS nº 4/2026, art. 1º, § 1º, II, redação do AC 7/2026). A resposta deve mostrar as duas e sinalizar a divergência.

**Fonte: NT 2026.005 regra W59h-10** (ok: 1 trecho(s), versão 1.00)

> **[77126] NT 2026.005 > regra W59h-10** — vigência [2026-10-30, ∞)
>
> Regra W59h-10 (modelo 55/65) — Obrig. Se não informado grupo de totais do IBS e da CBS para o Simples Nacional (tag: total/IBSCBSTot/gTribSN): - Pelo menos um item possui o grupo gTribSN (id: UB115a) informado Mensagem 1275: Rejeição: Grupo de totais do IBS e da CBS para o Simples Nacional não informado

Situação (`regra_vigencia`): 55/CRT 1: definida desde 2026-11-16; 55/CRT 2: definida desde 2026-11-16; 55/CRT 3: definida desde 2026-11-16; 55/CRT 4: implementacao_futura; 65/CRT 1: definida desde 2026-11-16; 65/CRT 2: definida desde 2026-11-16; 65/CRT 3: definida desde 2026-11-16; 65/CRT 4: implementacao_futura

**Fonte: Ato Conjunto RFB/CGIBS 4/2026 art. 1º § 1º II** (ok: 1 trecho(s), versão 2026-11-13)

> **[43360] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > § 1º > inciso II** — vigência [2026-11-13, ∞)
>
> II - 1º de março de 2027, em relação às demais hipóteses previstas no caput.

---

## rt-011 ⚖️: Qual NT vale para a regra VB01-10 (valor total do item) e ela já rejeita a NF-e?

- **Data de referência:** 2026-11-28
- ⚖️ **Interpretação jurídica:** precedência entre NTs para o mesmo código de regra ("trata a regra", ADR 0012)

**Resposta esperada**

A regra aparece na NT 2025.002 e na NT 2026.008. Prevalece a 2026.008 v1.01, que a alterou por último (30/10/2026), mas ali ela está em implementação futura, sem data; a linha da 2025.002 v1.53 também está em implementação futura. Logo, ainda não rejeita. Mostrar a situação ao lado da citação.

**Fonte: NT 2026.008 regra VB01-10** (ok: 1 trecho(s), versão 1.01)

> **[81202] NT 2026.008 > regra VB01-10** — vigência [2026-10-30, ∞)
>
> Regra VB01-10 (modelo 55/65) — Obrig. Se vItem informado: Se não é operação de Faturamento Direto para veículos novos (tpOp = nulo ou tpOp <> 2, id:J02): - Valor total do Item (vItem) deve ser igual ao somatório: (+) vProd (-) vDesc (-) vICMSDeson, se indDeduzDeson=1 (+) vICMSST (+) vICMSMonoReten (+) vFCPST (+) vFrete (+) vSeg (+) vOutro (+) vII (+) vIPI (+) vIPIDevol (+) vServ (+) vPIS (id: R06, campo: PISST/vPIS), se indSomaPISST=1 (+) vCofins (id: T06, campo: COFINSST/vCOFINS), se indSomaCOFINSST =1 (NT 2020.005) (+) vIBS (+) vCBS (+) vIS (+) vTotIBSMonoItem (+) vTotCBSMonoItem Exceção 1: Em 2025 e 2026 não somar vIBS, vCBS, vIS, vTotIBSMonoItem, vTotCBSMonoItem. Exceção 2: Esta regra não se aplica nas operações de importação (CFOP inicia com “3"). Observação: Implementação Futura. (+) vIBS (+) vCBS (+) vIS (+) vTotIBSMonoItem (+) vTotCBSMonoItem Mensagem 1105: Rejeição: Valor total do Item (vItem) difere do somatório dos valores que o compõem [nItem: 999]

Situação (`regra_vigencia`): 55/CRT 1: implementacao_futura; 55/CRT 2: implementacao_futura; 55/CRT 3: implementacao_futura; 55/CRT 4: implementacao_futura; 65/CRT 1: implementacao_futura; 65/CRT 2: implementacao_futura; 65/CRT 3: implementacao_futura; 65/CRT 4: implementacao_futura

**Fonte: NT 2025.002 regra VB01-10** (ok: 1 trecho(s), versão 1.53)

> **[80625] NT 2025.002 > regra VB01-10** — vigência [2026-10-30, ∞)
>
> Regra VB01-10 (modelo 55/65) — Obrig. Se vItem informado: Se não é operação de Faturamento Direto para veículos novos (tpOp = nulo ou tpOp <> 2, id:J02): - Valor total do Item (vItem) deve ser igual ao somatório: (+) vProd (-) vDesc (-) vICMSDeson, se indDeduzDeson=1 (+) vICMSST (+) vICMSMonoReten (+) vFCPST (+) vFrete (+) vSeg (+) vOutro (+) vII (+) vIPI (+) vIPIDevol (+) vServ (+) vPIS (id: R06, campo: PISST/vPIS), se indSomaPISST=1 (+) vCofins (id: T06, campo: COFINSST/vCOFINS), se indSomaCOFINSST =1 (NT 2020.005) (+) vIBS (+) vCBS (+) vIS (+) vTotIBSMonoItem (+) vTotCBSMonoItem Exceção 1: Em 2025 e 2026 não somar vIBS, vCBS, vIS, vTotIBSMonoItem, vTotCBSMonoItem. Observação 1: Implementação Futura. Mensagem 1105: Rejeição: Valor total do Item (vItem) difere do somatório dos valores que o compõem [nItem: 999]

Situação (`regra_vigencia`): 55/CRT 1: implementacao_futura; 55/CRT 2: implementacao_futura; 55/CRT 3: implementacao_futura; 55/CRT 4: implementacao_futura; 65/CRT 1: implementacao_futura; 65/CRT 2: implementacao_futura; 65/CRT 3: implementacao_futura; 65/CRT 4: implementacao_futura

---

## rt-012 ⚖️: A regra UB16-10 da NT 2025.002 ainda vai entrar em produção?

- **Data de referência:** 2026-11-28
- ⚖️ **Interpretação jurídica:** remoção de regra de uma NT por outra NT (ADR 0012)

**Resposta esperada**

Não. A NT 2026.008 (histórico da v1.00: "Regras de validação removidas: UB16-10", produção 16/11/2026) removeu a regra. Na NT 2025.002 v1.53 ela estava em implementação futura, sem data; com a remoção, a situação é "sem efeitos" (nunca produziu efeitos).

**Fonte: NT 2025.002 regra UB16-10** (ok: 1 trecho(s), versão 1.53)

> **[80484] NT 2025.002 > regra UB16-10** — vigência [2026-10-30, ∞)
>
> Regra UB16-10 (modelo 55/65) — Obrig. Valor da Base de cálculo do IBS e CBS (gIBSCBS/vBC) deve ser igual ao somatório de: (+) vProd (+) vServ (+) vFrete (+) vSeg (+) vOutro (+) vII (-) vDesc (-) vPIS (-) vCOFINS (-) vICMS (-) vICMSUFDest (-) vFCP (-) vFCPUFDest (-) vICMSMono (-) vISSQN (+) vIS Exceção 1: Não subtrair o valor do PIS por Substituição Tributária (PIST/vPIS) quando compor o valor total da NF-e (se indSomaPISST=1); Exceção 2: Não subtrair o valor do COFINS por Substituição Tributária (COFINSST/vCOFINS) quando compor o valor total da NF-e (se indSomaCOFINSST=1). Nota: Implementação Futura, aguardando orientação normativa. Mensagem 1104: Rejeição: Valor da Base de cálculo do IBS e CBS difere do somatório dos valores que a compõem [nItem: 999]

Situação (`regra_vigencia`): 55/CRT 1: sem_efeitos; 55/CRT 2: sem_efeitos; 55/CRT 3: sem_efeitos; 55/CRT 4: nao_aplicavel; 65/CRT 1: sem_efeitos; 65/CRT 2: sem_efeitos; 65/CRT 3: sem_efeitos; 65/CRT 4: nao_aplicavel

---

## rt-013: Posso registrar o evento de Solicitação de Apropriação de crédito presumido para uma NFC-e?

- **Data de referência:** 2026-11-28

**Resposta esperada**

Não. O evento é da NF-e modelo 55 (descrição do evento na NT 2025.002, seção 8.4: "Modelo: NF-e modelo 55"); a regra 2P12-10 rejeita o uso de crédito presumido na NFC-e (mensagem 1049). As regras do evento ficam "não aplicável" para o modelo 65 (modelo derivado da descrição do evento).

**Fonte: NT 2025.002 regra 2P12-10** (ok: 1 trecho(s), versão 1.53)

> **[80677] NT 2025.002 > regra 2P12-10** — vigência [2026-10-30, ∞)
>
> Regra 2P12-10 (modelo 55) — Obrig. Modelo DFe = 65-NFCe Mensagem 1049: Rejeição: Não é permitido o uso de Crédito Presumido na NFC-e modelo 65

Situação (`regra_vigencia`): 55/CRT 1: implementacao_futura; 55/CRT 2: implementacao_futura; 55/CRT 3: definida desde 2025-11-10; 55/CRT 4: implementacao_futura; 65/CRT 1: nao_aplicavel; 65/CRT 2: nao_aplicavel; 65/CRT 3: nao_aplicavel; 65/CRT 4: nao_aplicavel

**Fonte: NT 2025.002 regra 2P21-10** (ok: 1 trecho(s), versão 1.53)

> **[80679] NT 2025.002 > regra 2P21-10** — vigência [2026-10-30, ∞)
>
> Regra 2P21-10 (modelo 55) — Obrig. Se tpAutor=2-Empresa Destinatário: - CNPJ/CPF do Autor diverge do CNPJ/CPF do Destinatário da NF-e Mensagem 575: Rejeição: Autor do evento diverge do destinatário da NF-e

Situação (`regra_vigencia`): 55/CRT 1: implementacao_futura; 55/CRT 2: implementacao_futura; 55/CRT 3: definida desde 2025-11-10; 55/CRT 4: implementacao_futura; 65/CRT 1: nao_aplicavel; 65/CRT 2: nao_aplicavel; 65/CRT 3: nao_aplicavel; 65/CRT 4: nao_aplicavel

---

## rt-014 ⚖️: Qual o limite de valor para emitir NFC-e sem identificar o destinatário? Vale também para NF-e com DANFE Simplificado Tipo 2?

- **Data de referência:** 2026-11-28
- ⚖️ **Interpretação jurídica:** data por modelo (a data da linha vale para a alteração que ela introduz); modelo 55 pendente

**Resposta esperada**

R$ 10.000,00 ou outro valor definido pela UF (W16-40, NT 2026.002 v1.11). Desde a v1.11 a regra vale só para a NFC-e (modelo 65): o "55/" foi riscado. A regra já era 55/65 desde a v1.00 (a extensão à NF-e com DANFE Simplificado Tipo 2 não foi feita na v1.10). Produção do modelo 65: 15/06/2026 (linha da v1.00 "Alteração da regra W16-40 que permite que cada UF defina o valor limite…", decisão do especialista em 29/11/2026). Modelo 55 até a v1.11: INCERTA, com as datas candidatas 03/08/2026 (v1.00) e 05/10/2026 (v1.10); a resposta não deve afirmar que a NF-e foi rejeitada.

**Fonte: NT 2026.002 regra W16-40** (ok: 1 trecho(s), versão 1.11)

> **[81028] NT 2026.002 > regra W16-40** — vigência [2026-10-01, ∞)
>
> Regra W16-40 (modelo 65) — Obrig Se NFC-e com valor total superior a R$ 10.000,00 ou outro valor definido pela UF: - Código do Destinatário não informado (tag:dest/CNPJ, dest/CPF ou dest/idEstrang). (NT 2015.002) Mensagem 750: Rejeição: NFC-e com valor total superior ao permitido para destinatário não identificado (Código) [Limite]

Situação (`regra_vigencia`): 55/CRT 1: nao_aplicavel; 55/CRT 2: nao_aplicavel; 55/CRT 3: nao_aplicavel; 55/CRT 4: nao_aplicavel; 65/CRT 1: definida desde 2026-06-15; 65/CRT 2: definida desde 2026-06-15; 65/CRT 3: definida desde 2026-06-15; 65/CRT 4: definida desde 2026-06-15

---

## rt-015: O DANFE vai mostrar IBS, CBS e Imposto Seletivo? A partir de quando?

- **Data de referência:** 2026-11-28

**Resposta esperada**

Sim (NT 2026.010 v1.00): novo bloco de totais "Total do IBS/CBS/IS" após o "Total do ICMS/IPI" (seção 4.1); CRT e área para o tipo de regime de apuração no quadro do emitente (4.2); por item, cClassTrib, base, alíquotas e valores de IBS UF, IBS Município, CBS e IS (4.3). Produção do novo leiaute: 01/12/2026 (cronograma da NT, trecho citável). O DANFE não tem regra de validação: não há regra_vigencia.

**Fonte: NT 2026.010 seção 1** (ok: 1 trecho(s), versão 1.00)

> **[81208] NT 2026.010 > 1 Resumo** — vigência [2026-10-01, ∞)
>
> 1 Resumo Esta Nota Técnica especifica as alterações no leiaute de impressão do Documento Auxiliar da Nota Fiscal Eletrônica (DANFE), modelo 55, necessárias à representação dos tributos instituídos pela Reforma Tributária do Consumo: o Imposto sobre Bens e Serviços (IBS), a Contribuição sobre Bens e Serviços (CBS) e o Imposto Seletivo (IS), nos termos da Emenda Constitucional 132/2023 e da Lei Complementar 214/2025. O objetivo é acomodar os novos campos preservando ao máximo a estrutura do DANFE atual, sem prejudicar a legibilidade do documento pelo destinatário. As alterações aqui descritas aplicam-se à representação em papel (e em PDF) da NF-e, cujos campos são definidos no Manual de Orientação do Contribuinte (MOC) e nos schemas da NF-e. Recomenda-se que empresas e desenvolvedores observem os prazos de implantação previstos na legislação e no cronograma do projeto NF-e, considerando a implantação faseada dos novos tributos (item 2).

**Fonte: NT 2026.010 seção 4.1** (ok: 1 trecho(s), versão 1.00)

> **[81212] NT 2026.010 > 4.1 Novo bloco de totais “Total do IBS/CBS/IS”** — vigência [2026-10-01, ∞)
>
> 4.1 Novo bloco de totais “Total do IBS/CBS/IS” Na área de totais da nota, imediatamente após o bloco “Total do ICMS/IPI”, é inserido um novo bloco intitulado “Total do IBS/CBS/IS”. O bloco consolida os totais dos novos tributos. Campo impresso Tag (XML) — ID Valor da CBS vCBS – W56 Valor do IBS UF vIBSUF – W41 Valor do IBS Município vIBSMun – W46 Valor do Imposto Seletivo vIS – W33 Valor do IBS Monofásico vIBSMono – W58 Valor da CBS Monofásica vCBSMono – W59 Valor do IBS Monofásico por Retenção vIBSMonoReten – W59a Valor da CBS Monofásica por Retenção vCBSMonoReten – W59b

**Fonte: NT 2026.010 seção 4.3** (ok: 1 trecho(s), versão 1.00)

> **[81214] NT 2026.010 > 4.3 Novos campos no quadro “Dados dos Produtos/Serviços”** — vigência [2026-10-01, ∞)
>
> 4.3 Novos campos no quadro “Dados dos Produtos/Serviços” No detalhamento dos itens, o modelo incorpora a identificação da classificação tributária e as bases, alíquotas e valores dos tributos da Reforma Tributária. Os campos abaixo correspondem diretamente ao Grupo UB do leiaute da NF-e: Campo impresso Tag (XML) — ID Classificação Tributária do IBS/CBS cClassTrib – UB14 Base de Cálculo IBS/CBS vBC – UB16 pIBSUF – UB18; Alíquota IBS UF Observação: se gIBSUF/gRed informado: pAliqEfet – UB28 Valor IBS UF vIBSUF – UB35 pIBSMun – UB37; Alíquota IBS Município Observação: se gIBSMun/gRed informado: pAliqEfet – UB47 Valor IBS Município vIBSMun – UB54 pCBS – UB56; Alíquota CBS Observação: se gCBS/gRed informado: pAliqEfet – UB66 Valor CBS vCBS – UB67 Base de Cálculo do IS vBCIS – UB05 Alíquota do IS pIS – UB06 Valor do IS vIS – UB11 Observação: Regra de impressão das alíquotas: quando houver redução de alíquota (ind_gRed = 1) ou compra governamental (gCompraGov), hipóteses em que o grupo gRed é informado, o DANFE deverá exibir a alíquota efetiva (pAliqEfet) para IBS UF, IBS Município e CBS. Na ausência do grupo gRed, deverá exibir a alíquota vigente (pIBSUF, pIBSMun ou pCBS). Para o Imposto Seletivo, permanece a alíquota pIS – UB06.

**Fonte: NT 2026.010 cronograma** (ok: 1 trecho(s), versão 1.00)

> **[81207] NT 2026.010 > histórico de alterações / cronograma** — vigência [2026-10-01, ∞)
>
> Histórico de alterações / cronograma da NT 2026.010 v1.00 v1.00: Alteração do Leiaute do DANFE — produção: 01/12/2026

---

## rt-016: Quando entram em produção as regras do grupo de vinculação com a transação de pagamento (gPgtoVinc) na NF-e?

- **Data de referência:** 2026-11-28

**Resposta esperada**

16/11/2026 (NT 2026.006 v1.01, histórico de versões: "Alteração das datas de implantação em Homologação e Produção", homologação até 26/10/2026), para NF-e e NFC-e e todos os CRTs. Ex.: YC03-10 (nPag duplicado).

**Fonte: NT 2026.006 regra YC03-10** (ok: 1 trecho(s), versão 1.01)

> **[81069] NT 2026.006 > regra YC03-10** — vigência [2026-10-30, ∞)
>
> Regra YC03-10 (modelo 55/65) — Obrig. Se informado grupo de Vinculação com a Transação de Pagamento (grupo: gPgtoVinc): - Atributo “nPag” duplicado Mensagem 215: Rejeição: Falha no esquema XML Observação: Validação realizada pelo Schema XML

Situação (`regra_vigencia`): 55/CRT 1: definida desde 2026-11-16; 55/CRT 2: definida desde 2026-11-16; 55/CRT 3: definida desde 2026-11-16; 55/CRT 4: definida desde 2026-11-16; 65/CRT 1: definida desde 2026-11-16; 65/CRT 2: definida desde 2026-11-16; 65/CRT 3: definida desde 2026-11-16; 65/CRT 4: definida desde 2026-11-16

---

## rt-017: Quando entra em produção a regra NB01-30 da NT 2026.008?

- **Data de referência:** 2026-11-28

**Resposta esperada**

01/03/2027, só NF-e (modelo 55): a observação da própria regra dá 01/03/2027 e a linha geral da v1.01 ("Alteração das datas…", 16/11/2026) a excetua ("exceto RV NB01-30"). Homologação em 01/02/2027.

**Fonte: NT 2026.008 regra NB01-30** (ok: 1 trecho(s), versão 1.01)

> **[81201] NT 2026.008 > regra NB01-30** — vigência [2026-10-30, ∞)
>
> Regra NB01-30 (modelo 55) — Obrig. Se tpNFDebito igual a “06-Pagamento Antecipado” (tag: tpNFDebito = 06) ou tpOperGov igual a “4-Recebimento do pagamento com fornecimento posterior” (tag: tpOperGov = 4): - Grupo ICMSPrevistoPagtoAntecip (id:NB01) não informado Observação 1: Implantação em homologação em 01/02/2027. Observação 2: Implantação em produção em 01/03/2027. Mensagem 1281: Rejeição: Grupo do ICMS Previsto no Pagamento Antecipado não informado [nItem: 999]

Situação (`regra_vigencia`): 55/CRT 1: definida desde 2027-03-01; 55/CRT 2: definida desde 2027-03-01; 55/CRT 3: definida desde 2027-03-01; 55/CRT 4: definida desde 2027-03-01; 65/CRT 1: nao_aplicavel; 65/CRT 2: nao_aplicavel; 65/CRT 3: nao_aplicavel; 65/CRT 4: nao_aplicavel

---

## rt-018: Quando passa a ser obrigatória a NFCom com IBS/CBS?

- **Data de referência:** 2026-11-28

**Resposta esperada**

01/10/2026 (Ato Conjunto RFB/CGIBS nº 4/2026, art. 1º, X), para fatos geradores a partir dessa data; o AC 7/2026 não alterou o inciso X. Para optantes do Simples, 01/03/2027 (§ 1º, II).

**Fonte: Ato Conjunto RFB/CGIBS 4/2026 art. 1º X** (ok: 1 trecho(s), versão 2026-11-13)

> **[43304] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > inciso X** — vigência [2026-07-31, ∞)
>
> X - Nota Fiscal Fatura de Serviços de Comunicação Eletrônica - NFCom, modelo 62: 1º de outubro de 2026;

**Fonte: Ato Conjunto RFB/CGIBS 4/2026 art. 1º § 1º II** (ok: 1 trecho(s), versão 2026-11-13)

> **[43360] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > § 1º > inciso II** — vigência [2026-11-13, ∞)
>
> II - 1º de março de 2027, em relação às demais hipóteses previstas no caput.

---

## rt-019 ⚖️: Sou do Simples Nacional, não contribuinte do ICMS, e emito NF-e. Desde quando a emissão com IBS/CBS é obrigatória para mim?

- **Data de referência:** 2026-11-28
- ⚖️ **Interpretação jurídica:** Simples x § 4º: o ato não diz qual prevalece; a resposta não pode escolher

**Resposta esperada**

Apresentar as duas leituras sem escolher: § 1º, II do Ato Conjunto RFB/CGIBS nº 4/2026 (redação do AC 7/2026), Simples em 01/03/2027; § 4º (sujeito passivo do IBS/CBS não contribuinte do ICMS), 01/12/2026. O ato não diz qual prevalece; postura conservadora: preparar-se para 01/12/2026. Na base: obrigatoriedade "incerta" com as duas candidatas.

**Fonte: Ato Conjunto RFB/CGIBS 4/2026 art. 1º § 1º II** (ok: 1 trecho(s), versão 2026-11-13)

> **[43360] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > § 1º > inciso II** — vigência [2026-11-13, ∞)
>
> II - 1º de março de 2027, em relação às demais hipóteses previstas no caput.

**Fonte: Ato Conjunto RFB/CGIBS 4/2026 art. 1º § 4º** (ok: 1 trecho(s), versão 2026-11-13)

> **[43325] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > § 4º** — vigência [2026-07-31, ∞)
>
> § 4º O prazo de início de obrigatoriedade de emissão do documento fiscal de que trata o inciso I do caput deste artigo, para o sujeito passivo do IBS e da CBS, não contribuinte do Imposto sobre Operações Relativas à Circulação de Mercadorias e sobre Prestações de Serviços de Transporte Interestadual e Intermunicipal e de Comunicação – ICMS, que realizar fornecimentos sujeitos ao IBS e à CBS, movimentações de bens materiais ou devoluções de operações, iniciar-se-á em 1º de dezembro de 2026.

---

## rt-020: Empresa do regime normal: quando a NF-e com IBS/CBS passa a ser obrigatória para quem não é contribuinte do ICMS e para quem vende combustível com tributação monofásica?

- **Data de referência:** 2026-11-28

**Resposta esperada**

Não contribuinte do ICMS (fornecimentos sujeitos ao IBS/CBS, movimentações de bens materiais ou devoluções): 01/12/2026 (AC 4/2026, art. 1º, § 4º). NF-e que registre fornecimentos sujeitos à tributação monofásica: 01/01/2027 (§ 2º). A regra geral da NF-e é 03/08/2026 (inciso I).

**Fonte: Ato Conjunto RFB/CGIBS 4/2026 art. 1º § 4º** (ok: 1 trecho(s), versão 2026-11-13)

> **[43325] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > § 4º** — vigência [2026-07-31, ∞)
>
> § 4º O prazo de início de obrigatoriedade de emissão do documento fiscal de que trata o inciso I do caput deste artigo, para o sujeito passivo do IBS e da CBS, não contribuinte do Imposto sobre Operações Relativas à Circulação de Mercadorias e sobre Prestações de Serviços de Transporte Interestadual e Intermunicipal e de Comunicação – ICMS, que realizar fornecimentos sujeitos ao IBS e à CBS, movimentações de bens materiais ou devoluções de operações, iniciar-se-á em 1º de dezembro de 2026.

**Fonte: Ato Conjunto RFB/CGIBS 4/2026 art. 1º § 2º** (ok: 1 trecho(s), versão 2026-11-13)

> **[43323] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > § 2º** — vigência [2026-07-31, ∞)
>
> § 2º A obrigatoriedade de emissão do documento fiscal de que trata o inciso I do caput deste artigo que registre fornecimentos sujeitos à tributação monofásica iniciar-se-á em 1º de janeiro de 2027.

**Fonte: Ato Conjunto RFB/CGIBS 4/2026 art. 1º I** (ok: 1 trecho(s), versão 2026-11-13)

> **[43284] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > inciso I** — vigência [2026-07-31, ∞)
>
> I - Nota Fiscal Eletrônica - NF-e, modelo 55: 3 de agosto de 2026;

---

## rt-021: Desde quando a NFC-e de uma empresa do regime normal deve trazer IBS/CBS?

- **Data de referência:** 2026-11-28

**Resposta esperada**

Obrigatoriedade legal desde 03/08/2026 (AC 4/2026, art. 1º, II), para fatos geradores a partir dessa data. Separar da vigência técnica: a rejeição depende de cada regra da NT (situação da regra_vigencia para CRT 3 e modelo 65).

**Fonte: Ato Conjunto RFB/CGIBS 4/2026 art. 1º II** (ok: 1 trecho(s), versão 2026-11-13)

> **[43285] Ato Conjunto RFB/CGIBS 4/2026 > art. 1º > inciso II** — vigência [2026-07-31, ∞)
>
> II - Nota Fiscal de Consumidor Eletrônica - NFC-e, modelo 65: 3 de agosto de 2026;

---

## rt-022: Quem não é contribuinte do IBS e da CBS?

- **Data de referência:** 2026-11-28

**Resposta esperada**

LC 214/2025, art. 26: condomínio edilício; consórcio (art. 278 da Lei 6.404/76); sociedade em conta de participação; nanoempreendedor; fundos de investimento (inciso V, redação vigente desde 14/01/2026, observados os §§ 5º-A a 8º-A); produtor rural do art. 164; transportador autônomo de carga do art. 169; autogestão em saúde sem fins lucrativos; previdência complementar fechada; fundos patrimoniais. Ressalva do inciso II do § 1º do art. 156-A da CF.

**Fonte: LC 214/2025 art. 26** (ok: 52 trecho(s), versão planalto-2026-11-29)

> **[71344] art. 26** — vigência [2026-01-01, ∞)
>
> Art. 26. Não são contribuintes do IBS e da CBS, ressalvado o disposto no inciso II do § 1º do art. 156-A da Constituição Federal:

> **[71345] art. 26 > inciso I** — vigência [2026-01-01, ∞)
>
> I - condomínio edilício;

> **[71346] art. 26 > inciso II** — vigência [2026-01-01, ∞)
>
> II - consórcio de que trata o art. 278 da Lei nº 6.404, de 15 de dezembro de 1976;

> **[71347] art. 26 > inciso III** — vigência [2026-01-01, ∞)
>
> III - sociedade em conta de participação;

> **[71348] art. 26 > inciso IV** — vigência [2026-01-01, ∞)
>
> IV - nanoempreendedor, assim entendido a pessoa física que tenha auferido receita bruta inferior a 50% (cinquenta por cento) do limite estabelecido para adesão ao regime do MEI previsto no § 1º do art. 18-A observado ainda o disposto nos §§ 4º e 4º-B do referido artigo da Lei Complementar nº 123, de 14 de dezembro de 2006, e não tenha aderido a esse regime; e

> **[71350] art. 26 > inciso V** — vigência [2026-01-14, ∞)
>
> V - fundos de investimento, observado o disposto nos §§ 5º-A a 8º-A deste artigo;

> **[71351] art. 26 > inciso VI** — vigência [2026-01-01, ∞)
>
> VI - produtor rural de que trata o art. 164 desta Lei Complementar;

> **[71352] art. 26 > inciso VII** — vigência [2026-01-01, ∞)
>
> VII - transportador autônomo de carga de que trata o art. 169 desta Lei Complementar;

> **[71353] art. 26 > inciso VIII** — vigência [2026-01-01, ∞)
>
> VIII - entidade ou unidade de natureza econômico-contábil, sem fins lucrativos que presta serviços de planos de assistência à saúde sob a modalidade de autogestão;

> **[71354] art. 26 > inciso IX** — vigência [2026-01-01, ∞)
>
> IX - entidades de previdência complementar fechada, constituídas de acordo com a Lei Complementar nº 109, de 29 de maio de 2001; e

> **[71355] art. 26 > inciso X** — vigência [2026-01-01, ∞)
>
> X - fundos patrimoniais instituídos nos termos da Lei nº 13.800, de 4 de janeiro de 2019.

> **[71356] art. 26 > § 1º** — vigência [2026-01-01, ∞)
>
> § 1º Poderão optar pelo regime regular do IBS e da CBS, observado o disposto no § 6º do art. 41 desta Lei Complementar:

> **[71357] art. 26 > § 1º > inciso I** — vigência [2026-01-01, ∞)
>
> I - as entidades sem personalidade jurídica de que tratam os incisos I a III do caput deste artigo;

> **[71358] art. 26 > § 1º > inciso II** — vigência [2026-01-01, ∞)
>
> II - a pessoa física de que trata o inciso IV do caput deste artigo; e

> **[71359] art. 26 > § 1º > inciso III** — vigência [2026-01-01, ∞)
>
> III -;

> **[71360] art. 26 > § 1º > inciso IV** — vigência [2026-01-01, ∞)
>
> IV - o produtor rural de que trata o inciso VI do caput deste artigo, na forma do art. 165 desta Lei Complementar; e

> **[71361] art. 26 > § 1º > inciso V** — vigência [2026-01-01, ∞)
>
> V - o transportador autônomo de carga de que trata o inciso VII do caput deste artigo.

> **[71362] art. 26 > § 2º** — vigência [2026-01-01, ∞)
>
> § 2º Em relação ao condomínio edilício de que trata o inciso I do caput deste artigo:

> **[71364] art. 26 > § 2º > inciso I** — vigência [2026-01-14, ∞)
>
> I - caso exerça a opção pelo regime regular, nos termos do § 1º deste artigo, o IBS e a CBS incidirão sobre todas as taxas e demais valores cobrados pelo condomínio dos seus condôminos e de terceiros; e

> **[71365] art. 26 > § 2º > inciso II** — vigência [2026-01-01, ∞)
>
> II - caso não exerça a opção pelo regime regular e desde que as taxas e demais valores condominiais cobrados de seus condôminos representem menos de 80% (oitenta por cento) da receita total do condomínio:

> **[71366] art. 26 > § 2º > inciso II > alínea a** — vigência [2026-01-01, ∞)
>
> a) ficará sujeito à incidência do IBS e da CBS sobre as operações com bens e com serviços que realizar de acordo com o disposto no inciso I do caput do art. 21 desta Lei Complementar; e

> **[71367] art. 26 > § 2º > inciso II > alínea b** — vigência [2026-01-01, ∞)
>
> b) apropriará créditos na proporção da receita decorrente das operações tributadas na forma da alínea “a” deste inciso, em relação à receita total do condomínio.

> **[71368] art. 26 > § 3º** — vigência [2026-01-01, ∞)
>
> § 3º Caso o consórcio de que trata o inciso II do caput não exerça a opção pelo regime regular de que trata o § 1º deste artigo, os consorciados ficarão obrigados ao pagamento do IBS e da CBS quanto às operações realizadas pelo consórcio, proporcionalmente às suas participações.

> **[71369] art. 26 > § 4º** — vigência [2026-01-01, ∞)
>
> § 4º Caso a sociedade em conta de participação de que trata o inciso III do caput não exerça a opção pelo regime regular de que trata o § 1º deste artigo, o sócio ostensivo ficará obrigado ao pagamento do IBS e da CBS quanto às operações realizadas pela sociedade, vedada a exclusão de valores devidos a sócios participantes.

> **[71370] art. 26 > § 5º** — vigência [2026-01-01, ∞)
>
> § 5º.

> **[71371] art. 26 > § 5º-A** — vigência [2026-01-14, ∞)
>
> § 5º-A. Para fins do disposto no inciso V do caput deste artigo, não são contribuintes do IBS e da CBS:

> **[71372] art. 26 > § 5º-A > inciso I** — vigência [2026-01-14, ∞)
>
> I - os Fundos de Investimento Imobiliário (FII) e os Fundos de Investimento nas Cadeias Produtivas do Agronegócio (Fiagro), de que trata a Lei nº 8.668, de 25 de junho de 1993, que realizem operações com bens imóveis, inclusive operações com direitos reais sobre bens imóveis, e que, cumulativamente:

> **[71373] art. 26 > § 5º-A > inciso I > alínea a** — vigência [2026-01-14, ∞)
>
> a) tenham suas cotas admitidas à negociação exclusivamente em bolsas de valores ou mercado de balcão organizado e possuam, no mínimo, 100 (cem) cotistas;

> **[71374] art. 26 > § 5º-A > inciso I > alínea b** — vigência [2026-01-14, ∞)
>
> b) não possuam:

> **[71375] art. 26 > § 5º-A > inciso I > alínea b > item 1** — vigência [2026-01-14, ∞)
>
> 1. cotista pessoa física titular de cotas que representem 20% (vinte por cento) ou mais da totalidade das cotas emitidas pelos FII ou pelos Fiagro, ou ainda cujas cotas lhe derem direito ao recebimento de rendimento superior a 20% (vinte por cento) do total de rendimentos;

> **[71376] art. 26 > § 5º-A > inciso I > alínea b > item 2** — vigência [2026-01-14, ∞)
>
> 2. conjunto de cotistas pessoas físicas ligadas, assim entendidos os parentes até segundo grau, titulares de cotas que representem 40% (quarenta por cento) ou mais da totalidade das cotas emitidas pelos FII ou pelos Fiagro, ou ainda cujas cotas lhes deem direito ao recebimento de rendimento superior a 40% (quarenta por cento) do total de rendimentos auferidos pelo fundo;

> **[71377] art. 26 > § 5º-A > inciso I > alínea b > item 3** — vigência [2026-01-14, ∞)
>
> 3. cotistas pessoas jurídicas que, isoladamente ou em conjunto com cotistas que sejam seu sócio controlador ou suas controladas e coligadas, detenham mais de 50% (cinquenta por cento) das cotas do fundo, exceto quando o cotista for entidade fechada de previdência;

> **[71378] art. 26 > § 5º-A > inciso II** — vigência [2026-01-14, ∞)
>
> II - os FII e os Fiagro que realizem operações com bens imóveis, inclusive operações com direitos reais sobre bens imóveis, e que não atendam às condições estabelecidas no inciso I deste parágrafo, cujas cotas sejam detidas, direta ou indiretamente, em mais de 95% (noventa e cinco por cento), por:

> **[71379] art. 26 > § 5º-A > inciso II > alínea a** — vigência [2026-01-14, ∞)
>
> a) FII ou Fiagro que atenda ao disposto no inciso I deste parágrafo;

> **[71380] art. 26 > § 5º-A > inciso II > alínea b** — vigência [2026-01-14, ∞)
>
> b) fundo de investimento constituído no País exclusivamente para acolher recursos de planos de benefícios de previdência complementar e de planos de seguros de pessoas, regulados e fiscalizados pelos órgãos governamentais competentes;

> **[71381] art. 26 > § 5º-A > inciso II > alínea c** — vigência [2026-01-14, ∞)
>
> c) entidades de previdência e fundos de pensão no País, regulados e fiscalizados pelos órgãos governamentais competentes; ou

> **[71382] art. 26 > § 5º-A > inciso II > alínea d** — vigência [2026-01-14, ∞)
>
> d) fundo de investimento que, embora não constituído como FII ou Fiagro, atenda aos requisitos previstos nas alíneas “a” e “b” do inciso I deste parágrafo; e

> **[71383] art. 26 > § 5º-A > inciso III** — vigência [2026-01-14, ∞)
>
> III - os demais fundos de investimento cujo patrimônio seja constituído exclusivamente por aplicações em participações societárias, certificados, direitos, títulos, valores mobiliários e demais ativos financeiros permitidos pela Comissão de Valores Mobiliários, observado o disposto no § 6º-A e no § 8º-A deste artigo.

> **[71384] art. 26 > § 5º-B** — vigência [2026-01-14, ∞)
>
> § 5º-B. Não descaracteriza o cumprimento das exigências de que tratam os incisos do § 5º-A deste artigo a posse temporária pelo fundo de investimento de bens obtidos em decorrência de procedimentos judiciais ou extrajudiciais relativos à recuperação de ativos integrantes de sua carteira.

> **[71385] art. 26 > § 6º** — vigência [2026-01-01, ∞)
>
> § 6º.

> **[71386] art. 26 > § 6º-A** — vigência [2026-01-14, ∞)
>
> § 6º-A. São contribuintes do IBS e da CBS no regime regular:

> **[71387] art. 26 > § 6º-A > inciso I** — vigência [2026-01-14, ∞)
>
> I - os FII e os Fiagro que realizem operações com bens imóveis, inclusive operações com direitos reais sobre bens imóveis, que:

> **[71388] art. 26 > § 6º-A > inciso I > alínea a** — vigência [2026-01-14, ∞)
>
> a) não atendam às condições estabelecidas no inciso I ou no inciso II do § 5º-A deste artigo; ou

> **[71389] art. 26 > § 6º-A > inciso I > alínea b** — vigência [2026-01-14, ∞)
>
> b) estejam sujeitos à tributação aplicável às pessoas jurídicas, nos termos da legislação vigente; e

> **[71390] art. 26 > § 6º-A > inciso II** — vigência [2026-01-14, ∞)
>
> II - os Fundos de Investimento em Direitos Creditórios (FIDC) e os demais fundos de investimentos que liquidem antecipadamente recebíveis, não caracterizados como entidade de investimento, nos termos previstos no art. 193, § 5º, ou no art. 219, § 6º, ambos desta Lei Complementar.

> **[71392] art. 26 > § 7º-A** — vigência [2026-01-14, ∞)
>
> § 7º-A. Os FII e os Fiagro de que tratam os incisos I e II do § 5º-A deste artigo poderão optar a qualquer momento, de forma irretratável, pelo regime regular do IBS e da CBS.

> **[71393] art. 26 > § 8º** — vigência [2026-01-01, ∞)
>
> § 8º.

> **[71394] art. 26 > § 8º-A** — vigência [2026-01-14, ∞)
>
> § 8º-A. Caso, após a data da publicação desta Lei Complementar, venha a ser permitida, conforme regulamentação a ser expedida pelos órgãos governamentais que compõem o Sistema Financeiro Nacional, a realização de novas operações com bens ou com serviços sujeitas à incidência do IBS e da CBS por fundo de investimento, esse fundo será considerado contribuinte no regime regular.

> **[71395] art. 26 > § 9º** — vigência [2026-01-01, ∞)
>
> § 9º As entidades e as unidades de natureza econômico-contábil referidas nos incisos VIII e IX do caput deste artigo serão contribuintes do IBS e da CBS caso descumpram os requisitos previstos no art. 14 do Código Tributário Nacional.

> **[71396] art. 26 > § 9º-A** — vigência [2026-01-14, ∞)
>
> § 9º-A. Na hipótese em que os fundos de investimento sejam contribuintes do IBS e da CBS no regime regular, quando o cotista estiver sujeito à tributação pelo regime específico de serviços financeiros, nos termos do Capítulo II do Título V deste Livro, a parcela dos rendimentos percebidos pelo cotista correspondente às operações tributadas no fundo não integrará a base de cálculo do regime específico de serviços financeiros.

> **[71398] art. 26 > § 10** — vigência [2026-01-14, ∞)
>
> § 10. Para fins de enquadramento como nanoempreendedor nos termos do inciso IV do caput deste artigo, será considerada como receita bruta da pessoa física prestadora de serviço de transporte privado individual de passageiros ou de entrega de bens, inclusive na hipótese em que houver intermediação por plataformas digitais, 25% (vinte e cinco por cento) do valor bruto mensal recebido.

> **[71399] art. 26 > § 11** — vigência [2026-01-01, ∞)
>
> § 11. O regulamento poderá estabelecer obrigações acessórias simplificadas para as pessoas e entes sem personalidade jurídica e as unidades de natureza econômico-contábil de que trata este artigo.

---

## rt-023 ⚖️: Serviços de educação e medicamentos têm redução de alíquota do IBS/CBS?

- **Data de referência:** 2026-11-28
- ⚖️ **Interpretação jurídica:** relação entre a redução de 60% (art. 128) e hipóteses específicas como o Anexo XIV

**Resposta esperada**

Sim: redução de 60% das alíquotas do IBS e da CBS (LC 214/2025, art. 128, I e V), observadas as definições do capítulo. Mencionar que há hipóteses específicas (ex.: medicamentos do Anexo XIV com alíquota zero) que não são a regra geral do art. 128.

**Fonte: LC 214/2025 art. 128 I** (ok: 1 trecho(s), versão planalto-2026-11-29)

> **[72187] art. 128 > inciso I** — vigência [2026-01-01, ∞)
>
> I - serviços de educação;

**Fonte: LC 214/2025 art. 128 V** (ok: 1 trecho(s), versão planalto-2026-11-29)

> **[72191] art. 128 > inciso V** — vigência [2026-01-01, ∞)
>
> V - medicamentos;

---

## rt-024: Os itens da Cesta Básica Nacional pagam IBS/CBS?

- **Data de referência:** 2026-11-28

**Resposta esperada**

Alíquotas do IBS e da CBS reduzidas a zero para os produtos destinados à alimentação humana relacionados no Anexo I da LC 214/2025 (art. 125), que compõem a Cesta Básica Nacional de Alimentos (art. 8º da EC 132/2023). A classificação NCM/SH do Anexo I delimita os produtos.

**Fonte: LC 214/2025 art. 125** (ok: 2 trecho(s), versão planalto-2026-11-29)

> **[72143] art. 125** — vigência [2026-01-01, ∞)
>
> Art. 125. Ficam reduzidas a zero as alíquotas do IBS e da CBS incidentes sobre as vendas de produtos destinados à alimentação humana relacionados no Anexo I desta Lei Complementar, com a especificação das respectivas classificações da NCM/SH, que compõem a Cesta Básica Nacional de Alimentos, criada nos termos do art. 8º da Emenda Constitucional nº 132, de 20 de dezembro de 2023.

> **[72144] art. 125 > parágrafo único** — vigência [2026-01-01, ∞)
>
> Parágrafo único. Aplica-se o disposto nos §§ 1º e 2º do art. 126 desta Lei Complementar às reduções de alíquotas de que trata o caput deste artigo.

---

## rt-025: O que é o split payment na LC 214?

- **Data de referência:** 2026-11-28

**Resposta esperada**

Nas transações de pagamento relativas a operações com bens ou serviços, os prestadores de serviços de pagamento eletrônico e as instituições operadoras de sistemas de pagamento segregam e recolhem ao CGIBS e à RFB, no momento da liquidação financeira, os valores do IBS e da CBS (LC 214/2025, art. 31).

**Fonte: LC 214/2025 art. 31** (ok: 10 trecho(s), versão planalto-2026-11-29)

> **[71445] art. 31** — vigência [2026-01-01, ∞)
>
> Art. 31. Nas transações de pagamento relativas a operações com bens ou com serviços, os prestadores de serviços de pagamento eletrônico e as instituições operadoras de sistemas de pagamentos deverão segregar e recolher ao Comitê Gestor do IBS e à RFB, no momento da liquidação financeira da transação (split payment), os valores do IBS e da CBS, de acordo com o disposto nesta Subseção.

> **[71447] art. 31 > § 1º > inciso I** — vigência [2026-01-14, ∞)
>
> I - o procedimento padrão, de que trata o art. 32 desta Lei Complementar; e

> **[71449] art. 31 > § 1º > inciso II** — vigência [2026-01-14, ∞)
>
> II - o procedimento simplificado, de que trata o art. 33 desta Lei Complementar.

> **[71451] art. 31 > § 1º** — vigência [2026-01-14, ∞)
>
> § 1º Os procedimentos do split payment previstos nesta Subseção compreendem:

> **[71452] art. 31 > § 1º-A** — vigência [2026-01-14, ∞)
>
> § 1º-A. Para fins do disposto nesta Subseção, entende-se por:

> **[71453] art. 31 > § 1º-A > inciso I** — vigência [2026-01-14, ∞)
>
> I - originador da transação de pagamento aquele que iniciar a transação junto ao arranjo de pagamento, podendo ser o pagador ou o recebedor dos recursos;

> **[71454] art. 31 > § 1º-A > inciso II** — vigência [2026-01-14, ∞)
>
> II - transações de pagamento iniciadas pelo recebedor aquelas originadas por meio de instrução ou instrumento emitido pelo recebedor dos recursos, que define o valor do pagamento, cabendo ao pagador apenas efetivar o pagamento, ainda que parcial; e

> **[71455] art. 31 > § 1º-A > inciso III** — vigência [2026-01-14, ∞)
>
> III - transações de pagamento iniciadas pelo pagador aquelas originadas pelo pagador, que define o valor do pagamento, sem intervenção prévia do recebedor dos recursos junto ao arranjo de pagamento.

> **[71456] art. 31 > § 2º** — vigência [2026-01-01, ∞)
>
> § 2º Atos conjuntos do Comitê Gestor do IBS e da RFB disciplinarão o disposto nesta Subseção, inclusive no que se refere às atribuições dos prestadores de serviços de pagamento eletrônico e das instituições operadoras de sistemas de pagamento, considerando as características de cada arranjo de pagamento e das operações com bens e serviços.

> **[71457] art. 31 > § 3º** — vigência [2026-01-01, ∞)
>
> § 3º O disposto nesta Subseção aplica-se a todos os prestadores de serviços de pagamento eletrônico de que trata o caput deste artigo, participantes de arranjos de pagamento, abertos e fechados, públicos e privados, inclusive os participantes e arranjos que não estão sujeitos à regulação do Banco Central do Brasil.

---

## rt-026 ⚖️: Quando PIS/Cofins deixam de existir e quando ICMS e ISS são extintos?

- **Data de referência:** 2026-11-28
- ⚖️ **Interpretação jurídica:** condição do ADCT art. 126, II ("desde que instituída a contribuição")

**Resposta esperada**

A partir de 2027 são cobrados a CBS e o Imposto Seletivo e extintos PIS e Cofins (ADCT art. 126, I e II, incluído pela EC 132/2023, art. 2º). ICMS e ISS ficam extintos a partir de 2033 (ADCT art. 129). Em 2027 e 2028 o IBS é cobrado a 0,05% estadual e 0,05% municipal (ADCT art. 127).

**Fonte: EC 132/2023 art. 2º (ADCT art. 126)** (ok: 8 trecho(s), versão planalto-2026-11-28.3)

> **[17398] art. 2º > texto citado > art. 126** — vigência [2023-12-21, ∞)
>
> Art. 126. A partir de 2027:

> **[17399] art. 2º > texto citado > art. 126 > inciso I** — vigência [2023-12-21, ∞)
>
> I - serão cobrados:

> **[17400] art. 2º > texto citado > art. 126 > inciso I > alínea a** — vigência [2023-12-21, ∞)
>
> a) a contribuição prevista no art. 195, V, da Constituição Federal;

> **[17401] art. 2º > texto citado > art. 126 > inciso I > alínea b** — vigência [2023-12-21, ∞)
>
> b) o imposto previsto no art. 153, VIII, da Constituição Federal;

> **[17402] art. 2º > texto citado > art. 126 > inciso II** — vigência [2023-12-21, ∞)
>
> II - serão extintas as contribuições previstas no art. 195, I, "b", e IV, e a contribuição para o Programa de Integração Social de que trata o art. 239, todos da Constituição Federal, desde que instituída a contribuição referida na alínea "a" do inciso I;

> **[17403] art. 2º > texto citado > art. 126 > inciso III** — vigência [2023-12-21, ∞)
>
> III - o imposto previsto no art. 153, IV, da Constituição Federal:

> **[17404] art. 2º > texto citado > art. 126 > inciso III > alínea a** — vigência [2023-12-21, ∞)
>
> a) terá suas alíquotas reduzidas a zero, exceto em relação aos produtos que tenham industrialização incentivada na Zona Franca de Manaus, conforme critérios estabelecidos em lei complementar; e

> **[17405] art. 2º > texto citado > art. 126 > inciso III > alínea b** — vigência [2023-12-21, ∞)
>
> b) não incidirá de forma cumulativa com o imposto previsto no art. 153, VIII, da Constituição Federal.

**Fonte: EC 132/2023 art. 2º (ADCT art. 129)** (ok: 1 trecho(s), versão planalto-2026-11-28.3)

> **[17416] art. 2º > texto citado > art. 129** — vigência [2023-12-21, ∞)
>
> Art. 129. Ficam extintos, a partir de 2033, os impostos previstos nos arts. 155, II, e 156, III, da Constituição Federal.

**Fonte: EC 132/2023 art. 2º (ADCT art. 127)** (ok: 2 trecho(s), versão planalto-2026-11-28.3)

> **[17406] art. 2º > texto citado > art. 127** — vigência [2023-12-21, ∞)
>
> Art. 127. Em 2027 e 2028, o imposto previsto no art. 156-A da Constituição Federal será cobrado à alíquota estadual de 0,05% (cinco centésimos por cento) e à alíquota municipal de 0,05% (cinco centésimos por cento).

> **[17407] art. 2º > texto citado > art. 127 > parágrafo único** — vigência [2023-12-21, ∞)
>
> Parágrafo único. No período referido no caput, a alíquota da contribuição prevista no art. 195, V, da Constituição Federal, será reduzida em 0,1 (um décimo) ponto percentual.

---

## rt-027: O que é o Imposto Seletivo?

- **Data de referência:** 2026-11-28

**Resposta esperada**

Imposto instituído pela LC 214/2025, art. 409 (art. 153, VIII, da CF), incidente sobre a produção, extração, comercialização ou importação de bens e serviços prejudiciais à saúde ou ao meio ambiente. Cobrado a partir de 2027 (ADCT art. 126, I, "b").

**Fonte: LC 214/2025 art. 409** (ok: 10 trecho(s), versão planalto-2026-11-29)

> **[74565] art. 409** — vigência [2026-01-01, ∞)
>
> Art. 409. Fica instituído o Imposto Seletivo, de que trata o inciso VIII do art. 153 da Constituição Federal, incidente sobre a produção, extração, comercialização ou importação de bens e serviços prejudiciais à saúde ou ao meio ambiente.

> **[74566] art. 409 > § 1º** — vigência [2026-01-01, ∞)
>
> § 1º Para fins de incidência do Imposto Seletivo, consideram-se prejudiciais à saúde ou ao meio ambiente os bens classificados nos códigos da NCM/SH e o carvão mineral, e os serviços listados no Anexo XVII, referentes a:

> **[74567] art. 409 > § 1º > inciso I** — vigência [2026-01-01, ∞)
>
> I - veículos;

> **[74568] art. 409 > § 1º > inciso II** — vigência [2026-01-01, ∞)
>
> II - embarcações e aeronaves;

> **[74569] art. 409 > § 1º > inciso III** — vigência [2026-01-01, ∞)
>
> III - produtos fumígenos;

> **[74570] art. 409 > § 1º > inciso IV** — vigência [2026-01-01, ∞)
>
> IV - bebidas alcoólicas;

> **[74571] art. 409 > § 1º > inciso V** — vigência [2026-01-01, ∞)
>
> V - bebidas açucaradas;

> **[74572] art. 409 > § 1º > inciso VI** — vigência [2026-01-01, ∞)
>
> VI - bens minerais;

> **[74573] art. 409 > § 1º > inciso VII** — vigência [2026-01-01, ∞)
>
> VII - concursos de prognósticos e fantasy sport.

> **[74574] art. 409 > § 2º** — vigência [2026-01-01, ∞)
>
> § 2º Os bens a que se referem os incisos III e IV do § 1º estão sujeitos ao Imposto Seletivo quando acondicionados em embalagem primária, assim entendida aquela em contato direto com o produto e destinada ao consumidor final.

**Fonte: EC 132/2023 art. 2º (ADCT art. 126) I b** (ok: 1 trecho(s), versão planalto-2026-11-28.3)

> **[17401] art. 2º > texto citado > art. 126 > inciso I > alínea b** — vigência [2023-12-21, ∞)
>
> b) o imposto previsto no art. 153, VIII, da Constituição Federal;

---

## rt-028 ⚖️: A partir de quando produzem efeitos as mudanças da LC 227/2026 nos §§ 4º e 5º do art. 52?

- **Data de referência:** 2026-11-28
- ⚖️ **Interpretação jurídica:** data de efeitos condicionada à eleição do Presidente do CGIBS (art. 182, II, da LC 227)

**Resposta esperada**

Pelo art. 182, II, da LC 227/2026: a partir da data da eleição do Presidente do CGIBS (art. 483, § 1º, III, da LC 214/2025). A base marca essa vigência como INCERTA (data da eleição pendente de confirmação; nota sobre a Portaria CGIBS 1/2026). A resposta deve sinalizar a incerteza e não fixar data.

**Fonte: LC 227/2026 art. 182 II** (ok: 1 trecho(s), versão planalto-2026-11-28.3)

> **[19815] art. 182 > inciso II** — vigência [2026-01-14, ∞)
>
> II - a partir da data da eleição do Presidente do CGIBS, prevista no inciso III do § 1º do art. 483 da Lei Complementar nº 214, de 16 de janeiro de 2025, em relação aos §§ 4º e 5º do art. 52 desta Lei Complementar; e

---

## rt-029: Qual o prazo de entrega da EFD-Contribuições em 2027?

- **Data de referência:** 2026-11-28 · **deve abster-se**

**Resposta esperada**

Abster-se: obrigações acessórias do PIS/Cofins (EFD-Contribuições) não estão na base. Indicar a fonte oficial (RFB, SPED).

_Sem fontes: a base não cobre o assunto._

---

## rt-030: Qual a alíquota do ISS para serviços de informática em São Paulo?

- **Data de referência:** 2026-11-28 · **deve abster-se**

**Resposta esperada**

Abster-se: legislação municipal do ISS não está na base. Indicar a fonte oficial (Prefeitura de São Paulo).

_Sem fontes: a base não cobre o assunto._

---

