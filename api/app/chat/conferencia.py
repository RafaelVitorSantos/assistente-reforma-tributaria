"""Conferência de citações: o texto do PRÓPRIO trecho citado contém o fato afirmado?

A validação do chat (citacoes.py) garante que o ID foi recuperado no turno. Isso não garante que
o trecho sustenta a frase: o modelo pode ler o fato no caput e citar o inciso. Esta conferência é
determinística, usada pelo eval do LLM (item 5 da Fase 2) e pela conferência manual:

1. a afirmação de cada marcador é o texto desde a fronteira anterior (marcador anterior, quebra
   de linha ou célula de tabela) até o marcador. Um marcador no fim de um item com várias frases
   responde por todas elas: fato sem citação no mesmo item conta contra o marcador que o fecha;
2. dela saem os fatos verificáveis: números decimais e percentuais ("0,9%", "0,1"), datas
   (dd/mm/aaaa) e códigos de regra ("UB56-10");
3. o veredito por citação: `sustenta` (todos os fatos estão no texto do trecho), `nao_sustenta`
   (falta algum) ou `nao_verificavel` (a afirmação não tem fato desse tipo).

Para regra de NT, a situação de vigência ("definida desde 05/10/2026") vem da tabela de vigência,
não do texto: datas não são conferidas nesses trechos.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

_MARCADOR = re.compile(r"\[\[fonte:(\d+)\]\]")
# quebra de linha ou separador de célula (o marcador anterior já delimita pelo início)
_FRONTEIRA = re.compile(r"\n|\|")
_NUMERO = re.compile(r"(?<![\d/])(\d+,\d+)(?!\d)|(?<![\d,/])(\d+)\s*%")
_DATA = re.compile(r"\b(\d{2}/\d{2}/\d{4})\b")
_REGRA = re.compile(r"\b([A-Z]{1,3}\d{1,3}[a-z]?-\d{2,3})\b")


@dataclass(frozen=True)
class Conferencia:
    trecho_id: int
    afirmacao: str
    fatos: tuple[str, ...]
    ausentes: tuple[str, ...]

    @property
    def veredito(self) -> str:
        if not self.fatos:
            return "nao_verificavel"
        return "nao_sustenta" if self.ausentes else "sustenta"


def fatos_da_afirmacao(afirmacao: str, *, com_datas: bool = True) -> tuple[str, ...]:
    fatos: list[str] = []
    for m in _NUMERO.finditer(afirmacao):
        fatos.append(m.group(1) or m.group(2))
    if com_datas:
        fatos += _DATA.findall(afirmacao)
    fatos += _REGRA.findall(afirmacao)
    return tuple(dict.fromkeys(fatos))  # sem repetição, na ordem


_MESES = [
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
]


def _data_presente(fato: str, texto: str) -> bool:
    """dd/mm/aaaa no texto literal ou por extenso ("31 de dezembro de 2026", "1º de março…")."""
    if fato in texto:
        return True
    d, m, a = (int(x) for x in fato.split("/"))
    if not 1 <= m <= 12:
        return False
    dia = r"1\s*[º°o]?" if d == 1 else str(d)
    return (
        re.search(rf"(?<!\d){dia}\s+de\s+{_MESES[m - 1]}\s+de\s+{a}", texto, re.IGNORECASE)
        is not None
    )


def _presente(fato: str, texto: str) -> bool:
    if "/" in fato:
        return _data_presente(fato, texto)
    if "-" in fato:
        return fato in texto
    return re.search(rf"(?<![\d,]){re.escape(fato)}(?![\d])", texto) is not None


def conferir(
    resposta: str,
    textos: Mapping[int, str],
    regras_nt: set[int] | None = None,
) -> list[Conferencia]:
    """`textos`: texto próprio de cada trecho citado (sem contexto). Uma por marcador."""
    regras_nt = regras_nt or set()
    resultado: list[Conferencia] = []
    inicio = 0
    for m in _MARCADOR.finditer(resposta):
        trecho = resposta[inicio : m.start()]
        partes = _FRONTEIRA.split(trecho)
        afirmacao = (partes[-1] if partes else trecho).strip(" \t.;:,")
        if not afirmacao and resultado:  # marcadores seguidos: mesma afirmação
            afirmacao = resultado[-1].afirmacao
        tid = int(m.group(1))
        fatos = fatos_da_afirmacao(afirmacao, com_datas=tid not in regras_nt)
        texto = textos.get(tid, "")
        ausentes = tuple(f for f in fatos if not _presente(f, texto))
        resultado.append(Conferencia(tid, afirmacao, fatos, ausentes))
        inicio = m.end()
    return resultado
