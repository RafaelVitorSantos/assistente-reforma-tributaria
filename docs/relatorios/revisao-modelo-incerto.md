# Revisão: regras com modelo incerto

Gerado em 28/11/2026. **Nada aqui foi aplicado à base.** As propostas aguardam a confirmação do especialista.

## 1. Variantes "a" sem modelo (NT 2025.002 v1.53)

A célula Modelo está vazia no PDF, e a introdução da NT não define o que significa célula vazia. Os recortes de página estão em `nt-2025.002-modelo-vazio/`. Hoje as 8 linhas de vigência de cada regra estão `incerta`.

**Proposta:** usar o modelo da regra base (mesmo campo, sem o sufixo "a") como **derivado**, com `fonte = "derivada: regra base <código>"` e uma nota. As linhas passariam de `incerta` para a vigência calculada normalmente para esses modelos.

| regra | p. | grupo | regra base | modelo da base | proposta |
|---|---|---|---|---|---|
| UB88a-10 | 55 | id: UB88, grupo: gIBSMonoAdRem/gMonoRet | UB88-10 | 55/65 | 55/65 (derivada) |
| UB93a-10 | 58 | id: UB93, grupo: gIBSMonoAdValorem/gMonoRet | UB93-10 | 55/65 | 55/65 (derivada) |
| UB98a-10 | 61 | id: UB98, grupo: gCBSMonoAdRem/gMonoRet | UB98-10 | 55/65 | 55/65 (derivada) |
| UB103a-10 | 63 | id: UB103, grupo: gCBSMonoAdValorem/gMonoRet | UB103-10 | 55/65 | 55/65 (derivada) |

Texto das regras, para comparar:

