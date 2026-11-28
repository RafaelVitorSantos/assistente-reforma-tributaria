"""Gera o RASCUNHO do YAML de vigência a partir da cláusula de efeitos da própria norma.

Ex.: LC 214, art. 544: "Esta Lei Complementar entra em vigor na data de sua publicação, produzindo
efeitos: I - a partir de 1º de janeiro de 2025, em relação aos arts. 35, 58, caput, …".

O resultado sempre sai com `validado: false`: é ponto de partida para o especialista, não verdade.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date

from chatrt_ingest.parsers import Dispositivo, NormaParseada
from chatrt_ingest.vigencia.regras import Regra, RegrasNorma
from chatrt_ingest.vigencia.seletores import Seletor, interpretar_lista

_MESES = {
    "janeiro": 1,
    "fevereiro": 2,
    "marco": 3,
    "abril": 4,
    "maio": 5,
    "junho": 6,
    "julho": 7,
    "agosto": 8,
    "setembro": 9,
    "outubro": 10,
    "novembro": 11,
    "dezembro": 12,
}
_ORDINAIS = {
    "primeiro": 1,
    "segundo": 2,
    "terceiro": 3,
    "quarto": 4,
    "quinto": 5,
    "sexto": 6,
    "setimo": 7,
    "oitavo": 8,
    "nono": 9,
    "decimo": 10,
    "decimo primeiro": 11,
    "decimo segundo": 12,
}


def _sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _somar_meses(d: date, n: int) -> date:
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


def interpretar_data(
    frase: str, publicacao: date | None
) -> tuple[date | None, str | None, str | None]:
    """Frase de efeito -> (data, inicio_simbolico, interpretacao); tudo None = não entendi."""
    f = _sem_acento(frase).lower()
    if m := re.search(r"a partir de (\d{1,2})\s*[ºo°]?\s+de\s+(\w+)\s+de\s+(\d{4})", f):
        mes = _MESES.get(m[2])
        if mes:
            return date(int(m[3]), mes, int(m[1])), None, None
    if m := re.search(
        r"primeiro dia do (\w+(?: \w+)?) mes subsequente ao da (?:sua|data de sua) publicacao", f
    ):
        n = _ORDINAIS.get(m[1])
        if n and publicacao:
            d = _somar_meses(publicacao, n)
            return (
                d,
                None,
                (f"{m[1]} mês subsequente ao da publicação ({publicacao:%d/%m/%Y}) = {d:%d/%m/%Y}"),
            )
    if re.search(
        r"(a partir da|na data de) (sua|data de sua) publicacao|a partir da sua publicacao", f
    ):
        return None, "publicacao", None
    if m := re.match(r"\s*em (\d{4})\b", f):
        ano = int(m[1])
        return date(ano, 1, 1), None, f"“em {ano}” interpretado como 1º/1/{ano} — confirmar"
    return None, None, None


def _corpo(d: Dispositivo) -> str:
    """Texto sem o rótulo ("I - ", "a) ")."""
    return re.sub(r"^(?:[IVXLCDM]+\s*[-–—]|[a-z]\))\s*", "", d.texto)


def gerar_rascunho(norma: NormaParseada, identificador: str, clausula: str) -> RegrasNorma:
    disp = norma.por_chave()
    if clausula not in disp:
        raise KeyError(f"cláusula {clausula!r} não encontrada em {identificador}")
    caput = disp[clausula].texto
    formal = norma.data_publicacao if re.search(r"vigor na data de sua publica", caput) else None
    regras: list[Regra] = []
    incisos = [
        d for d in norma.dispositivos if re.fullmatch(rf"{re.escape(clausula)}\.inc\d+", d.chave)
    ]
    for inc in incisos:
        texto = _corpo(inc)
        frase, _, refs = texto.partition("em relação")
        refs = refs.strip()
        inicio, simbolico, interpretacao = interpretar_data(frase, norma.data_publicacao)
        padrao = bool(re.search(r"\bdemais dispositivos\b", refs))
        seletores: list[Seletor]
        sobra = ""
        if padrao:
            seletores = [Seletor("*", "tudo")]
        elif refs.rstrip().endswith(":") or not refs.strip(" :"):
            # "em relação:" seguido de alíneas (art. 182 da LC 227)
            seletores, partes = [], []
            for al in (d for d in norma.dispositivos if d.chave.startswith(inc.chave + ".al")):
                s, r = interpretar_lista(re.sub(r"^\s*(?:à|ao|às|aos)\s+", "", _corpo(al)))
                seletores += s
                if r:
                    partes.append(f"{al.rotulo}: {r}")
            sobra = "; ".join(partes)
        else:
            seletores, sobra = interpretar_lista(re.sub(r"^\s*(?:aos?|às?)\s+", "", refs))
        nao_interp = "; ".join(
            p
            for p in [
                sobra,
                "" if (inicio or simbolico) else f"data não interpretada: {frase.strip(' ,')}",
            ]
            if p
        )
        regras.append(
            Regra(
                id=inc.chave,
                seletores=seletores,
                fundamento=texto,
                inicio=inicio,
                inicio_simbolico=simbolico,
                padrao=padrao,
                interpretacao=interpretacao,
                nao_interpretado=nao_interp or None,
                validado=False,
            )
        )
    return RegrasNorma(identificador, clausula, regras, formal, norma.data_publicacao)
