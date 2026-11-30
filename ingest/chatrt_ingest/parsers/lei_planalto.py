"""Parser de normas do Planalto (HTML) para dispositivos hierárquicos.

Entrada: a página **multivigente** do Planalto (ex.: `lcp214.htm`), que traz a redação atual e as
anteriores riscadas (`text-decoration: line-through`). Saída: um dispositivo por artigo, parágrafo,
inciso, alínea e item, com:

- `chave` estável entre versões (`art4.par4`, `art33.par4.inc1`) e caminho legível
  ("art. 4º > § 4º");
- `contexto`: textos dos ancestrais (caput › § › inciso), pela regra "cada trecho carrega o
  caput";
- `redacoes_anteriores`: textos riscados que precederam a redação atual;
- `anotacoes`: "(Redação dada pela LC 227/2026)", "(Incluído…)", "(Revogado…)", "(Vigência: …)",
  com o link do Planalto para o dispositivo alterador.

O parser **não** atribui datas de efeito (isso fica no YAML revisado, ver ADR 0002). Ele só expõe
o que a página diz.

Decisões de projeto (ver docs/fontes-oficiais.md):
- **Texto citado** (artigos de outra norma sendo alterados, ex.: "passa a vigorar com as seguintes
  alterações:") vira trecho com prefixo do artigo alterador (`art496.cit.art9.inc4`), nunca artigo
  próprio. O bloco termina no próximo artigo da própria norma pela numeração sequencial (aspas são
  inconsistentes no Planalto).
- Linhas só de reticências ("I - ......") mantêm a hierarquia, mas não geram trecho.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

import lxml.html
from lxml.html import HtmlElement

TipoDispositivo = Literal[
    "artigo", "paragrafo", "inciso", "alinea", "item", "anexo", "tabela_linha"
]
TipoAnotacao = Literal[
    "redacao_dada",
    "incluido",
    "revogado",
    "vide",
    "vigencia",
    "producao_efeitos",
    "vetado",
    "promulgacao",
    "outro",
]

# ---------------------------------------------------------------------------------------------
# Modelo de saída


@dataclass(frozen=True)
class Anotacao:
    tipo: TipoAnotacao
    texto: str
    norma: str | None = None  # "LC 227/2026"
    href: str | None = None  # "Lcp227.htm#art174" (aponta o dispositivo alterador)
    vigencia_inicio: date | None = None
    vigencia_fim: date | None = None  # exclusivo


@dataclass
class Dispositivo:
    chave: str
    caminho: str
    tipo: TipoDispositivo
    ordem: int
    rotulo: str
    texto: str  # redação atual ("" se revogado)
    contexto: str | None = None
    ancora: str | None = None  # name="..." do Planalto, para montar o link oficial
    anotacoes: list[Anotacao] = field(default_factory=list)
    redacoes_anteriores: list[str] = field(default_factory=list)
    revogado: bool = False
    citado_de: str | None = None  # norma alterada, quando é texto citado
    estrutura: dict[str, str] = field(default_factory=dict)  # livro/título/capítulo/seção


@dataclass
class NormaParseada:
    tipo: str | None  # "lc", "ec", "lei", "decreto"
    numero: str | None
    data: date | None
    ementa: str | None
    dispositivos: list[Dispositivo]
    avisos: list[str]
    data_publicacao: date | None = None  # 1ª publicação no DOU ("Este texto não substitui…")

    def por_chave(self) -> dict[str, Dispositivo]:
        return {d.chave: d for d in self.dispositivos}


# ---------------------------------------------------------------------------------------------
# Expressões

_ESPACOS = re.compile(r"\s+")
_RX_ART = re.compile(
    r"^Art\s*\.\s*(?P<n>\d+)\s*(?:º|°|o\b)?\s*(?:-\s*(?P<s>[A-Z]{1,2}))?\s*\.?(?=\s|$|[.…])"
)
# "o" como ordinal: redação antiga do Planalto usa <sup>o</sup> ("§ 1o O conceito…").
_RX_PAR = re.compile(
    r"^§\s*(?P<n>\d+)\s*(?:º|°|o(?=[\s.]))?\s*(?:-\s*(?P<s>[A-Z]{1,2}))?\s*\.?(?=\s|$|[.…])"
)
_RX_PAR_UNICO = re.compile(r"^Par[áa]grafo\s+[úu]nico\s*\.?", re.I)
_RX_INC = re.compile(r"^(?P<n>[IVXLCDM]+)(?:\s*-\s*(?P<s>[A-Z]{1,2}))?\s*[-–—]\s*")
_RX_ALI = re.compile(r"^(?P<n>[a-z])(?:\s*-\s*(?P<s>[A-Z]{1,2}))?\s*\)\s*")
_RX_ITEM = re.compile(r"^(?P<n>\d+)(?:\s*-\s*(?P<s>[A-Z]{1,2}))?\s*\.\s+")
_RX_TITULO = re.compile(
    r"^(?P<nivel>LIVRO|PARTE|T[ÍI]TULO|CAP[ÍI]TULO|SE[ÇC][ÃA]O|SUBSE[ÇC][ÃA]O)\s+"
    r"(?P<n>[IVXLCDM]+(?:-[A-Z])?|[ÚU]NIC[OA]|PRELIMINAR|GERAL|ESPECIAL)\b",
    re.I,
)
_RX_ANEXO = re.compile(r"^ANEXO\s+(?P<n>[IVXLCDM]+(?:-[A-Z])?|[ÚU]NICO)\s*$", re.I)
_RX_CABECALHO = re.compile(
    r"^(?P<tipo>LEI COMPLEMENTAR|EMENDA CONSTITUCIONAL|LEI|DECRETO)\s+N\s*[º°o]\s*(?P<num>[\d.]+)"
    r"\s*,\s*DE\s+(?P<d>\d{1,2})\s*[º°o]?\s+DE\s+(?P<m>[A-ZÇ]+)\s+DE\s+(?P<a>\d{4})",
    re.I,
)
_RX_ANOT = re.compile(
    r"\(\s*(?P<corpo>(?:Reda[çc][ãa]o\s+dada|Inclu[íi]d[oa]s?|Revogad[oa]s?|Vide|Vig[êe]ncia|"
    r"Produ[çc][ãa]o\s+de\s+efeitos?|Promulga[çc][ãa]o|Regulamento|Renumerad[oa]|VETAD[OA]|Vetad[oa])"
    r"[^()]*)\)",
)
_RX_NORMA = re.compile(
    r"(?P<tipo>Lei\s+Complementar|Emenda\s+Constitucional|Medida\s+Provis[óo]ria|Decreto-Lei|Decreto|Lei)"
    r"\s*n\s*[º°o]\s*(?P<num>[\d.]+)\s*,?\s*de\s+(?:\d{1,2}\s*[º°o]?\s+de\s+\w+\s+de\s+)?(?P<ano>\d{4})",
    re.I,
)
_RX_VIGENCIA = re.compile(
    r"Vig[êe]ncia\s*:\s*(?:(?P<d1>\d{1,2})\s*[º°]?/(?P<m1>\d{1,2})/(?P<a1>\d{4})"
    r"\s*(?:a|até)\s*(?P<d2>\d{1,2})\s*[º°]?/(?P<m2>\d{1,2})/(?P<a2>\d{4})"
    r"|a\s+partir\s+de\s+(?P<d3>\d{1,2})\s*[º°]?/(?P<m3>\d{1,2})/(?P<a3>\d{4}))",
    re.I,
)
# Caput que abre um bloco de texto citado (alteração de outra norma).
_RX_ABRE_CITACAO = re.compile(
    r"(passa(?:m)?\s+a\s+vigorar|acrescid[oa]s?\s+d[oa]s?\s+seguintes?|"
    r"com\s+a\s+seguinte\s+reda[çc][ãa]o|seguintes\s+altera[çc][õo]es|"
    r"alterad[oa]s?\s+(?:da|na)\s+seguinte\s+forma)",
    re.I,
)
_RX_NORMA_ALTERADA = re.compile(
    r"^(?:Art\s*\.\s*\d+\S*\s+)?(?:O|A|Os|As)\s+(?P<nome>.+?)\s*,?\s+passa(?:m)?\s+a\s+vigorar",
    re.I,
)
# Links de anotação sem parênteses (ex.: "… alterações: Vigência", "(VETADO). Produção de efeitos").
_LINKS_ANOTACAO = {
    "vigência": "vigencia",
    "vigencia": "vigencia",
    "produção de efeitos": "producao_efeitos",
    "producao de efeitos": "producao_efeitos",
    "regulamento": "outro",
    "vide": "vide",
    "mensagem de veto": "outro",
}
_ASPAS_ABRE = "“\"'«"
_ASPAS_FECHA = "”\"'»"
_RX_DOU = re.compile(
    r"publicad[oa]\s+no\s+D\.?\s*O\.?\s*U\.?\s*(?:de\s*)?(?P<d>\d{1,2})\.(?P<m>\d{1,2})\.(?P<a>\d{4})",
    re.I,
)
_RX_RESTO_DE_VETO = re.compile(r"[\s.;:,–—-]*(?:\(?\s*VETAD[OA]\s*\)?)?[\s.;:,]*")
_RX_FECHA_CITACAO = re.compile(r"[”\"]\s*(?:\((?:NR|AC)\))?\s*$|\((?:NR|AC)\)\s*$")
_RX_REF_NORMA_ANEXO = re.compile(r"^\(\s*(?:Lei|Lei Complementar|Decreto|Emenda)[^()]*\)$", re.I)
_SO_RETICENCIAS = re.compile(r"^[\s.…_\-–—”\"]*(?:\((?:NR|AC)\))?[\s.”\"]*$")
_MESES = {
    "JANEIRO": 1,
    "FEVEREIRO": 2,
    "MARCO": 3,
    "ABRIL": 4,
    "MAIO": 5,
    "JUNHO": 6,
    "JULHO": 7,
    "AGOSTO": 8,
    "SETEMBRO": 9,
    "OUTUBRO": 10,
    "NOVEMBRO": 11,
    "DEZEMBRO": 12,
}


# ---------------------------------------------------------------------------------------------
# Utilidades de texto


def _norm(s: str) -> str:
    s = s.replace("\xa0", " ").replace("​", "")
    s = _ESPACOS.sub(" ", s).strip()
    s = re.sub(r"\s+([,;:.)])", r"\1", s)  # "Federal ;" -> "Federal;"
    s = re.sub(r"\(\s+", "(", s)
    return s


def _sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def _romano(r: str) -> int:
    v = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    total, ant = 0, 0
    for c in reversed(r.upper()):
        n = v[c]
        total = total - n if n < ant else total + n
        ant = max(ant, n)
    return total


def _abrev_norma(m: re.Match[str]) -> str:
    tipo = _sem_acento(m.group("tipo")).lower()
    sigla = {
        "lei complementar": "LC",
        "emenda constitucional": "EC",
        "medida provisoria": "MP",
        "decreto-lei": "DL",
        "decreto": "Decreto",
        "lei": "Lei",
    }[_ESPACOS.sub(" ", tipo)]
    return f"{sigla} {m.group('num')}/{m.group('ano')}"


def _decodificar(conteudo: bytes) -> str:
    try:
        return conteudo.decode("utf-8")
    except UnicodeDecodeError:
        return conteudo.decode("windows-1252", errors="replace")


# ---------------------------------------------------------------------------------------------
# Leitura de um bloco <p>


@dataclass
class _Bloco:
    vigente: str  # texto não riscado, sem anotações
    riscado: str  # texto riscado
    anotacoes: list[Anotacao]
    ancora: str | None
    centralizado: bool


def _eh_riscado(el: HtmlElement) -> bool:
    estilo = (el.get("style") or "").replace(" ", "").lower()
    return "line-through" in estilo or el.tag in ("strike", "s", "del")


def _segmentos(
    el: HtmlElement, riscado: bool = False, link: str | None = None
) -> Iterator[tuple[str, bool, str | None]]:
    riscado = riscado or _eh_riscado(el)
    if el.tag == "a" and el.get("href"):
        link = el.get("href")
    if el.text:
        yield el.text, riscado, link
    for filho in el:
        if not isinstance(filho.tag, str):  # comentários
            if filho.tail:
                yield filho.tail, riscado, link
            continue
        yield from _segmentos(filho, riscado, link)
        if filho.tail:
            yield filho.tail, riscado, link


def _anotacao(corpo: str, href: str | None) -> Anotacao:
    c = _norm(corpo)
    base = _sem_acento(c).lower()
    tipo: TipoAnotacao
    if base.startswith("redacao dada"):
        tipo = "redacao_dada"
    elif base.startswith("incluid"):
        tipo = "incluido"
    elif base.startswith("revogad"):
        tipo = "revogado"
    elif base.startswith("vide"):
        tipo = "vide"
    elif base.startswith("vigencia"):
        tipo = "vigencia"
    elif base.startswith("producao de efeito"):
        tipo = "producao_efeitos"
    elif base.startswith("vetad"):
        tipo = "vetado"
    elif base.startswith("promulgac"):
        tipo = "promulgacao"  # "(Promulgação partes vetadas)": veto derrubado
    else:
        tipo = "outro"
    m = _RX_NORMA.search(c)
    ini = fim = None
    if (v := _RX_VIGENCIA.search(c)) is not None:
        if v.group("a1"):
            ini = date(int(v.group("a1")), int(v.group("m1")), int(v.group("d1")))
            fim = date(int(v.group("a2")), int(v.group("m2")), int(v.group("d2"))) + timedelta(
                days=1
            )
        else:
            ini = date(int(v.group("a3")), int(v.group("m3")), int(v.group("d3")))
    return Anotacao(tipo, c, _abrev_norma(m) if m else None, href, ini, fim)


def _ler_bloco(p: HtmlElement) -> _Bloco:
    vig_partes: list[str] = []
    risc_partes: list[str] = []
    anotacoes: list[Anotacao] = []
    hrefs_por_texto: list[tuple[str, str | None]] = []
    for texto, eh_riscado, link in _segmentos(p):
        # Link de anotação ("Produção de efeitos", "Vigência") às vezes vem riscado na página
        # multivigente: continua sendo anotação, não redação anterior.
        rotulo_link = _sem_acento(_norm(texto)).lower().strip(" .")
        if link and rotulo_link in _LINKS_ANOTACAO:
            nova = Anotacao(_LINKS_ANOTACAO[rotulo_link], _norm(texto), None, link)  # type: ignore[arg-type]
            if nova not in anotacoes:
                anotacoes.append(nova)
            continue
        if eh_riscado:
            risc_partes.append(texto)
            continue
        vig_partes.append(texto)
        hrefs_por_texto.append((texto, link))

    vigente = _norm("".join(vig_partes))
    # Anotações entre parênteses: extraídas e removidas do texto.
    for m in _RX_ANOT.finditer(vigente):
        href = next(
            (h for t, h in hrefs_por_texto if h and _norm(t) and _norm(t) in m.group(0)), None
        )
        if href is None:  # anotação partida em vários nós de texto: procura pelo início
            inicio = m.group("corpo")[:12]
            href = next((h for t, h in hrefs_por_texto if h and inicio in _norm(t)), None)
        anotacoes.append(_anotacao(m.group("corpo"), href))
    vigente = _norm(_RX_ANOT.sub(" ", vigente))

    riscado = _norm("".join(risc_partes))
    riscado = _norm(_RX_ANOT.sub(" ", riscado))
    if _RX_RESTO_DE_VETO.fullmatch(_corpo_sem_rotulo(riscado)):
        riscado = ""  # "X -." / "X - (VETADO);": resto de veto (derrubado depois), sem conteúdo
    ancora = next((a.get("name") for a in p.iter("a") if a.get("name")), None)
    alinhamento = (p.get("align") or "").lower()
    estilo = (p.get("style") or "").replace(" ", "").lower()
    centralizado = alinhamento == "center" or "text-align:center" in estilo
    return _Bloco(vigente, riscado, anotacoes, ancora, centralizado)


# ---------------------------------------------------------------------------------------------
# Rótulos


@dataclass(frozen=True)
class _Rotulo:
    tipo: TipoDispositivo
    token: str  # "art4", "par2", "parunico", "inc3", "ala", "it1"
    legivel: str  # "art. 4º", "§ 2º", "parágrafo único", "inciso III", "alínea a", "item 1"
    base: int  # número do artigo (para a sequência)
    sufixo: str


def _sufixo_token(s: str | None) -> str:
    return f"-{s.lower()}" if s else ""


def _rotulo(texto: str, permite_item: bool) -> _Rotulo | None:
    if m := _RX_ART.match(texto):
        n, s = int(m.group("n")), m.group("s") or ""
        ordinal = "º" if n < 10 else ""
        return _Rotulo(
            "artigo", f"art{n}{_sufixo_token(s)}", f"art. {n}{ordinal}{'-' + s if s else ''}", n, s
        )
    if _RX_PAR_UNICO.match(texto):
        return _Rotulo("paragrafo", "parunico", "parágrafo único", 0, "")
    if m := _RX_PAR.match(texto):
        n, s = int(m.group("n")), m.group("s") or ""
        ordinal = "º" if n < 10 else ""
        return _Rotulo(
            "paragrafo", f"par{n}{_sufixo_token(s)}", f"§ {n}{ordinal}{'-' + s if s else ''}", 0, s
        )
    if m := _RX_INC.match(texto):
        r, s = m.group("n"), m.group("s") or ""
        return _Rotulo(
            "inciso",
            f"inc{_romano(r)}{_sufixo_token(s)}",
            f"inciso {r}{'-' + s if s else ''}",
            0,
            s,
        )
    if m := _RX_ALI.match(texto):
        a, s = m.group("n"), m.group("s") or ""
        return _Rotulo(
            "alinea", f"al{a}{_sufixo_token(s)}", f"alínea {a}{'-' + s if s else ''}", 0, s
        )
    if permite_item and (m := _RX_ITEM.match(texto)):
        n, s = int(m.group("n")), m.group("s") or ""
        return _Rotulo("item", f"it{n}{_sufixo_token(s)}", f"item {n}{'-' + s if s else ''}", 0, s)
    return None


_NIVEL = {"artigo": 0, "paragrafo": 1, "inciso": 2, "alinea": 3, "item": 4}


@dataclass
class _No:
    rot: _Rotulo
    chave: str
    caminho: str
    texto: str


class _Pilha:
    """Hierarquia corrente: artigo > (parágrafo) > inciso > alínea > item."""

    def __init__(self, prefixo_chave: str = "", prefixo_caminho: str = "") -> None:
        self.nos: list[_No] = []
        self.prefixo_chave = prefixo_chave
        self.prefixo_caminho = prefixo_caminho

    def copia(self) -> _Pilha:
        p = _Pilha(self.prefixo_chave, self.prefixo_caminho)
        p.nos = list(self.nos)
        return p

    def empilhar(self, rot: _Rotulo, texto: str) -> _No:
        nivel = _NIVEL[rot.tipo]
        if rot.tipo == "artigo":
            self.nos = []
        elif rot.tipo == "paragrafo":
            self.nos = [n for n in self.nos if n.rot.tipo == "artigo"]
        elif rot.tipo == "inciso":
            self.nos = [n for n in self.nos if n.rot.tipo in ("artigo", "paragrafo")]
        else:  # alínea/item: corta tudo do mesmo nível para baixo
            self.nos = [n for n in self.nos if _NIVEL[n.rot.tipo] < nivel]
        pai_chave = self.nos[-1].chave if self.nos else self.prefixo_chave
        pai_caminho = self.nos[-1].caminho if self.nos else self.prefixo_caminho
        chave = f"{pai_chave}.{rot.token}" if pai_chave else rot.token
        caminho = f"{pai_caminho} > {rot.legivel}" if pai_caminho else rot.legivel
        no = _No(rot, chave, caminho, texto)
        self.nos.append(no)
        return no

    def contexto(self, excluindo_ultimo: bool = True) -> str | None:
        nos = self.nos[:-1] if excluindo_ultimo else self.nos
        partes = [n.texto[:400] for n in nos if n.texto]
        return " › ".join(partes) or None

    @property
    def tem_alinea_ou_inciso(self) -> bool:
        return any(n.rot.tipo in ("inciso", "alinea") for n in self.nos)


# ---------------------------------------------------------------------------------------------
# Parser


def pares_titulo_codigos(linhas: list[tuple[str, bool]]) -> list[tuple[str, bool]] | None:
    """Tabela de UMA coluna que alterna categoria e códigos (LC 214, Anexo XVII: "Veículos" /
    "87.03; 8704.21…"). Junta cada categoria com a linha de códigos seguinte: "Veículos: 87.03; …".
    Devolve None se a tabela não tem esse formato (aí a 1ª linha é o cabeçalho, como antes)."""
    if len(linhas) < 2 or any(" | " in t for t, _ in linhas):
        return None
    if re.match(r"^\d", linhas[0][0]) or not any(re.match(r"^\d", t) for t, _ in linhas[1:]):
        return None
    pares: list[tuple[str, bool]] = []
    titulo: tuple[str, bool] | None = None
    for t, riscada in linhas:
        if re.match(r"^\d", t):
            if titulo is not None:
                pares.append((f"{titulo[0]}: {t}", titulo[1] and riscada))
                titulo = None
            else:
                pares.append((t, riscada))
        else:
            if titulo is not None:
                pares.append(titulo)
            titulo = (t, riscada)
    if titulo is not None:
        pares.append(titulo)
    return pares


class _Parser:
    def __init__(self) -> None:
        self.dispositivos: dict[str, Dispositivo] = {}
        self.avisos: list[str] = []
        self.ordem = 0
        self.pilha = _Pilha()
        self.estrutura: dict[str, str] = {}
        self.titulo_pendente: str | None = None
        self.ultimo_art: tuple[int, str] = (0, "")
        # citação
        self.citando = False
        self.pilha_cit: _Pilha | None = None
        self.norma_citada: str | None = None
        self.cit_fechada = False  # último parágrafo citado fechou aspas / (NR)
        # riscados aguardando a redação atual
        self.pendentes: list[tuple[str, str, _Rotulo, str]] = []  # (chave, caminho, rot, texto)
        self.pilha_risc: _Pilha | None = None
        # anexos / fim
        self.encerrado = False
        self.anexo: tuple[str, str] | None = None  # (token, nome)
        # Anexo que reproduz anexos de outra norma (ex.: Anexo XVIII da LC 214 -> anexos da LC 123)
        self.anexo_container: tuple[str, str, str] | None = None  # (token, nome, norma)
        self.anexos_vistos: set[str] = set()
        self.anexo_anotacoes: list[Anotacao] = []
        self.aguarda_aninhado = False
        self.anexo_revogado = False
        self.anexo_cont = 0
        self.tabela_cont = 0

    # ---- emissão ----
    def _emitir(self, d: Dispositivo) -> Dispositivo:
        if d.chave in self.dispositivos:
            existente = self.dispositivos[d.chave]
            if not existente.texto and (existente.redacoes_anteriores or existente.revogado):
                # Um riscado sem par (ou um revogado) já virou dispositivo e agora chegou outra
                # linha do mesmo dispositivo (redação atual ou o "§ 5º (Revogado)" do Planalto).
                anteriores = existente.redacoes_anteriores + d.redacoes_anteriores
                d.redacoes_anteriores = list(dict.fromkeys(anteriores))
                d.anotacoes = existente.anotacoes + [
                    a for a in d.anotacoes if a not in existente.anotacoes
                ]
                d.ordem = existente.ordem
                self.dispositivos[d.chave] = d
                return d
            n = 2
            while f"{d.chave}~{n}" in self.dispositivos:
                n += 1
            self.avisos.append(f"chave duplicada {d.chave!r}: emitida como {d.chave}~{n}")
            d.chave = f"{d.chave}~{n}"
        self.ordem += 1
        d.ordem = self.ordem
        self.dispositivos[d.chave] = d
        return d

    def _descarregar_pendentes(self, exceto_chave: str | None = None) -> list[str]:
        """Riscados sem redação atual correspondente viram dispositivos revogados."""
        casados: list[str] = []
        restantes = []
        for chave, caminho, rot, texto in self.pendentes:
            if chave == exceto_chave:
                casados.append(texto)
            else:
                restantes.append((chave, caminho, rot, texto))
        for chave, caminho, rot, texto in restantes:
            self._emitir(
                Dispositivo(
                    chave=chave,
                    caminho=caminho,
                    tipo=rot.tipo,
                    ordem=0,
                    rotulo=rot.legivel,
                    texto="",
                    redacoes_anteriores=[texto],
                    revogado=True,
                    estrutura=dict(self.estrutura),
                )
            )
        self.pendentes = []
        self.pilha_risc = None
        return casados

    # ---- estrutura (títulos) ----
    def _titulo(self, texto: str) -> bool:
        m = _RX_TITULO.match(texto)
        if not m:
            return False
        nivel = _sem_acento(m.group("nivel")).lower()
        ordem = ["livro", "parte", "titulo", "capitulo", "secao", "subsecao"]
        idx = ordem.index(nivel)
        self.estrutura = {k: v for k, v in self.estrutura.items() if ordem.index(k) < idx}
        self.estrutura[nivel] = texto
        self.titulo_pendente = nivel
        return True

    # ---- blocos ----
    def tabela(self, tab: HtmlElement) -> None:
        if not self.anexo:
            return
        self.tabela_cont += 1
        linhas: list[tuple[str, bool]] = []  # (texto, inteiramente riscada)
        for tr in tab.iter("tr"):
            celulas = list(tr.iter("td", "th"))
            texto = _norm(" | ".join(_texto_el(td) for td in celulas))
            if not texto.strip(" |"):
                continue
            segs = [(t, r) for c in celulas for t, r, _ in _segmentos(c) if t.strip()]
            linhas.append((texto, bool(segs) and all(r for _, r in segs)))
        if not linhas:
            return
        tok, nome = self.anexo
        pares = pares_titulo_codigos(linhas)
        if pares is not None:
            # tabela de 1 coluna "categoria / códigos" (LC 214, Anexo XVII): sem linha de cabeçalho
            cabecalho, corpo = None, pares
        else:
            cabecalho, corpo = linhas[0][0], linhas[1:]
        for i, (linha, riscada) in enumerate(corpo, start=1):
            revogada = riscada or self.anexo_revogado
            self._emitir(
                Dispositivo(
                    chave=f"{tok}.t{self.tabela_cont}.l{i}",
                    caminho=f"{nome} > tabela {self.tabela_cont} > linha {i}",
                    tipo="tabela_linha",
                    ordem=0,
                    rotulo=f"linha {i}",
                    texto="" if revogada else linha,
                    contexto=f"{nome} › {cabecalho}" if cabecalho else nome,
                    anotacoes=list(self.anexo_anotacoes),
                    redacoes_anteriores=[linha] if revogada else [],
                    revogado=revogada,
                    estrutura=dict(self.estrutura),
                )
            )

    def paragrafo(self, p: HtmlElement) -> None:
        b = _ler_bloco(p)
        texto = b.vigente
        if self.anexo and not texto and b.anotacoes and not _RX_ANEXO.match(b.riscado):
            # "(Vigência: 1º/1/2027 a 31/12/2028)" vale para as tabelas seguintes do anexo, até a
            # próxima anotação de vigência (cada período tem a sua tabela).
            if any(a.tipo == "vigencia" for a in b.anotacoes):
                self.anexo_anotacoes = [a for a in self.anexo_anotacoes if a.tipo != "vigencia"]
            self.anexo_anotacoes.extend(b.anotacoes)
            return
        if not texto and not b.riscado:
            return

        # ---- anexos (depois da assinatura) ----
        # Um "ANEXO" dentro de citação aberta é anexo da norma citada (ex.: LC 227 reescrevendo
        # anexos da LC 214), não início dos anexos da própria norma.
        anexo_citado = self.citando and not self.cit_fechada
        m = _RX_ANEXO.match(texto) or (None if texto else _RX_ANEXO.match(b.riscado))
        if m and not anexo_citado:
            self.anexo_revogado = not texto  # "ANEXO XIV" riscado + "(Revogado pela LC 227…)"
            self._descarregar_pendentes()
            self.citando = False
            self.encerrado = True
            num = m.group("n")
            tok_num = str(_romano(num)) if num[0] in "IVXLCDM" else "u"
            if self.anexo_container and self.aguarda_aninhado:
                # a referência "(Lei Complementar nº 123…)" vale só para o próximo ANEXO
                self.aguarda_aninhado = False
                ctok, cnome, cnorma = self.anexo_container
                slug = re.sub(r"[^a-z0-9]+", "", _sem_acento(cnorma).lower().split("/")[0])
                tok, nome = (
                    f"{ctok}.{slug}-anexo{tok_num}",
                    f"{cnome} > {cnorma} {texto or b.riscado}",
                )
            else:
                self.anexo_container = None
                tok, nome = f"anexo{tok_num}", texto or b.riscado
            if tok in self.anexos_vistos:
                k = 2
                while f"{tok}~{k}" in self.anexos_vistos:
                    k += 1
                self.avisos.append(f"anexo repetido {tok!r}: emitido como {tok}~{k}")
                tok = f"{tok}~{k}"
            self.anexos_vistos.add(tok)
            self.anexo = (tok, nome)
            self.anexo_anotacoes = list(b.anotacoes)
            self.anexo_cont = 0
            self.tabela_cont = 0
            self.titulo_pendente = "anexo"
            return
        if self.anexo:
            if self.titulo_pendente == "anexo" and _RX_REF_NORMA_ANEXO.match(texto):
                mn = _RX_NORMA.search(texto)
                tok, nome = self.anexo
                self.anexo_container = (tok, nome, _abrev_norma(mn) if mn else texto.strip("() "))
                self.aguarda_aninhado = True
                return
            nome_linha = texto or (b.riscado if self.anexo_revogado else "")
            if self.titulo_pendente == "anexo" and b.centralizado and nome_linha:
                tok, nome = self.anexo
                self.anexo = (
                    tok,
                    f"{nome} – {nome_linha}" if " – " not in nome else f"{nome} {nome_linha}",
                )
                return
            self.titulo_pendente = None
            if texto:
                self.anexo_cont += 1
                tok, nome = self.anexo
                self._emitir(
                    Dispositivo(
                        chave=f"{tok}.p{self.anexo_cont}",
                        caminho=f"{nome} > parágrafo {self.anexo_cont}",
                        tipo="anexo",
                        ordem=0,
                        rotulo=f"parágrafo {self.anexo_cont}",
                        texto=texto,
                        contexto=nome,
                        anotacoes=b.anotacoes + self.anexo_anotacoes,
                        redacoes_anteriores=[b.riscado] if b.riscado else [],
                        estrutura=dict(self.estrutura),
                    )
                )
            return
        if self.encerrado:
            return
        if texto.startswith("Brasília,"):
            self._descarregar_pendentes()
            self.citando = False
            self.encerrado = True
            return

        # ---- títulos e seus nomes ----
        if not b.riscado and _RX_TITULO.match(texto):
            if self.citando and not self.cit_fechada:
                return  # título da norma citada ("“PARTE QUINTA / TÍTULO ÚNICO…"), não da própria
            self.citando = False
            self._titulo(texto)
            return
        if self.titulo_pendente and b.centralizado and texto and not _rotulo(texto, False):
            nivel = self.titulo_pendente
            self.estrutura[nivel] = f"{self.estrutura[nivel]} – {texto}"
            self.titulo_pendente = None
            return
        self.titulo_pendente = None

        # ---- só riscado: guarda até a redação atual aparecer ----
        texto_rotulo = texto or b.riscado
        so_riscado = not texto and bool(b.riscado)
        revogado_explicito = any(a.tipo == "revogado" for a in b.anotacoes) or bool(
            re.match(r"^\S+(?:\s+\S+)?\s*\(\s*Revogad[oa]\s*\)", texto_rotulo)
        )
        if so_riscado and revogado_explicito:
            so_riscado = False  # riscado + "(Revogado…)": dispositivo revogado, não versão pendente

        if self._tratar_citacao(texto_rotulo, b, so_riscado):
            return

        rot = _rotulo(_strip_aspas(texto_rotulo), self.pilha.tem_alinea_ou_inciso)
        if rot is None:
            if texto and not so_riscado:
                self._continuacao(texto)
            return

        if rot.tipo == "artigo":
            self._descarregar_pendentes()
            if (rot.base, rot.sufixo) < self.ultimo_art and not so_riscado:
                self.avisos.append(
                    f"artigo fora de ordem: {rot.legivel} após art. {self.ultimo_art[0]}"
                )
            if not so_riscado:
                if self.ultimo_art[0] and rot.base > self.ultimo_art[0] + 3:
                    self.avisos.append(
                        f"salto de numeração: {rot.legivel} após art. {self.ultimo_art[0]}"
                    )
                self.ultimo_art = max(self.ultimo_art, (rot.base, rot.sufixo))

        if so_riscado:
            if self.pilha_risc is None:
                self.pilha_risc = self.pilha.copia()
            no = self.pilha_risc.empilhar(rot, b.riscado)
            self.pendentes.append((no.chave, no.caminho, rot, b.riscado))
            return

        no = self.pilha.empilhar(rot, texto)
        anteriores = self._descarregar_pendentes(exceto_chave=no.chave)
        revogado = revogado_explicito and (not texto or _so_rotulo(texto, rot))
        if b.riscado and (texto or revogado):
            anteriores.append(b.riscado)  # riscado parcial no mesmo parágrafo
        disp = self._emitir(
            Dispositivo(
                chave=no.chave,
                caminho=no.caminho,
                tipo=rot.tipo,
                ordem=0,
                rotulo=rot.legivel,
                texto="" if revogado else texto,
                contexto=self.pilha.contexto(),
                ancora=b.ancora,
                anotacoes=list(b.anotacoes),
                redacoes_anteriores=anteriores,
                revogado=revogado,
                estrutura=dict(self.estrutura),
            )
        )
        if _abre_citacao(texto):
            self.citando = True
            self.cit_fechada = False
            self.pilha_cit = _Pilha(f"{disp.chave}.cit", f"{disp.caminho} > texto citado")
            self.norma_citada = _norma_alterada(texto)

    def _continuacao(self, texto: str) -> None:
        """Parágrafo sem rótulo dentro de um dispositivo (raro): anexa ao último emitido."""
        if not self.dispositivos:
            return  # preâmbulo / ementa
        ultimo = next(reversed(self.dispositivos.values()))
        if (
            ultimo.tipo in ("artigo", "paragrafo", "inciso", "alinea", "item")
            and not ultimo.revogado
        ):
            ultimo.texto = f"{ultimo.texto} {texto}".strip()

    def _tratar_citacao(self, texto: str, b: _Bloco, so_riscado: bool) -> bool:
        """Retorna True se o bloco pertence a um texto citado (e já foi tratado)."""
        limpo = _strip_aspas(texto)
        rot_art = _RX_ART.match(limpo)
        if self.citando:
            # Sai da citação no próximo artigo da própria norma (numeração sequencial).
            if rot_art and texto[:1] not in _ASPAS_ABRE:
                n = int(rot_art.group("n"))
                s = rot_art.group("s") or ""
                base, suf = self.ultimo_art
                if base < n <= base + 3 or (n == base and s > suf):
                    self.citando = False
                    self.pilha_cit = None
                    return False
            self.cit_fechada = bool(_RX_FECHA_CITACAO.search(texto))
            if self.pilha_cit is None:  # invariante: citando => pilha_cit
                self.pilha_cit = _Pilha("cit", "texto citado")
            rot = _rotulo(limpo, True)
            if so_riscado or _SO_RETICENCIAS.match(_corpo_sem_rotulo(limpo)):
                # reticências ("I - ......"): mantém a hierarquia do texto citado, sem emitir
                if rot:
                    self.pilha_cit.empilhar(rot, "")
                return True
            corpo = _limpa_fim_citacao(limpo)
            if rot is None:
                if self.pilha_cit.nos and corpo:
                    ultimo_no = self.pilha_cit.nos[-1]
                    d = self.dispositivos.get(ultimo_no.chave)
                    if d is not None:
                        d.texto = f"{d.texto} {corpo}".strip()
                return True
            no = self.pilha_cit.empilhar(rot, corpo)
            self._emitir(
                Dispositivo(
                    chave=no.chave,
                    caminho=no.caminho,
                    tipo=rot.tipo,
                    ordem=0,
                    rotulo=rot.legivel,
                    texto=corpo,
                    contexto=self.pilha_cit.contexto(),
                    ancora=b.ancora,
                    anotacoes=b.anotacoes,
                    citado_de=self.norma_citada,
                    estrutura=dict(self.estrutura),
                )
            )
            return True
        # Fora da citação: aspas no início sem gatilho anterior = citação cujo início não vimos.
        if texto[:1] in _ASPAS_ABRE and self.pilha.nos:
            art = self.pilha.nos[0]
            self.citando = True
            self.cit_fechada = False
            self.pilha_cit = _Pilha(f"{art.chave}.cit", f"{art.caminho} > texto citado")
            self.norma_citada = None
            self.avisos.append(f"texto citado sem gatilho em {art.caminho}")
            return self._tratar_citacao(texto, b, so_riscado)
        return False

    def resultado(self) -> tuple[list[Dispositivo], list[str]]:
        self._descarregar_pendentes()
        return sorted(self.dispositivos.values(), key=lambda d: d.ordem), self.avisos


def _strip_aspas(t: str) -> str:
    return t.lstrip(_ASPAS_ABRE + " ")


def _limpa_fim_citacao(t: str) -> str:
    t = re.sub(r"\s*[" + _ASPAS_FECHA + r"]\s*(?:\((?:NR|AC)\))?\s*$", "", t)
    return re.sub(r"\s*\((?:NR|AC)\)\s*$", "", t).strip()


def _corpo_sem_rotulo(texto: str) -> str:
    """Texto depois do rótulo ("§ 2º Fulano" -> "Fulano"). Sem rótulo: o próprio texto."""
    for rx in (_RX_ART, _RX_PAR_UNICO, _RX_PAR, _RX_INC, _RX_ALI, _RX_ITEM):
        if m := rx.match(texto):
            return texto[m.end() :]
    return texto


def _so_rotulo(texto: str, rot: _Rotulo) -> bool:
    return not _corpo_sem_rotulo(_RX_ANOT.sub("", texto)).strip(" .;:–-")


def _abre_citacao(texto: str) -> bool:
    t = re.sub(r"\s*(?:Produ[çc][ãa]o de efeitos|Vig[êe]ncia)\s*$", "", texto.rstrip())
    return t.endswith(":") and bool(_RX_ABRE_CITACAO.search(t))


def _norma_alterada(texto: str) -> str | None:
    if m := _RX_NORMA.search(texto):
        return _abrev_norma(m)
    if m := _RX_NORMA_ALTERADA.match(texto):
        nome = _sem_acento(m.group("nome")).lower()
        if "constituicao federal" in nome:
            return "CF"
        if "disposicoes constitucionais transitorias" in nome:
            return "ADCT"
        return _norm(m.group("nome"))[:120]
    return None


def _cabecalho(textos: list[str]) -> tuple[str | None, str | None, date | None, str | None]:
    tipo = numero = None
    data: date | None = None
    ementa = None
    for i, t in enumerate(textos):
        if m := _RX_CABECALHO.match(t):
            tipo = {
                "lei complementar": "lc",
                "emenda constitucional": "ec",
                "lei": "lei",
                "decreto": "decreto",
            }[_sem_acento(m.group("tipo")).lower()]
            numero = m.group("num")
            mes = _MESES.get(_sem_acento(m.group("m")).upper())
            if mes:
                data = date(int(m.group("a")), mes, int(m.group("d")))
            for t2 in textos[i + 1 : i + 15]:
                # A ementa é a frase descritiva logo após o cabeçalho; títulos (LIVRO, TÍTULO e seus
                # nomes em CAIXA ALTA) e o preâmbulo não contam.
                if t2.startswith(("O PRESIDENTE", "As Mesas", "Art.")) or _RX_TITULO.match(t2):
                    break
                if (
                    len(t2) > 15
                    and t2 != t2.upper()
                    and not re.match(r"^(Mensagem|Produ|Texto compilado|\(|Vide)", t2)
                ):
                    ementa = (
                        re.sub(r"^.*?\)\s*(?=[A-ZÁÉ][a-zá-ú])", "", t2)
                        if t2.startswith("Mensagem")
                        else t2
                    )
                    break
            break
    return tipo, numero, data, ementa


def _texto_el(el: object) -> str:
    itertext = getattr(el, "itertext", None)
    return _norm("".join(str(t) for t in itertext())) if itertext else ""


def parse_planalto(conteudo: bytes) -> NormaParseada:
    """Interpreta uma página de norma do Planalto (bytes crus, qualquer encoding usado por lá)."""
    doc = lxml.html.fromstring(_decodificar(conteudo))
    parser = _Parser()
    textos_iniciais: list[str] = []
    for el in doc.iter("p", "table"):
        if el.tag == "p":
            if any(a.tag == "table" for a in el.iterancestors()):
                continue  # parágrafos de tabela são lidos pela tabela
            if len(textos_iniciais) < 40:
                textos_iniciais.append(_texto_el(el))
            parser.paragrafo(el)
        else:
            if any(a.tag == "table" for a in el.iterancestors()):
                continue
            if len(textos_iniciais) < 40 and not parser.dispositivos:
                textos_iniciais.extend(_texto_el(td) for td in el.iter("td"))
            parser.tabela(el)
    dispositivos, avisos = parser.resultado()
    tipo, numero, data, ementa = _cabecalho(textos_iniciais)
    # a 1ª ocorrência é a publicação original (as seguintes são republicações / partes vetadas)
    dou = _RX_DOU.search(_norm(_texto_el(doc)))
    publicacao = date(int(dou["a"]), int(dou["m"]), int(dou["d"])) if dou else None
    return NormaParseada(tipo, numero, data, ementa, dispositivos, avisos, publicacao)
