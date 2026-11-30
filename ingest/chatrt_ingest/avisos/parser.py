"""Avisos do Portal DF-e da SVRS (https://dfe-portal.svrs.rs.gov.br/Nfe/Avisos).

A página lista todos os avisos (`article.conteudo-lista__item`): autor (categoria), data
(`<time datetime="dd/mm/aaaa">`), título (`<a id="#3022">`) e corpo. Cada aviso tem URL própria
(`/Nfe/Avisos/3022`). A página declara UTF-8, mas o corpo dos avisos vem em Windows-1252: a
decodificação aceita os dois.
"""

from __future__ import annotations

import codecs
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, cast

from lxml import html as lxml_html
from lxml.html import HtmlElement

URL_BASE = "https://dfe-portal.svrs.rs.gov.br"
URL_AVISOS_NFE = f"{URL_BASE}/Nfe/Avisos"


@dataclass(frozen=True)
class Aviso:
    id: str  # "3022"
    data: date
    autor: str
    titulo: str
    texto: str  # título + corpo, uma linha por parágrafo

    @property
    def url(self) -> str:
        return f"{URL_AVISOS_NFE}/{self.id}"


def _cp1252_no_erro(erro: UnicodeError) -> tuple[str, int]:
    if not isinstance(erro, UnicodeDecodeError):
        raise erro
    trecho = erro.object[erro.start : erro.end]
    return bytes(trecho).decode("cp1252", errors="replace"), erro.end


codecs.register_error("chatrt_cp1252", _cp1252_no_erro)


def decodificar(conteudo: bytes) -> str:
    return conteudo.decode("utf-8", errors="chatrt_cp1252")


def _limpo(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("\xa0", " ")).strip()


def _elementos(el: HtmlElement, xpath: str) -> list[HtmlElement]:
    return [x for x in cast(list[Any], el.xpath(xpath)) if isinstance(x, HtmlElement)]


def _textos(el: HtmlElement, xpath: str) -> list[str]:
    return [str(x) for x in cast(list[Any], el.xpath(xpath))]


def parse_avisos(conteudo: bytes) -> list[Aviso]:
    doc = lxml_html.fromstring(decodificar(conteudo))
    avisos: list[Aviso] = []
    for art in _elementos(doc, '//article[contains(@class, "conteudo-lista__item")]'):
        ancora = _elementos(art, ".//h2//a[@id]")
        quando = _textos(art, ".//time/@datetime")
        if not ancora or not quando:
            continue
        id_ = str(ancora[0].get("id", "")).lstrip("#")
        if not id_.isdigit():
            continue
        titulo = _limpo(ancora[0].text_content())
        categorias = _elementos(art, ".//ul[contains(@class, 'lista-categoria')]//a")
        autor = _limpo(" ".join(a.text_content() for a in categorias))
        for cab in _elementos(art, "./header"):
            pai = cab.getparent()
            if pai is not None:
                pai.remove(cab)
        for br in _elementos(art, ".//br"):
            br.tail = "\n" + (br.tail or "")
        linhas = [_limpo(p.text_content()) for p in _elementos(art, ".//p | .//li")]
        linhas = [x for x in linhas if x]
        if not linhas:
            linhas = [_limpo(art.text_content())]
        avisos.append(
            Aviso(
                id=id_,
                data=datetime.strptime(quando[0].strip(), "%d/%m/%Y").date(),
                autor=autor,
                titulo=titulo,
                texto="\n".join([titulo, *linhas]),
            )
        )
    return avisos
