# ADR 0012 — Precedência entre NTs, adiamento de validações e modelos derivados

- **Status:** aceito
- **Data:** 2026-11-29
- **Relacionados:** ADR 0006 (vigência por CRT × modelo), ADR 0010 (ingestão de NTs), ADR 0011 (atos)

## 1. Mesmo código de regra em mais de uma NT

Decisão do especialista (29/11/2026): **prevalece o documento publicado mais recentemente que trata a
regra, a partir da vigência dele. O anterior fica encerrado nessa data, com histórico.**

- **"Trata a regra"** = a versão em que a NT **criou ou alterou** a regra pela última vez. Repetir a
  regra sem mudança numa versão nova não conta. Motivo: pela publicação da versão ativa, quatro dos
  sete códigos empatam (NT 2025.002 v1.53, 2026.007 v1.11 e 2026.008 v1.01 saíram em 30/10/2026).
  **Empate** (mesma data; confirmado em 29/11/2026): não se desempata. As linhas `definida` das NTs
  empatadas ficam `incerta`, com a data prevista de cada uma na nota. Hoje não há empate.
- **Por CRT × modelo.** Quando a linha que prevalece é `definida`, a linha anterior termina no início
  dela (`vigencia_fim`). Se a anterior começaria na mesma data ou depois, vira `sem_efeitos`. Quando
  a que prevalece não tem data (`implementacao_futura`, `incerta`), a anterior **continua valendo** e
  a nota registra isso.
- **Remoção por outra NT** ("Regras de validação removidas: UB16-10" no histórico da NT 2026.008
  v1.00): encerra a vigência na data de produção da linha que remove. Linha que nunca teve data
  (`implementacao_futura`, `incerta`) e foi removida vira `sem_efeitos`: não vai produzir efeitos.
- **Aplicado em 29/11/2026:** 7 códigos e 11 linhas de `regra_vigencia` alteradas (B25-80, B25-90 ×2,
  VC02-04 e VC02-40 por precedência; UB16-10 ×6 por remoção). B25b-20, VB01-10 e VB01-20 só
  recebem nota, porque a NT que prevalece não tem data de produção para elas.
- **Histórico:** notas marcadas com `[precedência]` em `regra_vigencia.nota` e
  `regra_validacao.metadados.precedencia` / `removida_por`. A etapa roda no fim do `ingerir-nt` e
  pelo comando `precedencia-nt`; é idempotente (linha já marcada não muda de novo). Só as versões
  ativas entram.
- Relatório: `docs/relatorios/precedencia-entre-nts.md` (códigos, NT que prevalece e linhas
  alteradas).

## 2. Adiamento de validações (notícia do CGIBS de 06/08/2026): não confirmado como ato

A notícia diz que "a medida formalizada pelo Ato Técnico Conjunto nº 01/2026 refere-se
exclusivamente ao adiamento do início das validações das regras relacionadas ao IBS e à CBS…
inicialmente previstas para 03 de agosto de 2026". O **texto** do ATC RFB/CGIBS nº 1, de 31/07/2026
(PDF oficial no site do CGIBS), **não adia nem suspende** nada: ele aprova a NT 2026.002 v1.10, a NT
2025.002 v1.51 e a NT 2026.007 v1.00 e ratifica versões anteriores. Não lista regras nem datas. Os
ATC 8/2026 e 10/2026 também são só aprovações de versões.

Por isso a camada "(1) ato que suspende ou adia a validação" **não foi criada**, e nenhuma linha de
`regra_vigencia` mudou. O adiamento aparece nas próprias NTs: a v1.52 da NT 2025.002 riscou as
datas de 03/08/2026 e pôs "implementação futura". Ainda há linhas `definida` com produção em
03/08/2026 nas versões ativas (46 na NT 2025.002 v1.53 e 488 na NT 2026.002 v1.11). Sem um texto
normativo que diga quais regras foram adiadas, não há como separá-las.

Se surgir um ato com essa lista, a precedência técnica passa a ser: (1) ato que suspende ou adia >
(2) observação da regra > (3) cronograma > (4) histórico de versões ou data derivada.

**Verificação dos ATCs 2 a 9/2026** (29/11/2026, PDFs oficiais do site do CGIBS): todos aprovam
documentação técnica (NF-e/NFC-e, DeRE, split payment, NFS-e, NFAg, NFGas) ou tratam de trabalhos
conjuntos (ATC 9). Nenhum suspende ou adia validações. Decisão do especialista: as linhas `definida`
com produção em 03/08/2026 nas versões ativas recebem o alerta `[alerta-adiamento]` na nota e em
`regra_validacao.metadados.alertas`, e o chat mostra "⚠️ há notícia oficial do CGIBS sobre adiamento
de validações sem ato que liste as regras; confirme na SEFAZ" (etapa `marcar_alerta_adiamento`, no
fim do `ingerir-nt`).

## 3. Modelos derivados (coluna Modelo vazia ou ausente)

- **Variantes "a"** (UB88a-10, UB93a-10, UB98a-10, UB103a-10): modelo da regra base (UB88-10 etc.,
  55/65), `regra_validacao.metadados.modelos_fonte = "derivada: regra base …"`, e a nota de cada
  linha aplicável registra a derivação.
