"""Leitura segura do XML de NF-e/NFC-e e extração do que as regras precisam (ADR 0022).

O XML vem do usuário (dado não confiável): sem DTD, sem entidades externas, sem rede, com limite
de tamanho. O conteúdo do XML nunca vai para log; os resultados guardam CPF/CNPJ mascarados.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from lxml import etree

NS = "http://www.portalfiscal.inf.br/nfe"
MAX_BYTES = 5 * 1024 * 1024
# Limites de estrutura: o XML vem do usuário e a validação pelo XSD cresce muito mais que
# linearmente com atributos estranhos (5000 atributos num elemento seguraram a CPU por minutos).
# Uma NF-e de verdade tem no máximo ~6 atributos por elemento e profundidade ~15.
MAX_ATRIBUTOS = 20
MAX_PROFUNDIDADE = 60
MAX_ELEMENTOS = 250_000
LIMITE_VALOR = Decimal("1e15")  # acima disso o campo é tratado como ilegível


def _inteiro(txt: str | None) -> int | None:
    """Inteiro ASCII ou None (str.isdigit aceita "²", que int() recusa)."""
    return int(txt) if txt and txt.isascii() and txt.isdigit() else None


class ErroXml(ValueError):
    """XML ilegível ou fora do escopo (a mensagem é segura para mostrar ao usuário)."""


def _q(caminho: str) -> str:
    return "/".join(f"{{{NS}}}{p}" if p and p != "." else p for p in caminho.split("/"))


class No:
    """Envolve um elemento e oferece leitura por caminho relativo (sem namespace)."""

    def __init__(self, el: Any) -> None:
        self.el = el

    def achar(self, caminho: str) -> No | None:
        e = self.el.find(_q(caminho))
        return No(e) if e is not None else None

    def todos(self, caminho: str) -> list[No]:
        return [No(e) for e in self.el.findall(_q(caminho))]

    def tem(self, caminho: str) -> bool:
        return self.el.find(_q(caminho)) is not None

    def txt(self, caminho: str) -> str | None:
        e = self.el.find(_q(caminho))
        return e.text.strip() if e is not None and e.text else None

    def dec(self, caminho: str) -> Decimal | None:
        t = self.txt(caminho)
        if t is None:
            return None
        try:
            v = Decimal(t)
        except InvalidOperation:
            return None
        # NaN, Infinity e números absurdos (1e308) quebrariam a aritmética das regras
        return v if v.is_finite() and abs(v) <= LIMITE_VALOR else None


@dataclass
class Item:
    n: int
    no: No
    ibscbs: No | None
    produto: str = ""
    ncm: str = ""
    v_prod: Decimal | None = None


@dataclass
class Documento:
    modelo: int
    versao_leiaute: str
    chave: str
    crt: int | None
    data_emissao: date | None
    finalidade: int | None
    uf: str | None
    emitente: str  # CNPJ/CPF mascarado
    destinatario: str
    itens: list[Item] = field(default_factory=list)
    total_ibscbs: No | None = None
    total_is: No | None = None
    raiz: Any = None  # elemento <NFe> (para o XSD)
    tp_nf_debito: str | None = None  # ide/tpNFDebito (07 = perda em estoque)
    ambiente: str = "producao"  # ide/tpAmb: 1 = produção, 2 = homologação

    def itens_com_ibscbs(self) -> list[Item]:
        return [i for i in self.itens if i.ibscbs is not None]


_RX_DOC = re.compile(r"\d{11}|\d{14}")


def mascarar_documento(valor: str | None) -> str:
    """CPF/CNPJ só com o que identifica sem expor: CNPJ 12.345.***/****-**, CPF ***.456.***-**."""
    if not valor:
        return "—"
    d = re.sub(r"\D", "", valor)
    if len(d) == 14:
        return f"{d[:2]}.{d[2:5]}.***/****-**"
    if len(d) == 11:
        return f"***.{d[3:6]}.***-**"
    return "***"


