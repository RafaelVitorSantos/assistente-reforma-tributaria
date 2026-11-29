"""Parser de atos infralegais publicados em PDF (ex.: Atos Conjuntos RFB/CGIBS).

O texto vem do pdfplumber, linha a linha. Um dispositivo começa numa linha com rótulo (Art. 1º,
§ 1º, Parágrafo único, I -, a), 1.) e continua nas linhas seguintes até o próximo rótulo. Chaves no
mesmo esquema das leis: art1, art1.inc3, art1.inc3.ala, art1.inc17.alb.item1, art1.par1,
art1.par1.inc2.

Ato que altera outro por "nova redação" (… "(NR)"): o bloco entre aspas vira uma lista de
dispositivos da norma ALTERADA. Linha só de pontos = "mantido" (não substitui nada).
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

import pdfplumber

_ROMANOS = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}
RX_ART = re.compile(r"^[“\"]?Art\.\s*(\d+)\s*[ºo°]?\.?\s*(.*)$")
RX_PAR = re.compile(r"^§\s*(\d+)\s*[ºo°]?\s*(.*)$")
RX_PAR_UNICO = re.compile(r"^Parágrafo único\.?\s*(.*)$", re.I)
RX_INC = re.compile(r"^([IVXLC]+)\s+[-–]\s+(.*)$")
RX_ALI = re.compile(r"^([a-z])\)\s+(.*)$")
RX_ITEM = re.compile(r"^(\d+)\.\s+(.*)$")
RX_PONTOS = re.compile(r"^[.\s…]+$")
RX_TITULO = re.compile(r"^ATO CONJUNTO\s+(\S+)\s+N[ºo°]\s*(\d+),\s*DE\s+(.+?)$", re.I)


def romano(s: str) -> int:
    total = 0
    for i, c in enumerate(s):
        v = _ROMANOS[c]
        total += -v if i + 1 < len(s) and _ROMANOS[s[i + 1]] > v else v
    return total


@dataclass
class DispositivoAto:
    chave: str
    tipo: str  # artigo | paragrafo | inciso | alinea | item
    rotulo: str  # "Art. 1º", "§ 1º", "III", "a)", "1."
    texto: str  # com o rótulo, como no ato
    caminho: str  # "art. 1º > § 1º > inciso II"
    ordem: int
    mantido: bool = False  # bloco de alteração: só pontos (redação anterior mantida)


@dataclass
class AtoParseado:
    orgao: str | None
    numero: str | None
    data_extenso: str | None
    ementa: str
    dispositivos: list[DispositivoAto]
    # ato alterador: dispositivos da norma alterada (bloco entre aspas, chave da norma alterada)
    nova_redacao: list[DispositivoAto] = field(default_factory=list)
    texto_integral: str = ""


def texto_pdf(conteudo: bytes) -> str:
    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        return "\n".join(p.extract_text() or "" for p in pdf.pages)


class _Montador:
    def __init__(self) -> None:
        self.saida: list[DispositivoAto] = []
        self.art: str | None = None
        self.art_rot = ""
        self.par: str | None = None
        self.par_rot = ""
        self.inc: str | None = None
        self.inc_rot = ""
        self.ali: str | None = None
        self.ali_rot = ""
        self.atual: DispositivoAto | None = None

    def _novo(self, chave: str, tipo: str, rotulo: str, texto: str, caminho: str) -> None:
        mantido = bool(RX_PONTOS.match(texto)) or texto.strip() == ""
        self.atual = DispositivoAto(
            chave, tipo, rotulo, f"{rotulo} {texto}".strip(), caminho, len(self.saida), mantido
        )
        self.saida.append(self.atual)

    def linha(self, ln: str) -> None:
        if m := RX_ART.match(ln):
            n = m.group(1)
            self.art, self.art_rot = f"art{n}", f"art. {n}º"
            self.par = self.inc = self.ali = None
            self._novo(self.art, "artigo", f"Art. {n}º", m.group(2), self.art_rot)
        elif self.art and (RX_PAR.match(ln) or RX_PAR_UNICO.match(ln)):
            if m := RX_PAR.match(ln):
                n, resto, rot = m.group(1), m.group(2), f"§ {m.group(1)}º"
            else:
                resto = RX_PAR_UNICO.sub(r"", ln)
                n, rot = "unico", "Parágrafo único"
            self.par, self.par_rot = f"{self.art}.par{n}", rot
            self.inc = self.ali = None
            self._novo(self.par, "paragrafo", rot, resto, f"{self.art_rot} > {rot}")
        elif self.art and (m := RX_INC.match(ln)):
            base, cam = (
                (self.par, f"{self.art_rot} > {self.par_rot}")
                if self.par
                else (
                    self.art,
                    self.art_rot,
                )
            )
            self.inc = f"{base}.inc{romano(m.group(1))}"
            self.inc_rot = f"{cam} > inciso {m.group(1)}"
            self.ali = None
            self._novo(self.inc, "inciso", m.group(1) + " -", m.group(2), self.inc_rot)
        elif self.inc and (m := RX_ALI.match(ln)):
            self.ali = f"{self.inc}.al{m.group(1)}"
            self.ali_rot = f"{self.inc_rot} > alínea {m.group(1)}"
            self._novo(self.ali, "alinea", m.group(1) + ")", m.group(2), self.ali_rot)
        elif self.ali and (m := RX_ITEM.match(ln)):
            self._novo(
                f"{self.ali}.item{m.group(1)}",
                "item",
                m.group(1) + ".",
                m.group(2),
                f"{self.ali_rot} > item {m.group(1)}",
            )
        elif self.atual is not None:
            if RX_PONTOS.match(ln):
                return
            self.atual.texto = f"{self.atual.texto} {ln}".strip()
            self.atual.mantido = False


def parse_ato(texto: str) -> AtoParseado:
    linhas = [ln.strip() for ln in texto.splitlines() if ln.strip()]
    orgao = numero = data = None
    i = next((k for k, ln in enumerate(linhas) if RX_TITULO.match(ln)), -1)
    if i >= 0 and (m := RX_TITULO.match(linhas[i])):
        orgao, numero, data = m.group(1), m.group(2), m.group(3)
    # ementa: do título até a linha de autoridade (em maiúsculas, "O SECRETÁRIO…")
    ementa: list[str] = []
    j = i + 1
    while j < len(linhas) and not linhas[j].isupper() and not linhas[j].startswith("O "):
        ementa.append(linhas[j])
        j += 1
    principal, alterados = _Montador(), _Montador()
    no_bloco = False
    for ln in linhas[j:]:
        if ln.startswith("Assinatura digital"):
            break
        if not no_bloco and ln.startswith("“"):
            no_bloco = True
        if no_bloco:
            fim = "(NR)" in ln or ln.rstrip().endswith("”")
            limpo = re.sub(r"[”\"]\s*\(NR\)\s*$", "", ln).strip()
            if limpo:
                alterados.linha(limpo)
            if fim:
                no_bloco = False
            continue
        principal.linha(ln)
    # o bloco é citado dentro do art. 1º do alterador: anexa o texto ao artigo que o introduz
    if alterados.saida:
        art_alterador = next((d for d in principal.saida if "passa a vigorar" in d.texto), None)
        if art_alterador is not None:
            citado = " ".join(d.texto for d in alterados.saida if not d.mantido)
            art_alterador.texto = f"{art_alterador.texto} {citado}"
    return AtoParseado(
        orgao,
        numero,
        data,
        " ".join(ementa),
        principal.saida,
        [d for d in alterados.saida if not d.mantido],
        texto,
    )
