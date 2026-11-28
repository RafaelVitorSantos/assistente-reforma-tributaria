"""Extrator de Notas Técnicas (PDF do Portal NF-e): regras de validação.

Decisões (docs/fontes-oficiais.md, ADR 0006):
- O texto REMOVIDO numa versão aparece em vermelho e riscado: um retângulo fino preenchido de
  vermelho (0.933, 0, 0) atravessa os caracteres na altura do meio. Esses caracteres (e o próprio
  traço) são descartados ANTES de extrair as tabelas. Lido como texto normal, a regra misturaria a
  data antiga com a nova (ex.: "anterior a 2026 2027").
- As bordas de tabela são pretas e ficam fora da faixa do meio do caractere, então não são
  confundidas com risco.
- Uma regra pode continuar na página seguinte numa linha sem código: a linha é anexada à regra
  corrente. Notas que o detector separa em tabela de uma coluna vão para a regra corrente.
- Colunas são mapeadas pelo cabeçalho (linhas verticais extras criam colunas vazias).
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from typing import Any

import pdfplumber

_RX_CODIGO = re.compile(
    r"^[0-9A-Z]{1,4}\d{0,3}[a-z]?-\d{2,3}$"
)  # UB12-10, VC02-50, 3BA02-50, B25d-10
_CABECALHO = ["campo", "modelo", "regra de validação", "aplic.", "msg", "descrição erro"]
_RX_TITULO = re.compile(
    r"Nota\s+T[ée]cnica\s+(\d{4}\.\d{3})(?:\s*-\s*[A-Z]+)?\s*[-–]\s*Vers[ãa]o\s+(\d+\.\d+\w?)", re.I
)


@dataclass
class RegraNT:
    codigo: str
    modelos: tuple[int, ...]
    texto: str
    aplicacao: str  # "Obrig." | "Facult." | ...
    msg: str  # código de rejeição/alerta (cStat)
    descricao_erro: str
    pagina_inicio: int
    pagina_fim: int

    @property
    def efeito(self) -> str | None:
        d = self.descricao_erro.lower()
        return "rejeicao" if d.startswith("rejei") else "alerta" if d.startswith("alerta") else None


@dataclass
class NTParseada:
    numero: str | None  # "2025.002"
    versao: str | None  # "1.53"
    regras: list[RegraNT]
    avisos: list[str] = field(default_factory=list)

    def por_codigo(self) -> dict[str, RegraNT]:
        return {r.codigo: r for r in self.regras}


# ---------------------------------------------------------------------------------------------
# texto riscado


def _vermelho(cor: Any) -> bool:
    if not isinstance(cor, (tuple, list)) or len(cor) != 3:
        return False
    r, g, b = (float(x) for x in cor)
    return r > 0.8 and g < 0.2 and b < 0.2


def _riscos(pagina: Any) -> list[dict[str, Any]]:
    return [
        o
        for o in [*pagina.rects, *pagina.lines]
        if abs(o["bottom"] - o["top"]) < 1.5
        and (_vermelho(o.get("non_stroking_color")) or _vermelho(o.get("stroking_color")))
    ]


def _riscado(ch: dict[str, Any], riscos: list[dict[str, Any]]) -> bool:
    meio = (ch["top"] + ch["bottom"]) / 2
    altura = ch["bottom"] - ch["top"]
    return any(
        r["x0"] <= ch["x1"]
        and r["x1"] >= ch["x0"]
        and abs((r["top"] + r["bottom"]) / 2 - meio) <= 0.35 * altura
        for r in riscos
    )


def pagina_sem_riscado(pagina: Any) -> Any:
    """Página sem os caracteres riscados (texto removido nesta versão) e sem os traços de risco."""
    riscos = _riscos(pagina)
    if not riscos:
        return pagina
    ids = {id(r) for r in riscos}

    def manter(o: dict[str, Any]) -> bool:
        if o.get("object_type") == "char":
            return not _riscado(o, riscos)
        return id(o) not in ids

    return pagina.filter(manter)


# ---------------------------------------------------------------------------------------------
# tabelas de regras


def _limpa(c: str | None) -> str:
    return re.sub(r"\s+", " ", (c or "").replace("\n", " ")).strip()


def _junta(a: str, b: str) -> str:
    return f"{a} {b}".strip() if b else a


def _mapa_por_cabecalho(linha: list[str]) -> list[tuple[int, int]] | None:
    """Colunas reais a partir do cabeçalho: cada coluna vai do seu título até antes do próximo.

    Linhas verticais extras no PDF criam colunas vazias (a v1.52 sai com 10 colunas em vez de 6).
    """
    rotulos = [x.lower() for x in linha]
    try:
        inicios = [rotulos.index(r) for r in _CABECALHO]
    except ValueError:
        return None
    if inicios != sorted(inicios):
        return None
    fins = [*inicios[1:], len(linha)]
    return list(zip(inicios, fins, strict=True))


def _aplicar_mapa(linha: list[str], mapa: list[tuple[int, int]]) -> list[str]:
    return [" ".join(x for x in linha[a:b] if x).strip() for a, b in mapa]


def _sem_colunas_vazias(tabela: list[list[str]]) -> list[list[str]]:
    largura = max(len(linha) for linha in tabela)
    cheias = [i for i in range(largura) if any(i < len(linha) and linha[i] for linha in tabela)]
    return [[linha[i] if i < len(linha) else "" for i in cheias] for linha in tabela]


@dataclass(frozen=True)
class DataNT:
    """Data como a NT escreve: dia ("16/11/2026"), mês ("01/2026") ou "implementação futura"."""

    valor: str  # texto original
    inicio: str | None  # AAAA-MM-DD (1º dia do período quando a precisão é mês/ano)
    precisao: str | None  # "dia" | "mes" | "ano" | None (futura)
    ate: bool = False  # "Até 26/10/2026": prazo limite (homologação)

    @property
    def futura(self) -> bool:
        return self.inicio is None


@dataclass
class LinhaCronograma:
    versao: str
    descricao: str
    regras: list[str]
    teste: list[DataNT]
    producao: list[DataNT]
    producao_riscada: list[str]  # datas de produção removidas (vermelho riscado) nesta versão
    pagina: int


_RX_DATA = re.compile(
    r"(?P<dia>\d{2})/(?P<mes>\d{2})/(?P<ano>\d{4})|(?P<mes2>\d{2})/(?P<ano2>\d{4})"
)
_RX_VERSAO = re.compile(r"^\d\.\d{2}[a-z]?\**$")
_RX_COD_REGRA = re.compile(r"\b[0-9A-Z]{1,4}\d{0,3}[a-z]?-\d{2,3}\b")


def _datas(tokens: list[str]) -> list[DataNT]:
    out: list[DataNT] = []
    texto = " ".join(tokens)
    if re.search(r"implementa[çc][ãa]o\s+futura", texto, re.I):
        out.append(DataNT("Implementação futura", None, None))
    ate = False
    for t in tokens:
        if t.lower() in ("até", "ate"):
            ate = True
            continue
        if m := _RX_DATA.fullmatch(t.strip("*.,;")):
            if m["dia"]:
                out.append(DataNT(t, f"{m['ano']}-{m['mes']}-{m['dia']}", "dia", ate))
            else:
                out.append(DataNT(t, f"{m['ano2']}-{m['mes2']}-01", "mes", ate))
            ate = False
    return out


def extrair_cronograma(conteudo: bytes) -> list[LinhaCronograma]:
    """Tabela "Histórico de Alterações / Cronograma" lida pela GEOMETRIA da página.

    A extração em tabela falha aqui (células mescladas, 9 a 24 colunas). Colunas vêm do
    cabeçalho (Versão | Histórico | Teste | Produção); as faixas de linha, das réguas horizontais
    pretas. Datas riscadas em vermelho na coluna Produção ficam em `producao_riscada`.
    """
    linhas: list[LinhaCronograma] = []
    col: dict[str, float] | None = None
    versao_atual = ""
    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        for n, pagina in enumerate(pdf.pages[:15], start=1):
            limpa = pagina_sem_riscado(pagina)
            palavras = limpa.extract_words()
            originais = pagina.extract_words()
            y_ini, y_fim = 0.0, float(pagina.height)
            fim_tab = next((w for w in palavras if w["text"] == "Detalhamento"), None)
            if col is None:
                teste = next((w for w in palavras if w["text"] == "Teste"), None)
                prod = next(
                    (
                        w
                        for w in palavras
                        if w["text"] == "Produção" and teste and abs(w["top"] - teste["top"]) < 3
                    ),
                    None,
                )
                if not (teste and prod):
                    continue
                # "Até" fica logo à esquerda da data de teste: fronteira um pouco antes do título
                col = {"desc": teste["x0"] - 22, "prod": (teste["x1"] + prod["x0"]) / 2}
                y_ini = prod["bottom"] + 2
                inicio_tabela = True
            else:
                inicio_tabela = False
                # continuação: a tabela só segue se a página tiver rótulo de versão à esquerda
                if not any(w["x0"] < 115 and _RX_VERSAO.match(w["text"]) for w in palavras):
                    break
            if fim_tab is not None:
                y_fim = fim_tab["top"] - 2
            reguas = sorted(
                {
                    round(o["top"], 1)
                    for o in [*limpa.lines, *limpa.rects]
                    if abs(o["bottom"] - o["top"]) < 1.5
                    and o["x0"] < 140
                    and o["x1"] > col["desc"] - 20
                    and y_ini <= o["top"] <= y_fim
                }
            )
            if not inicio_tabela and reguas:
                reguas, y_ini = (
                    reguas[1:],
                    reguas[0],
                )  # pula o cabeçalho da página (acima da 1ª régua)
            faixas = list(zip([y_ini, *reguas], [*reguas, y_fim], strict=True))
            for topo, base in faixas:
                ws = [w for w in palavras if topo <= (w["top"] + w["bottom"]) / 2 < base]
                if not ws:
                    continue
                rot = [w for w in ws if w["x0"] < 115 and _RX_VERSAO.match(w["text"])]
                if rot:
                    versao_atual = rot[0]["text"].rstrip("*")
                if not versao_atual:
                    continue
                desc_ws = sorted(
                    (
                        w
                        for w in ws
                        if (115 <= w["x0"] < col["desc"] and w["text"].lower() not in ("até", "de"))
                        or (115 <= w["x0"] < col["desc"] - 30)
                    ),
                    key=lambda w: (round(w["top"]), w["x0"]),
                )
                descricao = " ".join(w["text"] for w in desc_ws)
                descricao_regras = re.sub(
                    r"([0-9A-Z]{2,}\d+[a-z]?-)\s+(\d{2,3})\b", r"\1\2", descricao
                )
                teste_t = [
                    w["text"]
                    for w in sorted(ws, key=lambda w: w["x0"])
                    if col["desc"] <= w["x0"] < col["prod"]
                ]
                prod_t = [
                    w["text"] for w in sorted(ws, key=lambda w: w["x0"]) if w["x0"] >= col["prod"]
                ]
                riscadas = [
                    w["text"]
                    for w in originais
                    if w["x0"] >= col["prod"]
                    and topo <= (w["top"] + w["bottom"]) / 2 < base
                    and w["text"] not in prod_t
                    and _RX_DATA.fullmatch(w["text"].strip("*.,;"))
                ]
                if not descricao and not teste_t and not prod_t:
                    continue
                linhas.append(
                    LinhaCronograma(
                        versao_atual,
                        descricao,
                        sorted(set(_RX_COD_REGRA.findall(descricao_regras))),
                        _datas(teste_t),
                        _datas(prod_t),
                        riscadas,
                        n,
                    )
                )
            if fim_tab is not None:
                break
    return linhas


def extrair_regras(conteudo: bytes) -> NTParseada:
    regras: list[RegraNT] = []
    avisos: list[str] = []
    numero = versao = None
    atual: RegraNT | None = None
    vistos: set[str] = set()
    mapa: list[tuple[int, int]] | None = None  # colunas da última tabela de regras vista
    largura_mapa = 0
    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        for n, pagina in enumerate(pdf.pages, start=1):
            limpa = pagina_sem_riscado(pagina)
            if numero is None and n <= 3:
                m = _RX_TITULO.search(_limpa(limpa.extract_text() or ""))
                if m:
                    numero, versao = m.group(1), m.group(2)
            for bruta in limpa.extract_tables():
                if not bruta:
                    continue
                tabela = [[_limpa(x) for x in linha] for linha in bruta]
                largura = max(len(linha) for linha in tabela)
                if len(_sem_colunas_vazias(tabela)[0]) == 1:  # nota separada da célula da regra
                    if atual is not None:
                        nota = " ".join(x for linha in tabela for x in linha if x)
                        atual.texto = _junta(atual.texto, nota)
                        atual.pagina_fim = n
                    continue
                novo = _mapa_por_cabecalho(tabela[0])
                if novo is not None:
                    mapa, largura_mapa = novo, largura
                    linhas = [_aplicar_mapa(linha, mapa) for linha in tabela[1:]]
                elif mapa is not None and largura == largura_mapa:
                    linhas = [_aplicar_mapa(linha, mapa) for linha in tabela]  # continuação
                elif len((compacta := _sem_colunas_vazias(tabela))[0]) == 6:
                    linhas = compacta
                else:
                    atual = None  # outra tabela (leiaute, cronograma…): encerra a regra corrente
                    continue
                for c in linhas:
                    if len(c) != 6:
                        continue
                    if _RX_CODIGO.match(c[0]):
                        codigo = c[0]
                        if codigo in vistos:
                            k = 2
                            while f"{codigo}~{k}" in vistos:
                                k += 1
                            avisos.append(
                                f"regra repetida {codigo} (p. {n}): emitida como {codigo}~{k}"
                            )
                            codigo = f"{codigo}~{k}"
                        vistos.add(codigo)
                        atual = RegraNT(
                            codigo,
                            tuple(sorted({int(x) for x in re.findall(r"\d{2}", c[1])})),
                            c[2],
                            c[3],
                            c[4],
                            c[5],
                            n,
                            n,
                        )
                        regras.append(atual)
                    elif atual is not None and not c[0]:
                        # continuação (inclusive da página anterior)
                        atual.texto = _junta(atual.texto, c[2])
                        atual.aplicacao = atual.aplicacao or c[3]
                        atual.msg = atual.msg or c[4]
                        atual.descricao_erro = _junta(atual.descricao_erro, c[5])
                        atual.pagina_fim = n
    return NTParseada(numero, versao, regras, avisos)