def _data(txt: str | None) -> date | None:
    if not txt:
        return None
    try:
        return datetime.fromisoformat(txt[:19]).date()
    except ValueError:
        return None


def _conferir_estrutura(raiz: Any) -> None:
    """Recusa estrutura fora do que uma NF-e tem (antes do XSD, que é o passo caro)."""
    total = 0
    pilha = [(raiz, 1)]
    while pilha:
        el, nivel = pilha.pop()
        total += 1
        if nivel > MAX_PROFUNDIDADE:
            raise ErroXml(f"XML com mais de {MAX_PROFUNDIDADE} níveis de aninhamento")
        if len(el.attrib) > MAX_ATRIBUTOS:
            raise ErroXml(f"elemento com mais de {MAX_ATRIBUTOS} atributos (NF-e não tem isso)")
        if total > MAX_ELEMENTOS:
            raise ErroXml(f"XML com mais de {MAX_ELEMENTOS} elementos")
        pilha.extend((f, nivel + 1) for f in el if isinstance(f.tag, str))


def ler(conteudo: bytes) -> Documento:
    if not conteudo or not conteudo.strip():
        raise ErroXml("o arquivo está vazio")
    if len(conteudo) > MAX_BYTES:
        raise ErroXml(f"o arquivo passa do limite de {MAX_BYTES // (1024 * 1024)} MB")
    if b"<!DOCTYPE" in conteudo[:4096].upper() or b"<!ENTITY" in conteudo.upper():
        raise ErroXml("XML com DTD ou entidades não é aceito (NF-e não usa)")
    parser = etree.XMLParser(
        resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False, recover=False
    )
    try:
        raiz = etree.fromstring(conteudo, parser)
    except etree.XMLSyntaxError as exc:
        raise ErroXml(f"XML mal formado: {str(exc)[:160]}") from exc
    _conferir_estrutura(raiz)
    nfe = raiz if etree.QName(raiz).localname == "NFe" else raiz.find(_q("NFe"))
    if nfe is None or etree.QName(nfe).namespace != NS:
        raise ErroXml("não é uma NF-e/NFC-e (elemento NFe do namespace da NF-e não encontrado)")
    inf = nfe.find(_q("infNFe"))
    if inf is None:
        raise ErroXml("NFe sem o grupo infNFe")
    no = No(inf)
    modelo = no.txt("ide/mod")
    if modelo not in ("55", "65"):
        raise ErroXml(
            f"modelo {modelo or 'não informado'}: só NF-e (55) e NFC-e (65) são analisadas"
        )
    doc = Documento(
        modelo=int(modelo),
        versao_leiaute=inf.get("versao", ""),
        chave=(inf.get("Id") or "").removeprefix("NFe"),
        crt=_inteiro(no.txt("emit/CRT")),
        data_emissao=_data(no.txt("ide/dhEmi")),
        finalidade=_inteiro(no.txt("ide/finNFe")),
        uf=no.txt("emit/enderEmit/UF"),
        emitente=mascarar_documento(no.txt("emit/CNPJ") or no.txt("emit/CPF")),
        destinatario=mascarar_documento(
            no.txt("dest/CNPJ") or no.txt("dest/CPF") or no.txt("dest/idEstrangeiro")
        ),
        total_ibscbs=no.achar("total/IBSCBSTot"),
        total_is=no.achar("total/ISTot"),
        raiz=nfe,
        tp_nf_debito=no.txt("ide/tpNFDebito"),
        ambiente="homologacao" if no.txt("ide/tpAmb") == "2" else "producao",
    )
    for det in no.todos("det"):
        n = _inteiro(det.el.get("nItem")) or len(doc.itens) + 1  # nItem ausente/ilegível: ordem
        doc.itens.append(
            Item(
                n=n,
                no=det,
                ibscbs=det.achar("imposto/IBSCBS"),
                produto=det.txt("prod/xProd") or "",
                ncm=det.txt("prod/NCM") or "",
                v_prod=det.dec("prod/vProd"),
            )
        )
    return doc
