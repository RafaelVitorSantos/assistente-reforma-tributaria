"""Análise da pergunta para a busca: expansão por sinônimos e reconhecimento de referências exatas.

Referências exatas viram chaves de dispositivo (`trecho.chave_dispositivo`), para o canal "exato":
- "art. 346", "artigo 168", "art. 81-A" -> art346, art168, art81-a (qualquer norma);
- códigos de regra de NT ("VC02-50", "UB12-10", "2P21-10") -> regra:VC02-50;
- "cClassTrib 000001" / "000001" -> cclasstrib:000001; "CST 410" -> cst:410;
- "cCredPres 3" / "crédito presumido 3" -> ccredpres:3.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

ARQUIVO_SINONIMOS = Path(__file__).with_name("sinonimos.yaml")

_RX_ART = re.compile(r"\bart(?:igo)?s?\.?\s*(\d+)(?:\s*[º°o])?(?:\s*-\s*([A-Za-z]))?\b", re.I)
_RX_REGRA = re.compile(r"\b([0-9A-Z]{1,4}\d{0,3}[a-z]?-\d{2,3})\b")
_RX_CCLASSTRIB = re.compile(r"\b(?:cClassTrib\s*)?(\d{6})\b", re.I)
_RX_CST = re.compile(r"\bCST\s*(\d{3})\b", re.I)
_RX_CREDPRES = re.compile(
    r"\b(?:cCredPres|cr[ée]dito\s+presumido)\s*(?:c[óo]digo\s*)?(\d{1,2})\b", re.I
)


def _norm(s: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    # pontuação vira espaço dos dois lados ("payment?" casa com "payment")
    return re.sub(r"[^\w]+", " ", sem_acento.lower()).strip()


@lru_cache(maxsize=1)
def _sinonimos() -> dict[str, Any]:
    dados: dict[str, Any] = yaml.safe_load(ARQUIVO_SINONIMOS.read_text(encoding="utf-8"))
    return dados


def grupos_de_sinonimos() -> tuple[tuple[str, ...], ...]:
    return tuple(tuple(str(t) for t in g) for g in _sinonimos()["grupos"])


def termos_que_nao_expandem() -> frozenset[str]:
    return frozenset(_norm(str(t)) for t in _sinonimos().get("nao_expandem", []))


@dataclass
class ConsultaAnalisada:
    original: str
    expansoes: list[str] = field(default_factory=list)  # termos equivalentes acrescentados
    chaves: list[str] = field(default_factory=list)  # chave_dispositivo exatas
    termos_exatos: list[str] = field(default_factory=list)  # para o índice literal (pt_simples)

    @property
    def texto_expandido(self) -> str:
        return " ".join([self.original, *self.expansoes])


def analisar(pergunta: str) -> ConsultaAnalisada:
    c = ConsultaAnalisada(pergunta)
    norm = f" {_norm(pergunta)} "
    for grupo in grupos_de_sinonimos():
        presentes = [t for t in grupo if f" {_norm(t)} " in norm or _norm(t) in norm.split()]
        # só termo específico dispara a expansão (genéricos como IBS/CBS ou NF-e não)
        if any(_norm(t) not in termos_que_nao_expandem() for t in presentes):
            c.expansoes += [t for t in grupo if t not in presentes and t not in c.expansoes]
    for m in _RX_ART.finditer(pergunta):
        c.chaves.append(f"art{m.group(1)}" + (f"-{m.group(2).lower()}" if m.group(2) else ""))
        c.termos_exatos.append(f"art {m.group(1)}")
    for m in _RX_REGRA.finditer(pergunta):
        if re.search(r"[A-Z]", m.group(1)):  # exige letra: "2026-11" não é regra
            c.chaves.append(f"regra:{m.group(1)}")
            c.termos_exatos.append(m.group(1))
    for m in _RX_CCLASSTRIB.finditer(pergunta):
        c.chaves.append(f"cclasstrib:{m.group(1)}")
        c.termos_exatos.append(m.group(1))
    for m in _RX_CST.finditer(pergunta):
        c.chaves.append(f"cst:{m.group(1)}")
    for m in _RX_CREDPRES.finditer(pergunta):
        c.chaves.append(f"ccredpres:{m.group(1)}")
    c.chaves = list(dict.fromkeys(c.chaves))
    return c
