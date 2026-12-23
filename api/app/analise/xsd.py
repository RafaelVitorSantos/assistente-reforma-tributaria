"""Validação XSD da NF-e (PROMPT.md: `xmlschema`). Schemas do Pacote de Liberação vendorizados."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

import xmlschema

PACOTE = "PL_010h_v1.03"  # NT 2026.006 v1.00, NT 2026.008 v1.01, NT 2026.005 v1.00 (13/11/2026)
PACOTE_PUBLICADO = date(2026, 11, 13)  # data do pacote no Portal NF-e; troca junto com PACOTE
DIR = Path(__file__).parent / "schemas" / PACOTE
MAX_ERROS = 50


@dataclass(frozen=True)
class ErroXsd:
    caminho: str
    mensagem: str


@lru_cache(maxsize=1)
def _schema() -> xmlschema.XMLSchema:
    # defusedxml-like: o `validation="lax"` não é usado; carregamos só arquivos locais
    return xmlschema.XMLSchema(str(DIR / "nfe_v4.00.xsd"), allow="sandbox", base_url=str(DIR))


def validar(nfe: Any) -> tuple[list[ErroXsd], bool]:
    """Erros do XSD para o elemento <NFe> (lxml) e se faltou a assinatura digital.

    O XSD exige `ds:Signature`, que um XML ainda não assinado (teste, homologação) não tem. A falta
    sai à parte (`sem_assinatura`) e não vira erro de leiaute; a assinatura em si não é verificada.
    """
    erros: list[ErroXsd] = []
    sem_assinatura = False
    for e in _schema().iter_errors(nfe):
        mensagem = " ".join(str(e.reason or e.message).split())
        if "Signature" in mensagem and "expected" in mensagem:
            sem_assinatura = True
            continue
        caminho = (e.path or "").replace("{http://www.portalfiscal.inf.br/nfe}", "")
        erros.append(ErroXsd(caminho, mensagem[:300]))
        if len(erros) >= MAX_ERROS:
            break
    return erros, sem_assinatura
