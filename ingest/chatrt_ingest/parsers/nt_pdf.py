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
# Variações entre NTs: "#" no lugar de "Campo", "Aplic" sem ponto, coluna "Efeito" (ignorada: o
# efeito sai da descrição do erro).
_SINONIMOS = {"campo": {"campo", "#"}, "aplic.": {"aplic.", "aplic"}}
_RX_TITULO = re.compile(
    r"Nota\s+T[ée]cnica\s+(\d{4}\.\d{3})(?:\s*-\s*[A-Z]+)?\s*[-–]?\s*Vers[ãa]o\s+(\d+\.\d+\w?)",
    re.I,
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
    # modelo que não veio da coluna Modelo ("derivada: descrição do evento …",
    # "derivada: regra base …")
    modelos_fonte: str = ""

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
    centro = (ch["x0"] + ch["x1"]) / 2  # pelo CENTRO: o risco de "55/" não pega o "6" vizinho
    return any(
        r["x0"] - 0.5 <= centro <= r["x1"] + 0.5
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
    rotulos = [x.lower().strip() for x in linha]
    inicios: list[int] = []
    for r in _CABECALHO:
        alvo = _SINONIMOS.get(r, {r})
        i = next((k for k, x in enumerate(rotulos) if x in alvo), None)
        if i is None:
            return None
        inicios.append(i)
    if inicios != sorted(inicios):
        return None
    # a 1ª coluna começa no índice 0: o código às vezes cai na coluna sem título à esquerda do "#"
    inicios[0] = 0
    fins = [*inicios[1:], len(linha)]
    efeito = next((k for k, x in enumerate(rotulos) if x == "efeito"), None)
    if efeito is not None:  # coluna "Efeito" entre "Msg" e "Descrição Erro": fica de fora
        fins[4] = min(fins[4], efeito)
    return list(zip(inicios, fins, strict=True))


def _limites_por_cabecalho(
    celulas: list[Any], rotulos: list[str]
) -> list[tuple[int | None, float]] | None:
    """Colunas pela GEOMETRIA: x inicial de cada rótulo do cabeçalho. Cabeçalhos com células
    mescladas deslocam o índice das colunas em relação às linhas de dados (NT 2026.002), mas não
    a posição x. Saída: (índice na lista de 6 colunas | None para "Efeito", x0)."""
    alvos = [_SINONIMOS.get(r, {r}) for r in _CABECALHO]
    out: list[tuple[int | None, float]] = []
    for cel, rot in zip(celulas, rotulos, strict=False):
        r = rot.lower().strip()
        if not cel or not r:
            continue
        k = next((i for i, a in enumerate(alvos) if r in a), None)
        if k is not None or r == "efeito":
            out.append((k, float(cel[0])))
    # "Modelo" é opcional: as tabelas de regras de EVENTO não têm a coluna (regra fica sem modelo e
    # as linhas de vigência ficam "incerta")
    achadas = sorted(k for k, _ in out if k is not None)
    if achadas not in (list(range(len(_CABECALHO))), [0, 2, 3, 4, 5]):
        return None
    return sorted(out, key=lambda x: x[1])


def _aplicar_limites(
    celulas: list[Any], linha: list[str], limites: list[tuple[int | None, float]]
) -> list[str]:
    saida: list[list[str]] = [[] for _ in _CABECALHO]
    for cel, txt in zip(celulas, linha, strict=False):
        if not cel or not txt:
            continue
        # Célula de uma coluna: vale o CENTRO. Célula que atravessa 2+ divisas (linha de seção
        # "*** Tributação Monofásica…", largura total): vale a borda ESQUERDA, que cai na coluna do
        # código, e a linha não vira texto da regra anterior.
        divisas = sum(1 for _k, x0 in limites[1:] if cel[0] + 6 < x0 < cel[2] - 6)
        ref = cel[0] + 6 if divisas >= 2 else (cel[0] + cel[2]) / 2
        coluna = limites[0][0]
        for k, x0 in limites:
            if ref >= x0:
                coluna = k
        if coluna is None or (coluna == 0 and txt in saida[0]):  # código repetido em 2 células
            continue
        if coluna in (3, 4) and txt in saida[coluna]:
            continue  # Aplic./Msg repetidos em subcélulas (NT 2026.002, BA20-30: "Obrig Obrig")
        saida[coluna].append(txt)
    out = [" ".join(x).strip() for x in saida]
    # cabeçalho sem a célula "Modelo" (NT 2026.007, 1P10-30): "1P10-30 55/65" na coluna do código
    if (m := re.match(r"^(\S+-\d{2,3})\s+(\d{2}(?:\s*[/-]\s*\d{2})*)$", out[0])) and not out[1]:
        out[0], out[1] = m.group(1), m.group(2)
    # Msg partida (". 924"): fica o número
    if (m := re.fullmatch(r"[.\s]*(\d{2,4})[.\s]*", out[4])) is not None:
        out[4] = m.group(1)
    return out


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
    excecoes: list[str] = field(default_factory=list)  # "(exceto RV NB01-30)"


_RX_DATA = re.compile(
    r"(?P<dia>\d{2})/(?P<mes>\d{2})/(?P<ano>\d{4})|(?P<mes2>\d{2})/(?P<ano2>\d{4})"
)
_RX_VERSAO = re.compile(r"^\d\.\d{2}[a-z]?\**$")
# Títulos em negrito: "8.4. Evento: Solicitação…" (2025.002), "4. Evento de Vinculação…" (2026.006)
_RX_SECAO_EVENTO = re.compile(r"^(\d+(?:\.\d+){0,2})\.?\s+Evento\b\s*:?\s*(.+)$")
_RX_SECAO_NUMERADA = re.compile(r"^(\d+(?:\.\d+){0,3})\.?\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ]")
_RX_MODELO_EVENTO = re.compile(r"^(?:[•\-–]\s*)?Modelo\s*:\s*(.+)$")
_RX_NUMERO_NT = re.compile(r"Nota\s+T[ée]cnica\s+(\d{4}\.\d{3})", re.I)
_RX_VERSAO_CAPA = re.compile(r"Vers[ãa]o\s+(\d+\.\d+[a-z]?)\b", re.I)
# "(exceto RV NB01-30)": regras fora do alcance da linha do cronograma
_RX_EXCETO = re.compile(
    r"\(?\s*exceto\s+(?:as\s+)?(?:RVs?|regras?(?:\s+de\s+valida[çc][ãa]o)?)?\s*([^)]*)\)?", re.I
)


def titulo_nt(texto: str) -> tuple[str | None, str | None]:
    """Número e versão da capa. Aceita tudo numa linha ("Nota Técnica 2025.002 - Versão 1.53") ou
    em linhas separadas ("Nota Técnica 2026.007" / "Emissão por…" /
    "Versão 1.11 – Outubro 2026")."""
    if m := _RX_TITULO.search(_limpa(texto)):
        return m.group(1), m.group(2)
    num, ver = _RX_NUMERO_NT.search(texto), _RX_VERSAO_CAPA.search(texto)
    if num and ver:
        return num.group(1), ver.group(1)
    return None, None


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
                if teste is None:  # NTs 2026.006/.008: "Implantação" sobre "Homologação"/"Produção"
                    teste = next(
                        (
                            w
                            for w in palavras
                            if w["text"] == "Homologação"
                            and any(
                                v["text"] == "Implantação"
                                and 0 < w["top"] - v["top"] < 18
                                and abs(v["x0"] - w["x0"]) < 15
                                for v in palavras
                            )
                        ),
                        None,
                    )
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
                excecoes = sorted(
                    {
                        c
                        for m in _RX_EXCETO.finditer(descricao_regras)
                        for c in _RX_COD_REGRA.findall(m.group(1))
                    }
                )
                descricao_regras = _RX_EXCETO.sub(" ", descricao_regras)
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
                        excecoes,
                    )
                )
            if fim_tab is not None:
                break
    return linhas


