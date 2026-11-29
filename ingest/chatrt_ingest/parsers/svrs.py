"""Tabelas do IT 2025.002 publicadas no Portal DF-e da SVRS (docs/fontes-oficiais.md).

- `/DFE/ClassificacaoTributaria`: JSON embutido (`var dadosOriginais = [...]`) com os CSTs e, dentro
  de cada CST, as classificações tributárias (cClassTrib), com vigência (`DthIniVig`/`DthFimVig`),
  data de publicação, indicadores por DF-e, percentuais de redução e link para a lei.
- `/DFE/TabelaCreditoPresumido`: tabela HTML; cada código tem uma linha principal (indicadores) e
  uma linha de "Detalhes" com a vigência POR TRIBUTO (IBS e CBS separadamente).
"""

from __future__ import annotations

import html as html_mod
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

_RX_DADOS = re.compile(r"var\s+dadosOriginais\s*=\s*(\[.*?\]);", re.S)
# campos de navegação/estrutura que não são atributos da linha
_IGNORAR = {"ClassificacoesTributarias", "CstNavigation", "AnexoNew", "Anexos"}


def _data(valor: str | None) -> date | None:
    if not valor:
        return None
    return datetime.fromisoformat(valor.split(".")[0]).date()


@dataclass
class Cst:
    codigo: str
    descricao: str
    inicio: date | None
    fim: date | None
    publicacao: date | None
    atributos: dict[str, Any]


@dataclass
class CClassTrib:
    codigo: str
    cst: str
    descricao: str
    inicio: date | None
    fim: date | None
    publicacao: date | None
    url_legislacao: str | None
    atributos: dict[str, Any]


@dataclass
class CredPres:
    codigo: str
    descricao: str
    indicadores: dict[str, bool]  # "Apropria DFE", "NFe"…
    vigencias: dict[str, tuple[date | None, date | None]] = field(default_factory=dict)  # IBS/CBS
    aplicavel: dict[str, bool] = field(default_factory=dict)  # "Aplicável: Sim/Não" por tributo
    detalhes: str = ""


def classificacao_tributaria(pagina: str) -> tuple[list[Cst], list[CClassTrib]]:
    m = _RX_DADOS.search(pagina)
    if not m:
        raise ValueError("SVRS: JSON 'dadosOriginais' não encontrado na página de classificação")
    dados: list[dict[str, Any]] = json.loads(m.group(1))
    csts: list[Cst] = []
    classes: list[CClassTrib] = []
    for x in dados:
        csts.append(
            Cst(
                x["Cst"],
                x["NomeCst"],
                _data(x.get("DthIniVig")),
                _data(x.get("DthFimVig")),
                _data(x.get("DthPublicacao")),
                {k: v for k, v in x.items() if k not in _IGNORAR},
            )
        )
        for c in x.get("ClassificacoesTributarias") or []:
            url = (c.get("TexUrlLegislacao") or "").strip() or None
            classes.append(
                CClassTrib(
                    c["CodClassTrib"],
                    c.get("Cst") or x["Cst"],
                    c["NomeClassTrib"],
                    _data(c.get("DthIniVig")),
                    _data(c.get("DthFimVig")),
                    _data(c.get("DthPublicacao")),
                    url,
                    {k: v for k, v in c.items() if k not in _IGNORAR},
                )
            )
    return csts, classes


def publicacao_mais_recente(csts: list[Cst], classes: list[CClassTrib]) -> date | None:
    datas = [x.publicacao for x in csts if x.publicacao] + [
        x.publicacao for x in classes if x.publicacao
    ]
    return max(datas) if datas else None


def _limpa(fragmento: str) -> str:
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", " ", fragmento))).strip()


def _data_br(valor: str) -> date | None:
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", valor.strip())
    return date(int(m[3]), int(m[2]), int(m[1])) if m else None


def credito_presumido(pagina: str) -> list[CredPres]:
    linhas = re.findall(r"<tr[^>]*>(.*?)</tr>", pagina, re.S)
    if not linhas:
        raise ValueError("SVRS: tabela de crédito presumido não encontrada")
    cabecalho = [_limpa(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", linhas[0], re.S)]
    out: list[CredPres] = []
    atual: CredPres | None = None
    for ln in linhas[1:]:
        celulas = re.findall(r"<td[^>]*>(.*?)</td>", ln, re.S)
        if m := re.search(r'class="credito-code">\s*(\d+)\s*<', ln):
            indicadores = {}
            for nome, cel in zip(cabecalho, celulas, strict=False):
                if "status-indicator" in cel:
                    indicadores[nome] = "status-active" in cel
            descricao = _limpa(celulas[2]) if len(celulas) > 2 else ""
            atual = CredPres(m.group(1), descricao, indicadores)
            out.append(atual)
        elif atual is not None and "Detalhes do Cr" in _limpa(ln):
            texto = _limpa(ln)
            atual.detalhes = texto
            for tributo, nome in (("IBS", r"IBS \(Imposto"), ("CBS", r"CBS \(Contribui")):
                aplic = re.search(nome + r"[^)]*\)\s*Aplic[áa]vel:\s*(\w+)", texto)
                atual.aplicavel[tributo] = bool(aplic and aplic.group(1).lower().startswith("sim"))
                bloco = re.search(
                    nome + r"[^)]*\)\s*Aplic[áa]vel:\s*Sim\s*In[íi]cio Vig[êe]ncia:\s*(.*?)\s*"
                    r"Fim Vig[êe]ncia:\s*(\d{2}/\d{2}/\d{4}|Indeterminado|N[ãa]o informado)",
                    texto,
                )
                if bloco:
                    # "Não informado": aplicável, sem início (fica sem vigência: incerta)
                    atual.vigencias[tributo] = (_data_br(bloco.group(1)), _data_br(bloco.group(2)))
    return out
