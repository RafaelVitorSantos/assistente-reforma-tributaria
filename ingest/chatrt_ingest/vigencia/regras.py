"""Regras de vigência (produção de efeitos) por dispositivo, revisáveis em YAML.

Ver docs/adr/0002 (semântica) e docs/adr/0008 (pipeline).
Cada `vigencia/dados/<norma>.yaml` descreve a cláusula de efeitos de UMA norma. As datas valem
para os dispositivos DESSA norma, e também são usadas para datar alterações que ela faz em outras
normas (ex.: LC 227 art. 174 -> LC 214).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from chatrt_ingest.vigencia.seletores import Seletor

SIMBOLOS = {"publicacao"}  # inicio simbólico resolvido com a data de publicação no DOU


class ErroRegras(ValueError):
    pass


@dataclass
class Regra:
    id: str
    seletores: list[Seletor]
    fundamento: str
    inicio: date | None = None
    inicio_simbolico: str | None = None  # "publicacao"
    fim: date | None = None  # exclusivo
    padrao: bool = False  # "demais dispositivos"
    interpretacao: str | None = None
    nao_interpretado: str | None = None
    nota: str | None = None  # observação do especialista (ex.: data candidata ambígua)
    validado: bool = False

    def inclui(self, chave: str) -> int | None:
        """Especificidade do melhor seletor que inclui a chave (None se não inclui / excluída)."""
        if any(s.exclui and s.casa(chave) for s in self.seletores):
            return None
        casados = [s.especificidade for s in self.seletores if not s.exclui and s.casa(chave)]
        return max(casados) if casados else None


@dataclass(frozen=True)
class Resolucao:
    inicio: date | None
    fim: date | None
    regra_id: str
    validado: bool
    incerta: bool
    fonte: str  # "regra" | "regra-publicacao" | "regra-nao-interpretada"
    nota: str | None = None


@dataclass
class RegrasNorma:
    norma: str
    clausula: str | None
    regras: list[Regra] = field(default_factory=list)
    vigencia_formal_inicio: date | None = None
    data_publicacao: date | None = None

    def resolver(self, chave: str) -> Resolucao | None:
        melhor: tuple[int, int, Regra] | None = None
        for r in self.regras:
            esp = r.inclui(chave)
            if esp is None:
                continue
            rank = (0 if r.padrao else 1, esp)
            if melhor is None or rank > melhor[:2]:
                melhor = (rank[0], rank[1], r)
        if melhor is None:
            return None
        r = melhor[2]
        if r.inicio is not None:
            return Resolucao(r.inicio, r.fim, r.id, r.validado, False, "regra", r.nota)
        if r.inicio_simbolico == "publicacao" and self.data_publicacao:
            return Resolucao(
                self.data_publicacao, r.fim, r.id, r.validado, False, "regra-publicacao", r.nota
            )
        return Resolucao(None, r.fim, r.id, False, True, "regra-nao-interpretada", r.nota)


# ---------------------------------------------------------------------------------------------
# YAML (schema estrito: chave desconhecida é erro, para typo não virar regra ignorada)

_CAMPOS_NORMA = {"norma", "clausula", "vigencia_formal_inicio", "regras"}
_CAMPOS_REGRA = {
    "id",
    "inicio",
    "fim",
    "padrao",
    "seletores",
    "fundamento",
    "interpretacao",
    "nao_interpretado",
    "nota",
    "validado",
}


def _data(v: Any, onde: str) -> date | None:
    if v is None or isinstance(v, date):
        return v
    raise ErroRegras(f"{onde}: esperado data AAAA-MM-DD, veio {v!r}")


def carregar(caminho: Path, data_publicacao: date | None = None) -> RegrasNorma:
    bruto = yaml.safe_load(caminho.read_text(encoding="utf-8")) or {}
    if not isinstance(bruto, dict):
        raise ErroRegras(f"{caminho}: raiz deve ser um mapa")
    if extras := set(bruto) - _CAMPOS_NORMA:
        raise ErroRegras(f"{caminho}: campos desconhecidos {sorted(extras)}")
    regras: list[Regra] = []
    vistos: set[str] = set()
    for i, r in enumerate(bruto.get("regras") or []):
        onde = f"{caminho}: regras[{i}]"
        if not isinstance(r, dict):
            raise ErroRegras(f"{onde}: deve ser um mapa")
        if extras := set(r) - _CAMPOS_REGRA:
            raise ErroRegras(f"{onde}: campos desconhecidos {sorted(extras)}")
        for obrig in ("id", "seletores", "fundamento"):
            if obrig not in r:
                raise ErroRegras(f"{onde}: falta '{obrig}'")
        if r["id"] in vistos:
            raise ErroRegras(f"{onde}: id repetido {r['id']!r}")
        vistos.add(r["id"])
        inicio = r.get("inicio")
        simbolico = None
        if isinstance(inicio, str):
            if inicio not in SIMBOLOS:
                raise ErroRegras(f"{onde}: inicio {inicio!r} não é data nem {sorted(SIMBOLOS)}")
            simbolico, inicio = inicio, None
        regras.append(
            Regra(
                id=str(r["id"]),
                seletores=[Seletor.de_texto(str(s)) for s in r["seletores"]],
                fundamento=str(r["fundamento"]),
                inicio=_data(inicio, f"{onde}.inicio"),
                inicio_simbolico=simbolico,
                fim=_data(r.get("fim"), f"{onde}.fim"),
                padrao=bool(r.get("padrao", False)),
                interpretacao=r.get("interpretacao"),
                nao_interpretado=r.get("nao_interpretado"),
                nota=r.get("nota"),
                validado=bool(r.get("validado", False)),
            )
        )
    return RegrasNorma(
        norma=str(bruto.get("norma", caminho.stem)),
        clausula=bruto.get("clausula"),
        regras=regras,
        vigencia_formal_inicio=_data(
            bruto.get("vigencia_formal_inicio"), f"{caminho}.vigencia_formal_inicio"
        ),
        data_publicacao=data_publicacao,
    )


def para_yaml(regras: RegrasNorma, cabecalho: str) -> str:
    def regra(r: Regra) -> dict[str, Any]:
        d: dict[str, Any] = {"id": r.id}
        d["inicio"] = r.inicio_simbolico or r.inicio
        if r.fim:
            d["fim"] = r.fim
        if r.padrao:
            d["padrao"] = True
        d["seletores"] = [str(s) for s in r.seletores]
        d["fundamento"] = r.fundamento
        if r.interpretacao:
            d["interpretacao"] = r.interpretacao
        if r.nao_interpretado:
            d["nao_interpretado"] = r.nao_interpretado
        if r.nota:
            d["nota"] = r.nota
        d["validado"] = r.validado
        return d

    corpo = {
        "norma": regras.norma,
        "clausula": regras.clausula,
        "vigencia_formal_inicio": regras.vigencia_formal_inicio,
        "regras": [regra(r) for r in regras.regras],
    }
    texto = yaml.safe_dump(corpo, allow_unicode=True, sort_keys=False, width=100)
    return cabecalho.rstrip() + "\n" + texto