# Muda quando a extração muda: entra na chave do cache de parsing (pipeline_nt).
PARSER_VERSAO = "2026-11-29.2"


def extrair_regras(conteudo: bytes) -> NTParseada:
    """Regras de validação. Linhas de regra e notas são processadas na ORDEM VERTICAL da página:
    uma nota (tabela de uma coluna que o detector separou) só vai para a regra em cuja faixa está e
    só se estiver dentro da coluna "Regra de Validação". Notas de seção (largura total) não grudam
    na última regra."""
    regras: list[RegraNT] = []
    avisos: list[str] = []
    numero = versao = None
    atual: RegraNT | None = None
    vistos: set[str] = set()
    mapa: list[tuple[int, int]] | None = None  # colunas da última tabela de regras vista
    largura_mapa = 0
    col_regra: tuple[float, float] | None = None  # faixa x da coluna "Regra de Validação"
    limites: list[tuple[int | None, float]] | None = None  # (coluna de saída, x inicial do rótulo)
    recortadas: set[str] = set()  # regras cuja célula partida foi lida por recorte
    # seção de evento corrente ("8.4. Evento: …") e o modelo declarado ("Modelo: NF-e modelo 55")
    evento: tuple[str, tuple[int, ...] | None, str] | None = None
    num_evento = ""
    sem_coluna_modelo = False
    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        for n, pagina in enumerate(pdf.pages, start=1):
            limpa = pagina_sem_riscado(pagina)
            if numero is None and n <= 3:
                numero, versao = titulo_nt(limpa.extract_text() or "")
            eventos: list[tuple[float, str, Any]] = []  # (topo, tipo, dados)
            for ln in limpa.extract_text_lines():
                txt = _limpa(ln["text"])
                negrito = bool(ln["chars"]) and "Bold" in ln["chars"][0]["fontname"]
                if negrito and (m := _RX_SECAO_EVENTO.match(txt)):
                    eventos.append((ln["top"], "evento", (m.group(1), m.group(2).strip())))
                elif negrito and (m := _RX_SECAO_NUMERADA.match(txt)):
                    eventos.append((ln["top"], "secao", m.group(1)))
                elif m := _RX_MODELO_EVENTO.match(txt):
                    eventos.append((ln["top"], "modelo_evento", m.group(1).strip()))
            for t in limpa.find_tables():
                continuacao_sem_cab = False
                bruta = t.extract()
                if not bruta:
                    continue
                tabela = [[_limpa(x) for x in linha] for linha in bruta]
                largura = max(len(linha) for linha in tabela)
                if len(_sem_colunas_vazias(tabela)[0]) == 1:
                    nota = " ".join(x for linha in tabela for x in linha if x)
                    eventos.append((t.bbox[1], "nota", (t.bbox, nota)))
                    continue
                novo = _mapa_por_cabecalho(tabela[0])
                if novo is None and _limites_por_cabecalho(t.rows[0].cells, tabela[0]):
                    novo = [(0, 0)] * len(_CABECALHO)  # só geometria (cabeçalho sem "Modelo")
                inicio = 0
                if novo is not None:
                    mapa, largura_mapa, inicio = novo, largura, 1
                    limites = _limites_por_cabecalho(t.rows[0].cells, tabela[0])
                    sem_coluna_modelo = bool(limites) and not any(k == 1 for k, _x in limites or [])
                    if limites:  # coluna da regra: do rótulo "Regra de Validação" ao seguinte
                        i_r = next(i for i, (k, _x) in enumerate(limites) if k == 2)
                        fim_r = limites[i_r + 1][1] if i_r + 1 < len(limites) else t.bbox[2]
                        col_regra = (limites[i_r][1], fim_r)
                    else:
                        a, b = mapa[2]
                        celulas = [c for c in t.rows[0].cells[a:b] if c]
                        if celulas:
                            col_regra = (min(c[0] for c in celulas), max(c[2] for c in celulas))
                elif mapa is not None and largura == largura_mapa:
                    pass  # continuação com o mesmo leiaute de colunas
                elif limites and any(
                    c and txt and _RX_CODIGO.match(txt) and c[0] < limites[1][1]
                    for linha_t, row in zip(tabela, t.rows, strict=False)
                    for c, txt in zip(row.cells, linha_t, strict=False)
                ):
                    # continuação na página seguinte SEM cabeçalho e com outra grade de colunas
                    # (NT 2026.002 v1.11, BA10-30…): vale a geometria do último cabeçalho
                    continuacao_sem_cab = True
                elif len(_sem_colunas_vazias(tabela)[0]) == 6:
                    compacta = _sem_colunas_vazias(tabela)
                    for i, linha in enumerate(compacta):
                        eventos.append((t.rows[i].bbox[1], "linha", linha))
                    continue
                else:
                    eventos.append((t.bbox[1], "outra", None))
                    continue
                if mapa is None:
                    continue
                for i in range(inicio, len(tabela)):
                    linha_m = (
                        _aplicar_limites(t.rows[i].cells, tabela[i], limites)
                        if limites
                        else _aplicar_mapa(tabela[i], mapa)
                    )
                    if limites and col_regra and len(linha_m) == 6 and linha_m[0]:
                        # célula da regra partida em subcélulas pelo detector (NT 2026.002 v1.11,
                        # W16-50: só "Se", célula de 13 pt numa coluna de 316): recorta a faixa da
                        # coluna na linha. Só nesse caso: em células inteiras o recorte duplicaria
                        # notas e invadiria a linha seguinte.
                        largura_col = col_regra[1] - col_regra[0]
                        cel_regra = [
                            c
                            for c in t.rows[i].cells
                            if c and col_regra[0] - 6 <= c[0] < col_regra[1] - 6
                        ]
                        if cel_regra and max(c[2] - c[0] for c in cel_regra) < 0.5 * largura_col:
                            _x0, topo_l, _x1, base_l = t.rows[i].bbox
                            faixa = (
                                col_regra[0],
                                topo_l + 1,
                                min(col_regra[1], limpa.width),
                                base_l - 1,
                            )
                            recorte = _limpa(limpa.crop(faixa).extract_text() or "")
                            if len(recorte) > len(linha_m[2]):
                                linha_m[2] = recorte
                                recortadas.add(linha_m[0])
                    eventos.append(
                        (
                            t.rows[i].bbox[1],
                            "linha_sem_cab" if continuacao_sem_cab else "linha",
                            linha_m,
                        )
                    )
            for _topo, tipo, dados in sorted(eventos, key=lambda e: e[0]):
                if tipo == "evento":
                    num_evento, titulo_evento = dados
                    evento = (titulo_evento, None, "")
                elif tipo == "secao":
                    # 8.4.1, 8.4.3 (subseções do evento 8.4) não encerram o evento; 8.5 ou 9 sim
                    if evento is not None and not str(dados).startswith(num_evento + "."):
                        evento = None
                elif tipo == "modelo_evento":
                    if evento is not None and evento[1] is None:
                        mods = tuple(sorted({int(x) for x in re.findall(r"\b(55|65)\b", dados)}))
                        evento = (evento[0], mods or None, dados)
                elif tipo == "outra":
                    atual = None  # leiaute, cronograma…: encerra a regra corrente
                elif tipo == "nota":
                    bbox, nota = dados
                    dentro = col_regra is not None and (
                        bbox[0] >= col_regra[0] - 8 and bbox[2] <= col_regra[1] + 8
                    )
                    if atual is not None and dentro:
                        atual.texto = _junta(atual.texto, nota)
                        atual.pagina_fim = n
                else:
                    c = dados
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
                        if not atual.modelos and sem_coluna_modelo and evento and evento[1]:
                            # tabela de evento sem coluna Modelo: vale o "Modelo:" da descrição do
                            # evento (especialista, 29/11/2026); sem declaração, fica incerta
                            atual.modelos = evento[1]
                            atual.modelos_fonte = (
                                f"derivada: descrição do evento '{evento[0][:80]}' "
                                f"(Modelo: {evento[2][:60]})"
                            )
                        regras.append(atual)
                    elif atual is not None and not c[0]:
                        if tipo == "linha_sem_cab" and (c[3] or c[4]):
                            # linha completa sem código numa continuação sem cabeçalho: é outra
                            # regra (código perdido), não continuação da anterior
                            avisos.append(
                                f"p. {n}: linha de regra sem código descartada: {c[2][:60]}"
                            )
                            continue
                        if atual.codigo.split("~")[0] in recortadas and c[2] in atual.texto:
                            continue  # o recorte da célula partida já trouxe esta linha
                        atual.texto = _junta(atual.texto, c[2])
                        atual.aplicacao = atual.aplicacao or c[3]
                        atual.msg = atual.msg or c[4]
                        atual.descricao_erro = _junta(atual.descricao_erro, c[5])
                        atual.pagina_fim = n
    return NTParseada(numero, versao, regras, avisos)


