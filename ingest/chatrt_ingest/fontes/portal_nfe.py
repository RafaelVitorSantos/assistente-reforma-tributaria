"""Coletor do Portal Nacional da NF-e (docs/fontes-oficiais.md).

- O portal exige cookie (AspxAutoDetectCookieSupport): sem cookie jar, entra em loop de redirect.
- Arquivos vêm de `exibirArquivo.aspx?conteudo=<token opaco>`; o nome real vem no
  Content-Disposition.
- A lista separa os documentos vigentes dos "Documentos não vigentes" (versões anteriores).
- Versões nunca são fixadas no código: sempre descobertas na listagem.
"""

from __future__ import annotations

import html
import http.cookiejar
import re
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date

from chatrt_ingest.fontes.tls import contexto

BASE = "https://www.nfe.fazenda.gov.br/portal/"
LISTA_NOTAS_TECNICAS = "04BIflQt1aY="
LISTA_INFORMES_TECNICOS = "hXzemuyNHW4="
UA = "Mozilla/5.0 (compatible; ChatRT-coletor/0.1)"

_RX_ITEM = re.compile(
    r'<a[^>]+href="(exibirArquivo\.aspx\?conteudo=[^"]+)"[^>]*>(.*?)</a>', re.S | re.I
)
_RX_NT = re.compile(r"Nota\s+T[ée]cnica\s+(?:NT)?\s*(\d{4}\.\d{3})\W*v\.?\s*(\d+\.\d+[a-z]?)", re.I)
RX_INFORME_TECNICO = _RX_IT = re.compile(
    r"Informe\s+T[ée]cnico\s+(\d{4}\.\d{3})\W*v\.?\s*(\d+\.\d+[a-z]?)", re.I
)
_RX_PUBLICADA = re.compile(r"Publicad[ao]\s+em\s+(\d{2})/(\d{2})/(\d{4})", re.I)


@dataclass(frozen=True)
class ItemPortal:
    numero: str  # "2025.002"
    versao: str  # "1.53"
    publicacao: date | None
    url: str
    vigente: bool  # False = na seção "Documentos não vigentes"
    titulo: str


def _texto(fragmento: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragmento))).strip()


def _url_arquivo(href: str) -> str:
    """O token de `conteudo` é base64 e às vezes vem com espaço no HTML: percent-encode sempre."""
    token = href.split("conteudo=", 1)[1]
    return BASE + "exibirArquivo.aspx?conteudo=" + urllib.parse.quote(token, safe="")


def interpretar_lista(pagina_html: str, rx: re.Pattern[str] = _RX_NT) -> list[ItemPortal]:
    """Itens da lista do portal. `rx`: título de Nota Técnica (padrão) ou de Informe Técnico."""
    marco = pagina_html.find("Documentos não vigentes")
    itens: list[ItemPortal] = []
    vistos: set[tuple[str, str]] = set()
    for m in _RX_ITEM.finditer(pagina_html):
        titulo = _texto(m.group(2))
        nt = rx.search(titulo)
        if not nt:
            continue
        chave = (nt.group(1), nt.group(2))
        if chave in vistos:
            continue
        vistos.add(chave)
        pub = _RX_PUBLICADA.search(titulo)
        itens.append(
            ItemPortal(
                numero=nt.group(1),
                versao=nt.group(2),
                publicacao=date(int(pub[3]), int(pub[2]), int(pub[1])) if pub else None,
                url=_url_arquivo(html.unescape(m.group(1))),
                vigente=marco < 0 or m.start() < marco,
                titulo=titulo,
            )
        )
    return itens


def chave_versao(versao: str) -> tuple[int, int, str]:
    """'1.10a' -> (1, 10, 'a'): ordena versões numericamente (1.9 < 1.10)."""
    m = re.match(r"(\d+)\.(\d+)([a-z]?)", versao)
    return (int(m[1]), int(m[2]), m[3]) if m else (0, 0, versao)


class PortalNFe:
    def __init__(self, timeout: float = 120.0) -> None:
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
            urllib.request.HTTPSHandler(context=contexto()),
        )
        self._opener.addheaders = [("User-Agent", UA)]
        self._timeout = timeout
        self._aquecido = False

    def _get(self, url: str) -> bytes:
        if not self._aquecido:  # obtém o cookie de sessão
            self._opener.open(BASE + "principal.aspx", timeout=self._timeout).read()
            self._aquecido = True
        with self._opener.open(url, timeout=self._timeout) as r:
            dados: bytes = r.read()
        return dados

    def listar(
        self, tipo_conteudo: str = LISTA_NOTAS_TECNICAS, rx: re.Pattern[str] = _RX_NT
    ) -> list[ItemPortal]:
        url = BASE + "listaConteudo.aspx?tipoConteudo=" + urllib.parse.quote(tipo_conteudo, safe="")
        bruto = self._get(url)
        try:
            pagina = bruto.decode("utf-8")
        except UnicodeDecodeError:
            pagina = bruto.decode("windows-1252", errors="replace")
        return interpretar_lista(pagina, rx)

    def baixar_pdf(self, url: str) -> bytes:
        dados = self._get(url)
        if not dados.startswith(b"%PDF"):
            raise ValueError(f"o portal não devolveu um PDF para {url}")
        return dados