- **Regras de evento** (tabelas sem coluna Modelo): vale o "Modelo:" declarado na descrição do
  próprio evento ("8.4. Evento: …" / "• Modelo: NF-e modelo 55"), como `derivada: descrição do
  evento`. Sem declaração, a regra continua `incerta`. Não se generaliza por uma regra (ex.: a
  2P12-10). Subseções (8.4.1, 8.4.3) não encerram o evento; um título do mesmo nível ou acima sim.
- **W16-40/50/60** (NT 2026.002): modelo 65 a partir da v1.11, extraído do próprio PDF ("55/"
  riscado). Confirmado.

## 4. NT 2026.005 (Simples Nacional)

- Produção pela linha geral do histórico (16/11/2026), com a observação da regra prevalecendo. A
  linha "Criação do Evento…" (implementação futura) não vale para as regras: linhas de evento não
  são linhas gerais.
- `documento_fonte.metadados.obrigatoriedade_legal = "simples"`: a resposta sobre essas regras mostra
  também a camada legal do Simples (`obrigatoriedade_emissao`, CRT 1, 2, 4: NF-e/NFC-e a partir de
  01/03/2027, Ato Conjunto RFB/CGIBS 4/2026, art. 1º, § 1º, II, redação do AC 7/2026). Eval rt-010.

## 5. A data de uma linha do cronograma vale para a alteração que ela introduz

Decisão do especialista (29/11/2026). Implementação (`vigencia_nt.calcular`, `historia_modelos`):
para cada modelo, só contam as linhas do cronograma a partir da versão em que o modelo entrou na
regra (início da última sequência contínua), e a linha de uma versão que **estendeu** a regra a outro
modelo vale só para o modelo acrescentado. "Estende e desfaz" (modelo acrescentado e depois
retirado): a janela da extensão termina na publicação da versão que o retirou; se ela começaria
nessa data ou depois, ou nunca teve data, vira `sem_efeitos`.

Busca nas 31 versões das 7 NTs (história de modelos de cada regra):
- **"Estende e desfaz": nenhum caso.**
- **Extensão:** só a C18-10 (NT 2026.002, 55 → 55/65 na v1.10).
- **Modelo retirado sem extensão anterior** (decisão de 29/11/2026): o modelo termina na
  **produção** da versão que o retirou; se essa versão não tem data de produção no próprio
  cronograma, o modelo antigo continua valendo (como na B25b-20). Linha que começaria nessa data ou
  depois, ou que nunca teve data, vira `sem_efeitos`; linha `incerta` recebe nota ("se produziu
  efeitos, terminou nessa data"). Regra **removida e recriada** (ex.: UB63-10, ausente da v1.01 à
  v1.36) não é retirada de modelo: a versão sem a regra entra na história como lacuna.

**W16-40/50/60.** A regra já era 55/65 na v1.00; a v1.11 riscou o "55/". Modelo 65 da W16-40:
15/06/2026 (linha da v1.00 "Alteração da regra W16-40 que permite que cada UF defina o valor limite
para emissão de NFC-e (mod. 65)…"). Modelo 55 das três e modelo 65 da W16-50/60: `incerta`, com as
datas candidatas na nota (03/08/2026, linha da v1.00 "Atualização de domínio… e de regras de
validação"; 05/10/2026, linha da v1.10 "Criação da regra BA02-35 e VC02-40…").

**Regra geral (especialista, 29/11/2026):** caso residual que exija mais de uma rodada de
investigação fica `incerta`, com as candidatas e os dispositivos na nota.

**Linha de entrada e regras criadas depois dela** (29/11/2026, consequência do princípio). A data
derivada da "linha de entrada" (NT 2025.002: v1.30, "Entrada do schema, das Regras de Validação…",
10/11/2025) só vale para regras que já existiam nessa versão. Regra criada ou recriada depois dela, e
sem linha de cronograma a partir da sua criação, fica `incerta` ("regra criada/recriada na vX, sem
linha de cronograma a partir dela"). Antes, essas regras saíam com produção em 10/11/2025, anterior à
própria existência delas. Efeito na versão ativa: 62 regras da NT 2025.002 (49 criadas na v1.50, 9 na
v1.40, 2 na v1.51, 1 na v1.33 e 1 na v1.52) e 3 da NT 2026.007 (criadas na v1.10).
**Decidido (29/11/2026):** regra criada numa versão posterior à linha de entrada e sem linha própria
usa a linha geral de regras de validação da **própria versão de criação**, se houver: as 49 da v1.50
(tributação monofásica, UB85a a UB105) recebem 16/11/2026, fonte "derivada: linha da v1.50
('Reformulação do layout da tributação monofásica…')". As outras 13 da NT 2025.002 e as 3 da NT
2026.007 ficam `incerta`. Princípio aceito: uma data derivada não vale para regras criadas depois da
versão de onde ela vem.

## 6. Avisos do Portal DF-e: camada mais alta (30/11/2026)

Ordem das camadas para a data de produção de uma regra: **ato ou aviso que adia/suspende >
observação da regra > cronograma > histórico/derivada**. Os avisos são aplicados depois do cálculo
de vigência de cada NT e antes da precedência entre NTs, que então encerra as regras na data já
adiada. Detalhes, critérios e efeito na base: ADR 0019.
