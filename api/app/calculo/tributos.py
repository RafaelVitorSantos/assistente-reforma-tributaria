"""Cálculo do IBS (UF e município) e da CBS de um item, pelas fórmulas da NT 2025.002.

Determinístico e em `Decimal`: o modelo de IA nunca calcula, só explica o que sai daqui. As
alíquotas vêm da tabela `aliquota_tributo` (só linhas aprovadas); as fórmulas são as das regras de
validação da NT 2025.002 v1.61, citadas em cada passo:

- alíquota efetiva com redução (UB28-10, UB47-10, UB66-10):
  pAliqEfet = p × (1 − pRedAliq/100) [× (1 − gCompraGov/pRedutor/100), se compra governamental];
- valor (UB35-10, UB54-10, UB67-10):
  v = ((vBC − vRedBC) × alíquota/100) − vDif − vDevTrib, com tolerância de 0,01 na validação;
- IBS do item (UB54a-10): vIBS = vIBSUF + vIBSMun − vCredPres (se indDeduzCredPres = 1);
- tributação regular no cClassTrib (exceção 1 das UB18-10, UB37-10 e UB56-10): alíquota zero.

Arredondamento: a NT não diz o modo. Usamos meia unidade para cima (ROUND_HALF_UP), 2 casas nos
valores e 4 na alíquota efetiva (o leiaute dá 3v2-4), como o validador já fazia. Está nas
pendências do PROGRESSO.md para o analista fiscal confirmar.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.analise.regras import Aliquota

ZERO = Decimal(0)
CEM = Decimal(100)
CENTAVO = Decimal("0.01")
QUATRO_CASAS = Decimal("0.0001")
FONTE_FORMULAS = ("NT 2025.002", "1.61")

TRIBUTOS = ("IBS_UF", "IBS_MUN", "CBS")
ROTULOS = {"IBS_UF": "IBS da UF", "IBS_MUN": "IBS do município", "CBS": "CBS"}
# tributo -> (regra do valor, regra da alíquota efetiva, regra da alíquota, tag da alíquota)
REGRAS = {
    "IBS_UF": ("UB35-10", "UB28-10", "UB18-10", "pIBSUF"),
    "IBS_MUN": ("UB54-10", "UB47-10", "UB37-10", "pIBSMun"),
    "CBS": ("UB67-10", "UB66-10", "UB56-10", "pCBS"),
}
REGRA_VIBS = "UB54a-10"


def _dinheiro(v: Decimal) -> Decimal:
    return v.quantize(CENTAVO, rounding=ROUND_HALF_UP)


def _pct(v: Decimal) -> Decimal:
    return v.quantize(QUATRO_CASAS, rounding=ROUND_HALF_UP)


def _s(v: Decimal) -> str:
    return f"{v:f}"


@dataclass(frozen=True)
class EntradaCalculo:
    base_calculo: Decimal  # gIBSCBS/vBC
    data_emissao: date
    ambiente: str = "producao"
    reducao_base_ibs: Decimal = ZERO  # vRedBCIBS
    reducao_base_cbs: Decimal = ZERO  # vRedBCCBS
    reducao_aliquota: dict[str, Decimal] = field(default_factory=dict)  # pRedAliq por tributo
    redutor_compra_governamental: Decimal | None = None  # gCompraGov/pRedutor
    diferimento: dict[str, Decimal] = field(default_factory=dict)  # vDif por tributo
    devolucao_tributos: dict[str, Decimal] = field(default_factory=dict)  # vDevTrib por tributo
    tributacao_regular: bool = False  # cClassTrib com IndTribRegular
    credito_presumido_deduzido: Decimal = ZERO  # vCredPres, quando indDeduzCredPres = 1


class ErroCalculo(ValueError):
    pass


def _validar(e: EntradaCalculo) -> None:
    if e.base_calculo < ZERO:
        raise ErroCalculo("base de cálculo negativa")
    if e.ambiente not in ("producao", "homologacao"):
        raise ErroCalculo("ambiente deve ser producao ou homologacao")
    for nome, mapa in (
        ("reducao_aliquota", e.reducao_aliquota),
        ("diferimento", e.diferimento),
        ("devolucao_tributos", e.devolucao_tributos),
    ):
        if set(mapa) - set(TRIBUTOS):
            raise ErroCalculo(f"{nome}: tributos válidos são {', '.join(TRIBUTOS)}")
    for trib, red in e.reducao_aliquota.items():
        if not ZERO <= red <= CEM:
            raise ErroCalculo(f"redução de alíquota de {trib} fora de 0 a 100")
    if e.redutor_compra_governamental is not None and not (
        ZERO <= e.redutor_compra_governamental <= CEM
    ):
        raise ErroCalculo("redutor de compra governamental fora de 0 a 100")


def _aliquota_producao(
    aliquotas: list[Aliquota], tributo: str, d: date
) -> tuple[Aliquota | None, int]:
    linhas = [
        a for a in aliquotas if a.tributo == tributo and a.ambiente == "producao" and a.cobre(d)
    ]
    return (linhas[0] if len(linhas) == 1 else None), len(linhas)


def calcular(e: EntradaCalculo, aliquotas: list[Aliquota]) -> dict[str, Any]:
    """Resultado por tributo, com a conta escrita e as regras citáveis. Levanta ErroCalculo."""
    _validar(e)
    tributos: dict[str, Any] = {}
    regras_usadas: set[str] = set()
    for trib in TRIBUTOS:
        r_valor, r_efetiva, r_aliq, tag = REGRAS[trib]
        linha, n = _aliquota_producao(aliquotas, trib, e.data_emissao)
        if linha is None:
            tributos[trib] = {
                "calculado": False,
                "motivo": (
                    "a tabela de alíquotas aprovadas não tem valor para essa data de emissão"
                    if n == 0
                    else "a tabela tem mais de uma alíquota aprovada para essa data (conflito)"
                ),
            }
            continue
        regras_usadas.update({r_valor, r_aliq})
        passos: list[str] = []
        if e.tributacao_regular:
            aliquota = ZERO
            origem = f"zero: cClassTrib com tributação regular (exceção 1 da {r_aliq})"
        else:
            aliquota = linha.valor
            origem = f"tabela de alíquotas ({linha.fonte or 'aliquota_tributo'})"
        passos.append(f"{tag} = {_s(aliquota)}% — {origem}")
        red = e.reducao_aliquota.get(trib)
        if red is not None and not e.tributacao_regular:
            regras_usadas.add(r_efetiva)
            fator_gov = ""
            efetiva = aliquota * (1 - red / CEM)
            if e.redutor_compra_governamental is not None:
                efetiva *= 1 - e.redutor_compra_governamental / CEM
                fator_gov = f" × (1 − {_s(e.redutor_compra_governamental)}/100)"
            efetiva = _pct(efetiva)
            passos.append(
                f"pAliqEfet = {_s(aliquota)} × (1 − {_s(red)}/100){fator_gov} = {_s(efetiva)}% "
                f"({r_efetiva})"
            )
            aliquota = efetiva
        red_bc = e.reducao_base_cbs if trib == "CBS" else e.reducao_base_ibs
        vdif = e.diferimento.get(trib, ZERO)
        vdev = e.devolucao_tributos.get(trib, ZERO)
        bruto = (e.base_calculo - red_bc) * aliquota / CEM - vdif - vdev
        valor = _dinheiro(bruto)
        passos.append(
            f"valor = (({_s(e.base_calculo)} − {_s(red_bc)}) × {_s(aliquota)}/100) − {_s(vdif)} − "
            f"{_s(vdev)} = {_s(valor)} ({r_valor})"
        )
        resultado: dict[str, Any] = {
            "calculado": True,
            "aliquota_tabela": _s(linha.valor),
            "aliquota_aplicada": _s(aliquota),
            "valor": _s(valor),
            "passos": passos,
            "vigencia_da_aliquota": {"inicio": linha.inicio, "fim": linha.fim},
        }
        if valor < ZERO:
            resultado["atencao"] = "valor negativo: confira diferimento e devolução informados"
        if e.ambiente == "homologacao":
            extras = sorted(
                {
                    a.valor
                    for a in aliquotas
                    if a.tributo == trib and a.ambiente == "homologacao" and a.cobre(e.data_emissao)
                }
            )
            if extras:
                resultado["homologacao_aceita_tambem"] = [_s(v) for v in extras]
        tributos[trib] = resultado
    vibs = None
    uf, mun = tributos["IBS_UF"], tributos["IBS_MUN"]
    if uf.get("calculado") and mun.get("calculado"):
        regras_usadas.add(REGRA_VIBS)
        total = _dinheiro(
            Decimal(uf["valor"]) + Decimal(mun["valor"]) - e.credito_presumido_deduzido
        )
        vibs = {
            "valor": _s(total),
            "passo": f"vIBS = {uf['valor']} + {mun['valor']} − "
            f"{_s(e.credito_presumido_deduzido)} = {_s(total)} ({REGRA_VIBS})",
        }
    return {
        "entrada": {
            "base_calculo": _s(e.base_calculo),
            "data_emissao": e.data_emissao,
            "ambiente": e.ambiente,
        },
        "tributos": tributos,
        **({"vIBS": vibs} if vibs else {}),
        "fonte_das_formulas": f"{FONTE_FORMULAS[0]} v{FONTE_FORMULAS[1]}",
        "regras": sorted(regras_usadas),
        "arredondamento": "meia unidade para cima; 2 casas nos valores, 4 na alíquota efetiva "
        "(a NT não fixa o modo: pendente de confirmação do analista fiscal)",
    }