# ---------------------------------------------------------------------------------------------
# leiaute (campo -> pai -> XPath)

_CAB_LEIAUTE = [
    "#",
    "id",
    "campo",
    "descrição",
    "ele",
    "pai",
    "tipo",
    "ocor.",
    "tam.",
    "observação",
]
# Grupos do leiaute geral da NF-e (MOC) que as NTs usam como pai sem redefinir.
RAIZES_MOC = {
    "A01": "NFe/infNFe",
    "B01": "NFe/infNFe/ide",
    "BA01": "NFe/infNFe/ide/NFref",
    "C01": "NFe/infNFe/emit",
    "E01": "NFe/infNFe/dest",
    "H01": "NFe/infNFe/det",
    "I01": "NFe/infNFe/det/prod",
    "M01": "NFe/infNFe/det/imposto",
    "W01": "NFe/infNFe/total",
    "W02": "NFe/infNFe/total/ICMSTot",
    "X01": "NFe/infNFe/transp",
    "YA01": "NFe/infNFe/pag",
    "Z01": "NFe/infNFe/infAdic",
}


@dataclass
class CampoNT:
    numero: str  # "324.70"
    id: str  # "UB70"
    campo: str  # tag XML: "cClassTribReg"
    descricao: str
    elemento: str  # E | G | CG | CE…
    pai: str  # ID do pai
    tipo: str
    ocorrencia: str
    tamanho: str
    observacao: str
    pagina: int
    xpath: str | None = None  # "/NFe/infNFe/det/imposto/IBSCBS/…" (None se a raiz é desconhecida)


