"""Seletores de dispositivos e interpretação de listas como "arts. 35, 58, caput, 60, § 3º".

Um seletor diz a quais chaves de `Dispositivo` uma regra de vigência se aplica:

| forma no YAML     | casa com                                                                  |
|-------------------|---------------------------------------------------------------------------|
| `art58`           | o artigo inteiro: `art58` e todos os descendentes (inclusive texto citado) |
| `art58:caput`     | o caput e o que pende dele (incisos/alíneas do caput), sem os parágrafos   |
| `art60.par3`      | o § 3º e seus descendentes                                                |
| `!art450.par1`    | exclusão (aplicada depois das inclusões da mesma regra)                   |
| `*`               | qualquer dispositivo ("demais dispositivos")                              |
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_ROMANOS = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def _romano(r: str) -> int:
    total, ant = 0, 0
    for c in reversed(r.upper()):
        n = _ROMANOS[c]
        total = total - n if n < ant else total + n
        ant = max(ant, n)
    return total


@dataclass(frozen=True)
class Seletor:
    alvo: str  # "art58", "art60.par3", "*"
    modo: str = "subarvore"  # "subarvore" | "caput" | "tudo"
    exclui: bool = False

    @classmethod
    def de_texto(cls, s: str) -> Seletor:
        s = s.strip()
        exclui = s.startswith("!")
        s = s.lstrip("!")
        if s == "*":
            return cls("*", "tudo", exclui)
        if s.endswith(":caput"):
            return cls(s.removesuffix(":caput"), "caput", exclui)
        return cls(s, "subarvore", exclui)

    def __str__(self) -> str:
        base = (
            "*" if self.modo == "tudo" else self.alvo + (":caput" if self.modo == "caput" else "")
        )
        return ("!" if self.exclui else "") + base

    def casa(self, chave: str) -> bool:
        if self.modo == "tudo":
            return True
        if self.modo == "caput":
            if chave == self.alvo:
                return True
            resto = chave.removeprefix(self.alvo + ".")
            return resto != chave and resto.startswith(("inc", "cit"))
        return chave == self.alvo or chave.startswith(self.alvo + ".")

    @property
    def especificidade(self) -> int:
        """Quanto mais fundo o alvo, mais específico (desempate entre regras)."""
        if self.modo == "tudo":
            return 0
        return self.alvo.count(".") * 10 + (5 if self.modo == "caput" else 1) + 10


# ---------------------------------------------------------------------------------------------
# Interpretação de listas de dispositivos em português

_RX_TOKEN = re.compile(
    r"(?P<exceto>exceto\s+(?:os?|as?)\s+)"
    # "§§ 1º e 5º", "§§ 6º a 10": a continuação exige ordinal ("5º") ou intervalo, senão
    # "§§ 1º e 5º, 461" engoliria o art. 461. "§" no singular tem um número só.
    r"|(?P<pars>§§\s*\d+(?:\s*[º°o])?(?:\s*(?:,|e)\s*\d+\s*[º°o](?!\d)|\s+a\s+\d+)*|§\s*\d+(?:\s*[º°o])?)"
    r"|(?P<caput>caput)"
    # números não consomem o espaço seguinte (senão o separador " e " deixa de casar)
    r"|(?P<intervalo>(?P<i1>\d+)(?:\s*[º°])?(?:-(?P<s1>[A-Z]))?\s+a\s+(?P<i2>\d+)(?:\s*[º°])?(?:-(?P<s2>[A-Z]))?)"
    r"|(?P<art>(?P<n>\d+)(?:\s*[º°])?(?:-(?P<s>[A-Z]))?)"
    r"|(?P<sep>[,;:.]|\s+e\s+|\s+)"
)
_RX_ALINEA_INCISO_ART = re.compile(
    r"al[íi]nea\s+[“\"']?(?P<al>[a-z])[”\"']?\s+do\s+inciso\s+(?P<inc>[IVXLCDM]+)"
    r"(?:\s+do\s+caput)?\s+do\s+art\.\s*(?P<art>\d+)",
    re.I,
)
_RX_PARS_DO_ART = re.compile(r"§§?\s*(?P<pars>[\d\sºo°,ea]+?)\s+do\s+art\.\s*(?P<art>\d+)", re.I)
_RX_ART_UNICO = re.compile(
    r"^\s*(?:ao|o)\s+art\.\s*(?P<art>\d+)(?:-(?P<s>[A-Z]))?\s*[;.]?\s*$", re.I
)


def _art(n: str, s: str | None) -> str:
    return f"art{int(n)}" + (f"-{s.lower()}" if s else "")


def _nums(texto: str) -> list[int]:
    """ "1º, 2º e 5º" -> [1, 2, 5]; "3º e 6º a 10" -> [3, 6, 7, 8, 9, 10]."""
    out: list[int] = []
    for ini, fim in re.findall(r"(\d+)\s*[º°o]?(?:\s+a\s+(\d+))?", texto):
        out.extend(range(int(ini), int(fim) + 1) if fim else [int(ini)])
    return out


def interpretar_lista(texto: str) -> tuple[list[Seletor], str]:
    """Converte "arts. 168 a 171, 450, exceto os §§ 1º e 5º e 542" em seletores.

    Retorna (seletores, nao_interpretado). O segundo é "" quando tudo foi entendido; caso
    contrário traz o trecho que precisa de revisão humana (nunca descartamos em silêncio).
    """
    # "…, 543; e" -> o "e" final liga ao próximo inciso, não é parte da lista
    t = re.sub(r"(?:[;,]\s*|\s+)(?:e|ou)\s*$", "", texto.strip()).strip().rstrip(";.")
    # Formas fechadas de um dispositivo só (art. 182 da LC 227)
    if m := _RX_ALINEA_INCISO_ART.search(t):
        return [Seletor(f"art{int(m['art'])}.inc{_romano(m['inc'])}.al{m['al'].lower()}")], ""
    if m := _RX_PARS_DO_ART.search(t):
        return [Seletor(f"art{int(m['art'])}.par{n}") for n in _nums(m["pars"])], ""
    if m := _RX_ART_UNICO.match(t):
        return [Seletor(_art(m["art"], m["s"]))], ""

    m = re.search(r"\barts?\.\s*", t)
    if not m:
        return [], t
    corpo = t[m.end() :]
    seletores: list[Seletor] = []
    sobra: list[str] = []
    ultimo_art: str | None = None
    ultimo_inteiro: int | None = None  # índice do seletor "artigo inteiro" de ultimo_art
    exceto = False
    pos = 0
    while pos < len(corpo):
        tok = _RX_TOKEN.match(corpo, pos)
        if not tok:
            sobra.append(corpo[pos:])
            break
        pos = tok.end()
        if tok["sep"] is not None:
            continue
        if tok["exceto"]:
            exceto = True
        elif tok["intervalo"]:
            if tok["s1"] or tok["s2"]:
                sobra.append(tok.group(0))
            else:
                for n in range(int(tok["i1"]), int(tok["i2"]) + 1):
                    seletores.append(Seletor(f"art{n}"))
            ultimo_art = ultimo_inteiro = None
        elif tok["art"]:
            ultimo_art = _art(tok["n"], tok["s"])
            seletores.append(Seletor(ultimo_art))
            ultimo_inteiro = len(seletores) - 1
            exceto = False
        elif tok["caput"]:
            if ultimo_art is None or ultimo_inteiro is None:
                sobra.append("caput")
                continue
            seletores[ultimo_inteiro] = Seletor(ultimo_art, "caput")
            ultimo_inteiro = None
        elif tok["pars"]:
            if ultimo_art is None:
                sobra.append(tok.group(0))
                continue
            pars = [Seletor(f"{ultimo_art}.par{n}", exclui=exceto) for n in _nums(tok["pars"])]
            if exceto:
                seletores.extend(pars)  # artigo inteiro, menos estes parágrafos
            elif ultimo_inteiro is not None:
                # "art. 60, § 3º": só o parágrafo, não o artigo inteiro
                seletores[ultimo_inteiro : ultimo_inteiro + 1] = pars
                ultimo_inteiro = None
            else:
                seletores.extend(pars)
            exceto = False
    return seletores, " ".join(s.strip() for s in sobra if s.strip())
