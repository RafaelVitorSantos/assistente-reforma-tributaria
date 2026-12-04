"""Ementa e estrutura de cada norma como trechos citáveis (perguntas de visão geral; ADR 0020).

- `ementa`: o texto oficial da ementa, com o título formal no contexto ("Lei Complementar nº 227,
  de 13 de janeiro de 2026"). A data no título é a DA NORMA, não a da publicação.
- `estrutura`: livros, partes, títulos e capítulos, cada um com o intervalo de artigos, montado a
  partir do texto compilado (metadados.derivado = true). Seções ficam de fora para o trecho caber
  na resposta da ferramenta.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date

from chatrt_ingest.parsers.lei_planalto import Dispositivo, NormaParseada
from chatrt_ingest.vigencia.motor import TrechoPlanejado

MESES = [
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
NOME_TIPO = {
    "lc": "Lei Complementar",
    "ec": "Emenda Constitucional",
    "lei": "Lei",
    "decreto": "Decreto",
}
NIVEIS = ("livro", "parte", "titulo", "capitulo")


def data_por_extenso(d: date) -> str:
    dia = "1º" if d.day == 1 else str(d.day)
    return f"{dia} de {MESES[d.month - 1]} de {d.year}"


def ler_data_extenso(texto: str | None) -> date | None:
    """'30 DE JULHO DE 2026' / '1º de março de 2027' -> date."""
    if not texto:
        return None
    m = re.search(r"(\d{1,2})\s*[º°o]?\s+de\s+([a-zç]+)\s+de\s+(\d{4})", texto, re.I)
    if not m or m.group(2).lower() not in MESES:
        return None
    return date(int(m.group(3)), MESES.index(m.group(2).lower()) + 1, int(m.group(1)))


def titulo_formal(tipo: str | None, numero: str | None, data: date | None) -> str | None:
    if not (tipo in NOME_TIPO and numero):
        return None
    base = f"{NOME_TIPO[tipo]} nº {numero}"
    return f"{base}, de {data_por_extenso(data)}" if data else base


def _rotulo_artigo(d: Dispositivo) -> str:
    return re.sub(r"^art\.\s*", "", d.rotulo, flags=re.I).strip()


def texto_estrutura(identificador: str, dispositivos: Sequence[Dispositivo]) -> str | None:
    """Árvore de livros/partes/títulos/capítulos com o 1º e o último artigo de cada nó."""
    artigos = [d for d in dispositivos if d.tipo == "artigo" and not d.citado_de]
    if not artigos:
        return None
    # nós na ordem em que aparecem: caminho (tupla de rótulos) -> [primeiro, último]
    nos: dict[tuple[str, ...], list[str]] = {}
    for a in artigos:
        caminho: tuple[str, ...] = ()
        for nivel in NIVEIS:
            if nivel in a.estrutura:
                caminho = (*caminho, a.estrutura[nivel])
                faixa = nos.setdefault(caminho, [_rotulo_artigo(a), _rotulo_artigo(a)])
                faixa[1] = _rotulo_artigo(a)
    if not nos:
        return None
    linhas = [f"Estrutura da {identificador} (livros, títulos e capítulos, com os artigos):"]
    for caminho, (ini, fim) in nos.items():
        intervalo = f"art. {ini}" if ini == fim else f"arts. {ini} a {fim}"
        linhas.append(f"{'  ' * (len(caminho) - 1)}{caminho[-1]} ({intervalo})")
    anexos = [d for d in dispositivos if d.tipo == "anexo" and not d.citado_de]
    if anexos:
        linhas.append("Anexos: " + "; ".join(f"{d.rotulo} – {d.texto[:90]}" for d in anexos))
    return "\n".join(linhas)


def trechos_de_visao_geral(
    norma: NormaParseada, identificador: str, inicio: date
) -> list[TrechoPlanejado]:
    trechos: list[TrechoPlanejado] = []
    titulo = titulo_formal(norma.tipo, norma.numero, norma.data)
    if norma.ementa:
        trechos.append(
            TrechoPlanejado(
                chave="ementa",
                caminho="ementa",
                tipo="ementa",
                ordem=-2,
                contexto=titulo,
                texto=norma.ementa,
                vigencia_inicio=inicio,
                vigencia_fim=None,
                alterado_por=None,
                redacao="atual",
                metadados={"data_norma": str(norma.data) if norma.data else None},
            )
        )
    estrutura = texto_estrutura(identificador, norma.dispositivos)
    if estrutura:
        trechos.append(
            TrechoPlanejado(
                chave="estrutura",
                caminho="estrutura",
                tipo="estrutura",
                ordem=-1,
                contexto=titulo,
                texto=estrutura,
                vigencia_inicio=inicio,
                vigencia_fim=None,
                alterado_por=None,
                redacao="atual",
                metadados={"derivado": True, "nota": "montado a partir do texto compilado"},
            )
        )
    return trechos