def extrair_leiaute(conteudo: bytes) -> list[CampoNT]:
    campos: list[CampoNT] = []
    atual: CampoNT | None = None
    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        for n, pagina in enumerate(pdf.pages, start=1):
            for bruta in pagina_sem_riscado(pagina).extract_tables():
                if not bruta:
                    continue
                tabela = [[_limpa(x) for x in linha] for linha in bruta]
                if [x.lower() for x in tabela[0]][:10] != _CAB_LEIAUTE:
                    continue
                for c in tabela[1:]:
                    if len(c) < 10:
                        continue
                    if c[1] == "...":  # linha de reticências: campos omitidos do MOC
                        atual = None
                        continue
                    if c[1] and c[2]:
                        atual = CampoNT(
                            c[0], c[1], c[2], c[3], c[4], c[5], c[6], c[7], c[8], c[9], n
                        )
                        campos.append(atual)
                    elif atual is not None:  # continuação da descrição/observação
                        atual.descricao = _junta(atual.descricao, c[3])
                        atual.observacao = _junta(atual.observacao, c[9])
    por_id = {campo.id: campo for campo in campos}
    for campo in campos:
        campo.xpath = _xpath(campo, por_id)
    return campos


def _xpath(c: CampoNT, por_id: dict[str, CampoNT]) -> str | None:
    if c.campo == "-x-":
        return None  # marcador de escolha: não é elemento XML
    partes = [c.campo]
    # "-x-" marca escolha/sequência no leiaute: não é elemento XML
    pai, vistos = c.pai, {c.id}
    while pai and pai not in vistos:
        vistos.add(pai)
        if pai in por_id:
            if por_id[pai].campo != "-x-":
                partes.append(por_id[pai].campo)
            pai = por_id[pai].pai
        elif pai in RAIZES_MOC:
            return "/" + RAIZES_MOC[pai] + "/" + "/".join(reversed(partes))
        else:
            return None
    return None


