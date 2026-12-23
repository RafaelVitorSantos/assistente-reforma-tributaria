# ADR 0022 — Análise determinística de XML (Fase 3)

- **Status:** aceito
- **Data:** 2026-12-03
- **Relacionados:** ADR 0015 (ferramentas), ADR 0017 (citações), ADR 0012 (situação das regras),
  PROMPT.md (RF3)

## Decisões

1. **O validador não usa LLM.** O fluxo é: leitura segura → identificação de modelo, CRT e leiaute
   → XSD → regras → situação de vigência de cada regra → recálculo do IBS/CBS. O LLM só explica o
   resultado, pela ferramenta `analisar_xml`.
2. **Leitura segura** (`app/analise/leitura.py`): o XML é dado não confiável. Sem DTD nem
   entidades, sem rede, com limite de 5 MB. Aceita só NF-e (55) e NFC-e (65), com ou sem
   `nfeProc`. O conteúdo do XML nunca vai para o log, e o resultado guarda CPF e CNPJ mascarados
   (CNPJ `12.345.***/****-**`, CPF `***.456.***-**`); a chave de acesso perde o trecho do CNPJ do
   emitente.
3. **XSD** (`app/analise/xsd.py`, `xmlschema`): Pacote de Liberação 010h v1.03, de 13/11/2026
   (NT 2026.006 v1.00, NT 2026.008 v1.01 e NT 2026.005 v1.00), baixado do Portal Nacional da NF-e e
   vendorizado em `app/analise/schemas/`, com o procedimento de atualização no `LEIAME.md`. A falta
   da assinatura digital, que o XSD exige, fica à parte (`sem_assinatura`) e não vira erro de
   leiaute: XML de teste e de homologação não vêm assinados. A assinatura não é verificada.
4. **30 regras da NT 2025.002** (`app/analise/regras.py`), cada uma com o código da NT, o texto em
   `trecho regra:<código>` e um teste que a dispara:

   | grupo | regras |
   |---|---|
   | existência e tabelas (CST e cClassTrib do IT 2025.002) | UB12-10, UB13-10, UB14-10 |
   | grupos conforme os indicadores do CST (gIBSCBS, gIBSCBSMono, gTransfCred, gAjusteCompet, gCredPresIBSZFM) | UB13-20, UB13-30, UB13-39, UB13-40, UB13-44, UB13-45, UB112-10, UB112-20, UB131-20, UB131-30 |
   | alíquotas por ano | UB18-10 (IBS UF), UB37-10 (IBS município), UB56-10 (CBS) |
   | valores calculados | UB35-10 (vIBSUF), UB67-10 (vCBS) |
   | diferimento e redução conforme os indicadores do CST | UB22-10, UB22-20, UB26-10, UB26-20, UB45-10 |
   | totais | W34-10, W35-10, W38-10, W41-10, W46-10, W47-10, W53-10 |

   Tolerância de R$ 0,01 nos valores, como a NT. Os indicadores (`IndDiferimento`,
   `IndReducaoAliq`, `IndExigeTrib`, `IndMonofasica`, `IndTransferenciaCred`, `IndAjusteCompet`,
   `IndCredPresIbsZfm`, `IndTribRegular`) vêm de `tabela_codigo`, vigentes na data de referência.
5. **A gravidade vem da situação da regra** (`regra_vigencia`, para o CRT e o modelo do documento,
   na data de referência escolhida na tela), não do código:
   - 🔴 rejeição: regra `definida` e em vigor;
   - 🔵 informação: regra `definida` com início futuro ou de implementação futura (a SEFAZ ainda não
     rejeita por ela);
   - 🟡 atenção: regra `incerta`, ou sem linha de vigência para o CRT e o modelo;
   - sem achado: regra `não aplicável`, `sem efeitos` ou encerrada por outra NT. Elas são listadas
     em "regras que o documento viola, mas não se aplicam".
6. **Limites registrados no resultado e na tela:** exceções que dependem de fatos fora do XML (ZFM e
   ALC na UB56-10, documento referenciado de antes de 2027, combustíveis da tabela ANP) não são
   avaliadas; o Imposto Seletivo e as demais regras da NT não são verificados.
6a. **Alíquota sem valor na NT (21/12/2026):** a UB56-10 fixa a CBS só para 2025 e 2026, e a UB18-10
   e a UB37-10 fixam o IBS só até 2028; depois, a NT diz "alíquota de referência a ser publicada".
   A regra não confere esses anos, e o resultado registra em `limites`, para o documento, qual
   alíquota não foi conferida e por quê (`limites_do_documento`), em vez de ficar em silêncio.
   Quando a alíquota de referência for publicada, ela entra nas tabelas de `regras.py`, com a fonte.
6b. **De quando são os dados (21/12/2026):** o resultado traz `atualizacao`: o pacote do XSD e a
   data dele, a última coleta bem-sucedida das NTs, das tabelas e dos avisos (vale a mais antiga
   das três) e a curadoria pendente. Mais de 2 dias sem coleta, ou nenhuma, marca
   `coleta_atrasada`: a tela mostra um alerta e o chat avisa no começo da resposta.
7. **Persistência** (`analise_xml`, migração 0012): só o resultado estruturado, nunca o XML.
   Expira em 7 dias. `POST /xml/analisar` (upload) devolve o resultado com o `id`;
   `GET /xml/analises/{id}` o recarrega.
8. **Explicar com IA:** a ferramenta `analisar_xml(arquivo_id)` devolve o resultado, e o ID de
   trecho da regra violada entra em `recuperados` e nos documentos citáveis: a explicação cita a NT
   pelo `regra_trecho_id`. O botão da tela abre o chat com a pergunta e a data da análise. O prompt
   manda respeitar a gravidade, não acrescentar nem retirar achados e não pedir CPF, CNPJ ou o
   conteúdo do XML.
9. **Interface** (`/xml`): arrastar e soltar (ou escolher), data de referência, resumo do
   documento, estado do XSD, tabela de achados (gravidade, regra, item e caminho, encontrado,
   esperado, situação da regra), totais informados × soma dos itens, e limites. O proxy do Next
   repassa o multipart, com limite de 6 MB.

## Verificação

- 29 testes de regras (uma mutação do XML por regra, mais exceções, anos, tolerância e recálculo),
  mais os da rota, da gravidade e da ferramenta; 4 de componente.
- Teste visual no Chrome (3/12/2026): XML com erros e XML limpo pela interface, com o resultado
  conferido em tela. Sem erros de console.
- **"Explicar com IA" (04/12/2026, Claude real, pela tela):** o botão do achado UB56-10 abriu o chat, e a
  resposta citou a regra da NT 2025.002 (chip), o valor encontrado (1,0000) e o esperado (0,9), a
  gravidade 🔴, a vigência (definida desde 05/10/2026) e o limite da exceção 3 que o validador não avalia.
- Teste de aceite do sistema no ar (`make aceite`): páginas, explorador, XML, ingestão, coletor e chat, tudo certo.

## Consequências

- A cobertura (30 regras) é uma prova de conceito, como o PROMPT.md prevê. Cada regra nova é uma
  função em `regras.py`, com o código da NT e um caso em `test_analise_regras.py`.
- Atualizar o pacote de schemas quando sair uma nova NT com leiaute.
