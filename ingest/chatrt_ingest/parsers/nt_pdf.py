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
