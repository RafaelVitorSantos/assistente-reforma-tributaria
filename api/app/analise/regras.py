"""30 regras de validação da NT 2025.002 (prova de conceito da Fase 3; ADR 0022).

Cada regra é uma função pura `(Documento, Tabelas) -> [Achado]`, com o código da regra da NT. Quem
decide se o achado é rejeição, aviso ou informação é a situação de vigência da regra para o CRT e o
modelo do documento, na data de referência (`app.analise.servico`); a regra só diz se o documento a
viola. O texto de cada regra está na NT (trecho `regra:<código>`) e é citado na explicação.

Limites desta versão (registrados no resultado): exceções que dependem de fatos fora do XML (ex.:
emitente e destinatário na mesma área incentivada ZFM/ALC; documento referenciado emitido antes
de 2027; combustíveis da tabela ANP) não são avaliadas; nesses casos a regra não acusa o
documento, e o limite fica registrado no resultado.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.analise.leitura import Documento, Item, No

TOLERANCIA = Decimal("0.01")
ZERO = Decimal(0)
CEM = Decimal(100)


@dataclass(frozen=True)
class Achado:
    codigo: str  # código da regra da NT ("UB56-10")
    mensagem: str
    item: int | None = None
    caminho: str = ""
    encontrado: str | None = None
    esperado: str | None = None


@dataclass(frozen=True)
class Aliquota:
    """Uma linha aprovada de `aliquota_tributo` (migration 0017)."""

    tributo: str  # IBS_UF | IBS_MUN | CBS
    ambiente: str  # producao | homologacao (valor aceito além do de produção)
    inicio: date
    fim: date | None  # exclusivo
    valor: Decimal  # percentual
    fonte: str = ""  # "NT 2025.002 v1.61, regra UB18-10"

    def cobre(self, d: date) -> bool:
        return self.inicio <= d and (self.fim is None or d < self.fim)


@dataclass
class Tabelas:
    """CST e cClassTrib vigentes (tabela_codigo), com os indicadores do IT 2025.002, e as alíquotas
    aprovadas (aliquota_tributo)."""

    cst: dict[str, dict[str, Any]] = field(default_factory=dict)
    cclasstrib: dict[str, dict[str, Any]] = field(default_factory=dict)
    aliquotas: list[Aliquota] = field(default_factory=list)


def aliquotas_aceitas(t: Tabelas, tributo: str, d: date, ambiente: str) -> set[Decimal]:
    """Valores aceitos para o tributo num documento emitido em `d`. Vazio = tabela sem valor.

    Em homologação vale o de produção e, além dele, o que a tabela registra para homologação.
    """
    ambientes = ("producao",) if ambiente == "producao" else ("producao", "homologacao")
    return {
        a.valor
        for a in t.aliquotas
        if a.tributo == tributo and a.ambiente in ambientes and a.cobre(d)
    }


def _arred(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _fmt(v: Decimal | None) -> str | None:
    return None if v is None else f"{v:f}"


def _dif(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) > TOLERANCIA


def _caminho(item: Item, resto: str) -> str:
    return f"/NFe/infNFe/det[{item.n}]/imposto/IBSCBS/{resto}"


def _cst(item: Item, t: Tabelas) -> dict[str, Any]:
    cod = item.ibscbs.txt("CST") if item.ibscbs else None
    return t.cst.get(cod or "", {})


def _trib_regular(item: Item, t: Tabelas) -> bool:
    cod = item.ibscbs.txt("cClassTrib") if item.ibscbs else None
    return bool(t.cclasstrib.get(cod or "", {}).get("IndTribRegular"))


# ---------------------------------------------------------------- itens: existência e tabelas


def ub12_10(doc: Documento, _t: Tabelas) -> list[Achado]:
    """Grupo IBSCBS não informado. Exceções avaliáveis: finNFe 2 (complementar) e 4 (devolução)."""
    if doc.finalidade in (2, 4):
        return []
    return [
        Achado("UB12-10", "Grupo IBSCBS não informado", i.n, f"/NFe/infNFe/det[{i.n}]/imposto")
        for i in doc.itens
        if i.ibscbs is None and i.no.achar("prod/cProdANP") is None
    ]


def ub13_10(doc: Documento, t: Tabelas) -> list[Achado]:
    out = []
    for i in doc.itens_com_ibscbs():
        cod = i.ibscbs.txt("CST") if i.ibscbs else None
        if cod and cod not in t.cst:
            out.append(
                Achado(
                    "UB13-10", "CST do IBS/CBS informado inexistente", i.n, _caminho(i, "CST"), cod
                )
            )
    return out


# (grupo, indicador do CST, regra "informado indevidamente", regra "não informado", mensagem,
#  dispensa o "não informado" na perda em estoque)
_GRUPOS_POR_CST = (
    ("gIBSCBS", "IndExigeTrib", "UB13-20", "UB13-30", "gIBSCBS", True),
    ("gIBSCBSMono", "IndMonofasica", "UB13-39", "UB13-40", "gIBSCBSMono", True),
    (
        "gTransfCred",
        "IndTransferenciaCred",
        "UB13-44",
        "UB13-45",
        "de transferência de crédito",
        False,
    ),
    ("gAjusteCompet", "IndAjusteCompet", "UB112-10", "UB112-20", "de Ajuste de Competência", False),
    (
        "gCredPresIBSZFM",
        "IndCredPresIbsZfm",
        "UB131-20",
        "UB131-30",
        "de crédito presumido do IBS na ZFM",
        False,
    ),
)


def grupos_por_cst(doc: Documento, t: Tabelas) -> list[Achado]:
    """Presença dos grupos do IBSCBS conforme os indicadores do CST (tabela do IT 2025.002).

    ind_gIBSCBS = IndExigeTrib, ind_gIBSCBSMono = IndMonofasica, ind_gTransfCred =
    IndTransferenciaCred, ind_gAjusteCompet = IndAjusteCompet e ind_gCredPresIBSZFM =
    IndCredPresIbsZfm. UB13-30 e UB13-40 ("não informado") não valem em nota de débito de perda
    em estoque (tpNFDebito = 07). Tabela sem o indicador não é julgada.
    """
    out = []
    perda_estoque = doc.tp_nf_debito == "07"
    for i in doc.itens_com_ibscbs():
        info = _cst(i, t)
        if not info or i.ibscbs is None:
            continue
        cst = i.ibscbs.txt("CST")
        for grupo, indicador, indevido, exigido, rotulo, dispensa_perda in _GRUPOS_POR_CST:
            if indicador not in info:
                continue
            presente = i.ibscbs.tem(grupo)
            permite = bool(info[indicador])
            if presente and not permite:
                msg = f"Grupo {rotulo} informado indevidamente"
                out.append(Achado(indevido, msg, i.n, _caminho(i, grupo), f"CST {cst}"))
            elif not presente and permite and not (dispensa_perda and perda_estoque):
                msg = f"Grupo {rotulo} não informado"
                out.append(Achado(exigido, msg, i.n, _caminho(i, grupo), f"CST {cst}"))
    return out


def ub14_10(doc: Documento, t: Tabelas) -> list[Achado]:
    out = []
    for i in doc.itens_com_ibscbs():
        cod = i.ibscbs.txt("cClassTrib") if i.ibscbs else None
        if cod and cod not in t.cclasstrib:
            msg = "Classificação Tributária do IBS/CBS informada inexistente"
            out.append(Achado("UB14-10", msg, i.n, _caminho(i, "cClassTrib"), cod))
    return out


# ---------------------------------------------------------------- alíquotas


def _fmt_aceitas(valores: set[Decimal]) -> str:
    return " ou ".join(f"{v.normalize():f}" for v in sorted(valores))


def _aliquota(
    doc: Documento, t: Tabelas, tributo: str, codigo: str, rotulo: str, caminho: str
) -> list[Achado]:
    """Alíquota informada x tabela `aliquota_tributo` (só linhas aprovadas) na data de emissão.

    Sem linha que cubra a data, a regra não confere o valor e `limites_do_documento` registra isso.
    """
    if doc.data_emissao is None or doc.finalidade == 4:
        return []
    aceitas = aliquotas_aceitas(t, tributo, doc.data_emissao, doc.ambiente)
    if not aceitas:
        return []
    out = []
    for i in doc.itens_com_ibscbs():
        encontrado = i.ibscbs.dec(caminho) if i.ibscbs else None
        if encontrado is None:
            continue
        esperadas = {ZERO} if _trib_regular(i, t) else aceitas
        if encontrado not in esperadas:
            out.append(
                Achado(
                    codigo,
                    f"{rotulo} diferente do exigido para documentos emitidos em "
                    f"{doc.data_emissao.year}",
                    i.n,
                    _caminho(i, caminho),
                    _fmt(encontrado),
                    _fmt_aceitas(esperadas),
                )
            )
    return out


def ub18_10(doc: Documento, t: Tabelas) -> list[Achado]:
    return _aliquota(
        doc, t, "IBS_UF", "UB18-10", "Alíquota do IBS da UF (pIBSUF)", "gIBSCBS/gIBSUF/pIBSUF"
    )


def ub37_10(doc: Documento, t: Tabelas) -> list[Achado]:
    return _aliquota(
        doc,
        t,
        "IBS_MUN",
        "UB37-10",
        "Alíquota do IBS do município (pIBSMun)",
        "gIBSCBS/gIBSMun/pIBSMun",
    )


def ub56_10(doc: Documento, t: Tabelas) -> list[Achado]:
    """pCBS conforme a tabela. A exceção 3 (ZFM/ALC) depende de fatos fora do XML."""
    return _aliquota(doc, t, "CBS", "UB56-10", "Alíquota da CBS (pCBS)", "gIBSCBS/gCBS/pCBS")


# ---------------------------------------------------------------- valores calculados


def _valor_calculado(
    doc: Documento, codigo: str, rotulo: str, grupo: str, p: str, v: str
) -> list[Achado]:
    """v = vBC x (p/100) - vDif - vDevTrib; com redução, p = pAliqEfet (tolerância 0,01)."""
    out = []
    for i in doc.itens_com_ibscbs():
        if i.ibscbs is None:
            continue
        g = f"gIBSCBS/{grupo}"
        vbc, aliq, informado = (
            i.ibscbs.dec("gIBSCBS/vBC"),
            i.ibscbs.dec(f"{g}/{p}"),
            i.ibscbs.dec(f"{g}/{v}"),
        )
        if vbc is None or aliq is None or informado is None:
            continue
        efetiva = i.ibscbs.dec(f"{g}/gRed/pAliqEfet")
        if efetiva is not None:
            aliq = efetiva
        esperado = _arred(
            vbc * aliq / CEM
            - (i.ibscbs.dec(f"{g}/gDif/vDif") or ZERO)
            - (i.ibscbs.dec(f"{g}/gDevTrib/vDevTrib") or ZERO)
        )
        if _dif(informado, esperado):
            out.append(
                Achado(
                    codigo,
                    f"Valor {rotulo} difere do calculado",
                    i.n,
                    _caminho(i, f"{g}/{v}"),
                    _fmt(informado),
                    _fmt(esperado),
                )
            )
    return out


def ub35_10(doc: Documento, _t: Tabelas) -> list[Achado]:
    return _valor_calculado(doc, "UB35-10", "do IBS da UF", "gIBSUF", "pIBSUF", "vIBSUF")


def ub67_10(doc: Documento, _t: Tabelas) -> list[Achado]:
    return _valor_calculado(doc, "UB67-10", "da CBS", "gCBS", "pCBS", "vCBS")


# ---------------------------------------------------------------- diferimento e redução por CST


def _por_indicador(
    doc: Documento,
    t: Tabelas,
    indicador: str,
    grupo: str,
    cod_proibido: str | None,
    msg_proibido: str,
    cod_exigido: str | None,
    msg_exigido: str,
) -> list[Achado]:
    out = []
    for i in doc.itens_com_ibscbs():
        info = _cst(i, t)
        if not info or i.ibscbs is None or not i.ibscbs.tem("gIBSCBS"):
            continue
        presente = i.ibscbs.tem(f"gIBSCBS/{grupo}")
        permite = bool(info.get(indicador))
        cst = i.ibscbs.txt("CST")
        if presente and not permite and cod_proibido:
            out.append(
                Achado(
                    cod_proibido, msg_proibido, i.n, _caminho(i, f"gIBSCBS/{grupo}"), f"CST {cst}"
                )
            )
        if not presente and permite and cod_exigido:
            out.append(
                Achado(cod_exigido, msg_exigido, i.n, _caminho(i, f"gIBSCBS/{grupo}"), f"CST {cst}")
            )
    return out


def ub22(doc: Documento, t: Tabelas) -> list[Achado]:
    """UB22-10 (diferimento informado sem o CST permitir) e UB22-20 (CST exige e não informou)."""
    return _por_indicador(
        doc,
        t,
        "IndDiferimento",
        "gIBSUF/gDif",
        "UB22-10",
        "CST do IBS/CBS informado não permite informação de diferimento Estadual",
        "UB22-20",
        "CST do IBS/CBS informado obriga informação de diferimento Estadual",
    )


def ub26(doc: Documento, t: Tabelas) -> list[Achado]:
    """UB26-10 e UB26-20: redução de alíquota Estadual conforme o CST."""
    out = _por_indicador(
        doc,
        t,
        "IndReducaoAliq",
        "gIBSUF/gRed",
        "UB26-10",
        "CST do IBS/CBS informado não permite informação de redução de alíquota Estadual",
        "UB26-20",
        "Não informado o grupo de redução de alíquota Estadual",
    )
    # exceção: compra governamental dispensa o grupo gRed quando o CST não o exige (sem dado aqui)
    return out


def ub45_10(doc: Documento, t: Tabelas) -> list[Achado]:
    return _por_indicador(
        doc,
        t,
        "IndReducaoAliq",
        "gIBSMun/gRed",
        "UB45-10",
        "CST do IBS/CBS informado não permite informação de redução de alíquota municipal",
        None,
        "",
    )


# ---------------------------------------------------------------- totais


def _soma(doc: Documento, caminho: str) -> Decimal:
    return sum((i.ibscbs.dec(caminho) or ZERO for i in doc.itens_com_ibscbs() if i.ibscbs), ZERO)


def _total(
    doc: Documento, codigo: str, rotulo: str, caminho_total: str, caminho_item: str
) -> list[Achado]:
    tot = doc.total_ibscbs
    if tot is None:
        return []
    informado = tot.dec(caminho_total)
    if informado is None:
        return []
    esperado = _soma(doc, caminho_item)
    if _dif(informado, esperado):
        return [
            Achado(
                codigo,
                f"{rotulo} difere da soma dos itens",
                None,
                f"/NFe/infNFe/total/IBSCBSTot/{caminho_total}",
                _fmt(informado),
                _fmt(esperado),
            )
        ]
    return []


def w34_10(doc: Documento, _t: Tabelas) -> list[Achado]:
    if doc.total_ibscbs is not None and not doc.itens_com_ibscbs():
        return [
            Achado(
                "W34-10",
                "Total de IBS e CBS informado indevidamente (nenhum item tem IBSCBS)",
                None,
                "/NFe/infNFe/total/IBSCBSTot",
            )
        ]
    return []


def w35_10(doc: Documento, _t: Tabelas) -> list[Achado]:
    return _total(doc, "W35-10", "Total da BC do IBS e da CBS", "vBCIBSCBS", "gIBSCBS/vBC")


def w38_10(doc: Documento, _t: Tabelas) -> list[Achado]:
    return _total(
        doc,
        "W38-10",
        "Total de Diferimento do IBS UF",
        "gIBS/gIBSUF/vDif",
        "gIBSCBS/gIBSUF/gDif/vDif",
    )


def w41_10(doc: Documento, _t: Tabelas) -> list[Achado]:
    return _total(doc, "W41-10", "Total de IBS UF", "gIBS/gIBSUF/vIBSUF", "gIBSCBS/gIBSUF/vIBSUF")


def w46_10(doc: Documento, _t: Tabelas) -> list[Achado]:
    return _total(
        doc, "W46-10", "Total de IBS Municipal", "gIBS/gIBSMun/vIBSMun", "gIBSCBS/gIBSMun/vIBSMun"
    )


def w47_10(doc: Documento, _t: Tabelas) -> list[Achado]:
    return _total(doc, "W47-10", "Total do IBS", "gIBS/vIBS", "gIBSCBS/vIBS")


def w53_10(doc: Documento, _t: Tabelas) -> list[Achado]:
    return _total(
        doc, "W53-10", "Total de Diferimento da CBS", "gCBS/vDif", "gIBSCBS/gCBS/gDif/vDif"
    )


Regra = Callable[[Documento, Tabelas], list[Achado]]

# (função, códigos da NT que ela cobre)
REGRAS: list[tuple[Regra, tuple[str, ...]]] = [
    (ub12_10, ("UB12-10",)),
    (ub13_10, ("UB13-10",)),
    (
        grupos_por_cst,
        (
            "UB13-20",
            "UB13-30",
            "UB13-39",
            "UB13-40",
            "UB13-44",
            "UB13-45",
            "UB112-10",
            "UB112-20",
            "UB131-20",
            "UB131-30",
        ),
    ),
    (ub14_10, ("UB14-10",)),
    (ub18_10, ("UB18-10",)),
    (ub37_10, ("UB37-10",)),
    (ub56_10, ("UB56-10",)),
    (ub35_10, ("UB35-10",)),
    (ub67_10, ("UB67-10",)),
    (ub22, ("UB22-10", "UB22-20")),
    (ub26, ("UB26-10", "UB26-20")),
    (ub45_10, ("UB45-10",)),
    (w34_10, ("W34-10",)),
    (w35_10, ("W35-10",)),
    (w38_10, ("W38-10",)),
    (w41_10, ("W41-10",)),
    (w46_10, ("W46-10",)),
    (w47_10, ("W47-10",)),
    (w53_10, ("W53-10",)),
]
CODIGOS = tuple(c for _f, cs in REGRAS for c in cs)  # 30 regras


def aplicar(doc: Documento, t: Tabelas) -> list[Achado]:
    achados: list[Achado] = []
    for fn, _codigos in REGRAS:
        achados += fn(doc, t)
    return achados


__all__ = ["CODIGOS", "REGRAS", "Achado", "No", "Tabelas", "aplicar", "limites_do_documento"]


LIMITES = [
    "Exceções que dependem de fatos fora do XML não são avaliadas: emitente e destinatário na "
    "mesma área incentivada (ZFM/ALC, exceção 3 da UB56-10); documento referenciado emitido antes "
    "de 2027 (UB12-10); produtos da tabela ANP de combustíveis (a UB12-10 dispensa o item que tem "
    "cProdANP).",
    "Cobertura: 30 das regras da NT 2025.002 (grupo IBSCBS dos itens e totais do IBS/CBS). As "
    "demais regras da NT, o Imposto Seletivo e a assinatura digital não são verificados.",
]


_ALIQUOTAS_POR_REGRA = (
    ("UB56-10", "da CBS (pCBS)", "CBS"),
    ("UB18-10", "do IBS da UF (pIBSUF)", "IBS_UF"),
    ("UB37-10", "do IBS do município (pIBSMun)", "IBS_MUN"),
)


def limites_do_documento(doc: Documento, t: Tabelas) -> list[str]:
    """Alíquotas não conferidas neste documento: a tabela não tem valor aprovado para a data dele.

    Sem isso a regra fica em silêncio e o documento parece aprovado na alíquota.
    """
    if doc.data_emissao is None or doc.finalidade == 4 or not doc.itens_com_ibscbs():
        return []
    return [
        f"A alíquota {rotulo} não foi conferida ({codigo}): a tabela de alíquotas aprovadas não "
        f"tem valor para documentos emitidos em {doc.data_emissao:%d/%m/%Y} (a NT fixa o valor só "
        f"para alguns anos; o dos demais depende de publicação e de aprovação do analista fiscal)."
        for codigo, rotulo, tributo in _ALIQUOTAS_POR_REGRA
        if not aliquotas_aceitas(t, tributo, doc.data_emissao, doc.ambiente)
    ]


def recalculo(doc: Documento) -> dict[str, Any]:
    """Valores do IBS/CBS recalculados pelas fórmulas da NT, ao lado dos informados."""
    itens = []
    for i in doc.itens_com_ibscbs():
        if i.ibscbs is None:
            continue
        linha: dict[str, Any] = {"item": i.n, "vBC": _fmt(i.ibscbs.dec("gIBSCBS/vBC"))}
        for rot, g, p, v in (
            ("IBS UF", "gIBSUF", "pIBSUF", "vIBSUF"),
            ("CBS", "gCBS", "pCBS", "vCBS"),
        ):
            base = f"gIBSCBS/{g}"
            vbc, aliq = i.ibscbs.dec("gIBSCBS/vBC"), i.ibscbs.dec(f"{base}/{p}")
            if vbc is None or aliq is None:
                continue
            aliq = i.ibscbs.dec(f"{base}/gRed/pAliqEfet") or aliq
            esperado = _arred(
                vbc * aliq / CEM
                - (i.ibscbs.dec(f"{base}/gDif/vDif") or ZERO)
                - (i.ibscbs.dec(f"{base}/gDevTrib/vDevTrib") or ZERO)
            )
            linha[rot] = {
                "informado": _fmt(i.ibscbs.dec(f"{base}/{v}")),
                "recalculado": _fmt(esperado),
            }
        itens.append(linha)
    totais = {}
    if doc.total_ibscbs is not None:
        for rot, cam_tot, cam_item in (
            ("vBCIBSCBS", "vBCIBSCBS", "gIBSCBS/vBC"),
            ("vIBS", "gIBS/vIBS", "gIBSCBS/vIBS"),
            ("vIBSUF", "gIBS/gIBSUF/vIBSUF", "gIBSCBS/gIBSUF/vIBSUF"),
            ("vIBSMun", "gIBS/gIBSMun/vIBSMun", "gIBSCBS/gIBSMun/vIBSMun"),
        ):
            totais[rot] = {
                "informado": _fmt(doc.total_ibscbs.dec(cam_tot)),
                "soma_dos_itens": _fmt(_soma(doc, cam_item).quantize(Decimal("0.01"))),
            }
    return {"itens": itens, "totais": totais}