- **UB88a-10**: Se informado o grupo gMonoRet do IBS Ad Rem (id: UB88, grupo: gIBSMonoAdRem/gMonoRet): - vIBSMonoRet do IBS Ad Rem (id: UB88a) deve ser resultante de: - Se cProdANP igual a Gasolina C ou suas variações (cProdANP consta na lista abaixo): vIBSMonoRet = (qCombPetro × adRemIBSCombPetro) + (qBioComb × adRemIBSBioComb), onde: qCombPetro = qTrib × (1 - pBio) qBioComb = qTrib × (1 - pBio) × pBioObrig / (1
  - base **UB88-10** (55/65): Se informado o grupo gIBSMonoAdRem (id: UB85a): - Se cClassTrib possui indicador que exige Tributação Monofásica de Combustível cobrada anteriormente (ind_gMonoRet = 1): - Não informado o grupo gMonoRet do IBS Ad Rem (id: UB88, grupo: gIBSMonoAdRem/gMonoRet) Observação 1: Consultar Tabela de Código 
- **UB93a-10**: Se informado o grupo gMonoRet do IBS Ad Valorem (id: UB93, grupo: gIBSMonoAdValorem/gMonoRet): - vIBSMonoRet do IBS Ad Valorem (id: UB93a) deve ser resultante de: - Se cProdANP igual a Gasolina C ou suas variações (cProdANP consta na lista abaixo): vIBSMonoRet = (qCombPetro × vRefCombPetro × pAliqIBSCombPetro) + (qBioComb × vRefBioComb × pAliqIBSBioComb), onde: qCombPetro = qTrib × (1 - pBio) qBio
  - base **UB93-10** (55/65): Se informado o grupo gIBSMonoAdValorem (id: UB90): - Se cClassTrib possui indicador que exige Tributação Monofásica de Combustível cobrada anteriormente (ind_gMonoRet = 1): - Não informado o grupo gMonoRet do IBS Ad Valorem (id: UB93, grupo: gIBSMonoAdValorem/gMonoRet) Observação 1: Consultar Tabela
- **UB98a-10**: Se informado o grupo gMonoRet da CBS Ad Rem (id: UB98, grupo: gCBSMonoAdRem/gMonoRet): - vCBSMonoRet da CBS Ad Rem (id: UB98a) deve ser resultante de: - Se cProdANP igual a Gasolina C ou suas variações (cProdANP consta na lista abaixo): vCBSMonoRet = (qCombPetro × adRemCBSCombPetro) + (qBioComb × adRemCBSBioComb), onde: qCombPetro = qTrib × (1 - pBio) qBioComb = qTrib × (1 - pBio) × pBioObrig / (1
  - base **UB98-10** (55/65): Se informado o grupo gCBSMonoAdRem (id: UB95a): - Se cClassTrib possui indicador que exige Tributação Monofásica de Combustível cobrada anteriormente (ind_gMonoRet = 1): - Não informado o grupo gMonoRet da CBS Ad Rem (id: UB98, grupo: gCBSMonoAdRem/gMonoRet) Observação: Consultar Tabela de Código de
- **UB103a-10**: Se informado o grupo gMonoRet da CBS Ad Valorem (id: UB103, grupo: gCBSMonoAdValorem/gMonoRet): - vCBSMonoRet da CBS Ad Valorem (id: UB103a) deve ser resultante de: - Se cProdANP igual a Gasolina C ou suas variações (cProdANP consta na lista abaixo): vCBSMonoRet = (qCombPetro × vRefCombPetro × pAliqCBSCombPetro) + (qBioComb × vRefBioComb × pAliqCBSBioComb), onde: qCombPetro = qTrib × (1 - pBio) qB
  - base **UB103-10** (55/65): Se informado o grupo gCBSMonoAdValorem (id: UB100): - Se cClassTrib possui indicador que exige Tributação Monofásica de Combustível cobrada anteriormente (ind_gMonoRet = 1): - Não informado o grupo gMonoRet da CBS Ad Valorem (id: UB103, grupo: gCBSMonoAdValorem/gMonoRet) Observação: Consultar Tabela

## 2. W16-40, W16-50, W16-60 (NT 2026.002 v1.11, p. 19): resolvidas pelo parser, conferir

Não eram célula vazia. Eram dois defeitos de extração, já corrigidos (`PARSER_VERSAO` 2026-11-28.5):

- Na v1.11 o "55/" de "55/65" está **riscado em vermelho**. A limpeza também apagava o "6" vizinho, porque o critério era sobreposição e não o centro do caractere. Agora o modelo sai **65**, como o texto novo da regra ("Se NFC-e com valor total superior a R$ 10.000,00…").
- O detector de tabela partia a célula da regra (só "Se"). Agora ela é lida por recorte da coluna.

| regra | modelo (v1.11) | modelo (v1.10a) | texto (v1.11) |
|---|---|---|---|
| W16-40 | 65 | 55/65 | Se NFC-e com valor total superior a R$ 10.000,00 ou outro valor definido pela UF: - Código do Destinatário não informado (tag:dest/CNPJ, des |
| W16-50 | 65 | 55/65 | Se NFC-e com valor total superior a R$ 10.000,00: - Nome do Destinatário não informado (tag:dest/xNome) Observação: Regra de Validação opcio |
| W16-60 | 65 | 55/65 | Se NFC-e com valor total superior a R$ 10.000,00: - Endereço do Destinatário não informado (tag:dest/enderDest) Observação: Regra de Validaç |

**A confirmar:** a v1.11 restringe as W16 à NFC-e (65), revertendo a extensão à NF-e com DANFE Simplificado Tipo 2 feita na v1.10. É o que o riscado mostra.

## 3. Regras de evento sem coluna Modelo (fora das 7, para decisão)

As tabelas de regras de evento não têm coluna Modelo. Na v1.53 são 29 regras: 1P06-10, 1P10-10, 1P20-10, 1P24-10, 2P12-10, 2P21-05, 2P21-10, 2P21-10~2, 2P21-10~3, 2P21-10~4, 2P24-05, 2P24-10, 2P24-10~2, 2P24-10~3, 2P24-10~4, 2P25-10, 2P25-10~2, 2P25-10~3, 2P25a-10, 2P26-10, 2P26-10~2, 2P26-10~3, 2P26-10~4, 2P26-20, 2P28-10, 2P29-10, 2P30-10, 2P30-20, P23-10. Todas as linhas estão `incerta`. A 2P12-10 rejeita "Modelo DFe = 65-NFCe", o que sugere eventos só da NF-e (55). **Pergunta:** aplicar modelo 55 às regras de evento, como derivado da 2P12-10? Ou manter `incerta`?