# ---------------------------------------------------------------------------------------------
# seções (NTs sem regras de validação, ex.: NT 2026.010, DANFE)

_RX_SECAO = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+(\S.*)$")
_RX_CABECALHO_PAGINA = re.compile(
    r"^(Projeto|Nota Fiscal Eletr[ôo]nica|Projeto Nota Fiscal|Eletr[ôo]nica|NT \d{4}\.\d{3}\b.*|"
    r"P[áa]gina \d+ ?/ ?\d+)$"
)


@dataclass
class SecaoNT:
    numero: str  # "4.2"
    titulo: str
    texto: str
    pagina_inicio: int
    pagina_fim: int


def extrair_secoes(conteudo: bytes) -> list[SecaoNT]:
    """Texto da NT dividido pelos títulos numerados ("1 Resumo", "4.2. Campos incluídos…"). Título =
    linha em negrito, corpo >= 12, com numeração no início (itens de lista "1. CBS…" são texto
    normal).
    O sumário (linhas com pontilhado) e cabeçalhos/rodapés de página ficam de fora."""
    secoes: list[SecaoNT] = []
    atual: SecaoNT | None = None
    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        for n, pagina in enumerate(pdf.pages, start=1):
            for linha in pagina_sem_riscado(pagina).extract_text_lines():
                txt = _limpa(linha["text"])
                if not txt or _RX_CABECALHO_PAGINA.match(txt) or "....." in txt:
                    continue
                c0 = linha["chars"][0]
                m = _RX_SECAO.match(txt)
                if m and "Bold" in c0["fontname"] and c0["size"] >= 12:
                    atual = SecaoNT(m.group(1), m.group(2).strip(), "", n, n)
                    secoes.append(atual)
                elif atual is not None:
                    atual.texto = _junta(atual.texto, txt)
                    atual.pagina_fim = n
    return secoes
