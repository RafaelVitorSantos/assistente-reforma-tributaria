"""Referência a dispositivo -> `trecho.chave_dispositivo` (usado pela ferramenta obter_dispositivo e
pelo eval). Ex.: "art. 1º § 1º II" -> "art1.par1.inc2"; "regra UB12-10" -> "regra:UB12-10";
"seção 4.2" -> "secao:4.2"; "Anexo XIV" -> "anexo14"; "art. 2º (ADCT art. 126)" ->
"art2.cit.art126";
"cronograma" -> "cronograma"; "cClassTrib 000001" -> "cclasstrib:000001"; "CST 410" -> "cst:410".
"""

from __future__ import annotations

import re

_ROMANOS = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def romano(s: str) -> int:
    total = 0
    for i, c in enumerate(s):
        v = _ROMANOS[c]
        total += -v if i + 1 < len(s) and _ROMANOS[s[i + 1]] > v else v
    return total


def chave_da_fonte(dispositivo: str) -> str | None:
    """'art. 1º § 1º II' -> 'art1.par1.inc2'; 'regra UB12-10' -> 'regra:UB12-10'."""
    d = re.sub(r"\(mod[^)]*\)", "", dispositivo).strip()
    if d.lower() in ("cronograma", "ementa", "estrutura", "aviso"):
        return d.lower()
    if m := re.match(r"(?:cClassTrib|cclasstrib)\s*:?\s*(\d{6})$", d, re.I):
        return f"cclasstrib:{m.group(1)}"
    if m := re.match(r"CST\s*:?\s*(\d{3})$", d, re.I):
        return f"cst:{m.group(1)}"
    if m := re.match(r"(?:cCredPres|cr[ée]dito presumido)\s*:?\s*(\d{1,2})$", d, re.I):
        return f"ccredpres:{m.group(1)}"
    if m := re.match(r"regra\s+(\S+)$", d):
        return f"regra:{m.group(1)}"
    if m := re.match(r"se[çc][ãa]o\s+(\S+)$", d, re.I):
        return f"secao:{m.group(1)}"
    if m := re.match(r"Anexo\s+([IVXLC]+)$", d, re.I):
        return f"anexo{romano(m.group(1).upper())}"
    # "art. 2º (ADCT art. 126)": texto citado dentro da norma -> "art2.cit.art126"
    d = re.sub(r"\((?:ADCT|CF)\s+(art\.\s*\d+[^)]*)\)", r" cit \1", d)
    partes: list[str] = []
    for tok in re.findall(
        r"\bcit\b|art\.\s*\d+(?:-[A-Z])?|§\s*\d+|par[áa]grafo [úu]nico|[IVXLC]+|\b[a-z]\b", d
    ):
        if tok == "cit":
            partes.append("cit")
        elif tok.startswith("art"):
            num = re.sub(r"art\.\s*", "", tok).lower()  # "81-A" -> "81-a"
            partes.append(f"art{num}")
        elif tok.startswith("§"):
            partes.append(f"par{tok[1:].strip()}")
        elif tok.lower().startswith("par"):
            partes.append("parunico")
        elif re.fullmatch(r"[IVXLC]+", tok):
            partes.append(f"inc{romano(tok)}")
        else:
            partes.append(f"al{tok}")
    return ".".join(partes) or None
