"""Vigência técnica das regras de validação de uma NT, por CRT × modelo (ADR 0006).

Precedência para a data de PRODUÇÃO (decisões do especialista em 28/11/2026):
  1. observação da própria regra na versão
     (ex.: "Observação 2: implementação futura para produção");
  2. linha MAIS RECENTE do cronograma que cita a regra;
  3. linhas antigas (descartadas, mas guardadas em `descartadas`);
  4. regra não citada: data DERIVADA da linha de entrada das regras de validação (na NT 2025.002,
     "Entrada do schema, das Regras de Validação e dos Eventos, com exceções" da v1.30 =
     10/11/2025),
     com fonte "derivada: cronograma vX, linha …" e nota.

CRT 1/2/4: (1) a NT define (observação com CRT, ou NT específica como a 2026.005); (2) sem
definição,
implementacao_futura; (3) CRT 4 em regra do grupo IBSCBS, nao_aplicavel (NT 2026.005, seção 2.3).
"Somente deverá ser informado a partir de AAAA": 1º/1 do ano, precisão "ano", combinado pela MAIOR
data; não sobrescreve implementacao_futura nem nao_aplicavel.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from chatrt_ingest.fontes.portal_nfe import chave_versao
from chatrt_ingest.parsers.nt_pdf import DataNT, LinhaCronograma, RegraNT

NOTA_ATE = "prazo máximo; pode estar ativa antes em algumas UFs"
NOTA_DERIVADA = (
    "data derivada: a regra não é citada no cronograma e as datas de produção das linhas antigas "
    "estão riscadas; segue a linha de entrada das regras de validação (decisão do especialista "
    "em 28/11/2026)"
)
NOTA_DERIVADA_GENERICA = (
    "data derivada: a regra não é citada no cronograma; segue a linha de entrada das regras de "
    "validação da própria NT"
)
FONTE_IBSCBS = "nt:2026.005 seção 2.3 (MEI, CRT 4, não informa o grupo IBSCBS)"
ROTULO_CRONOGRAMA = "cronograma"
ROTULO_HISTORICO = "histórico de versões"
_RX_DATA = re.compile(r"(\d{2})/(\d{2})/(\d{4})")


@dataclass(frozen=True)
class Vig:
    situacao: str  # definida | implementacao_futura | incerta | nao_aplicavel
    inicio: str | None = None  # AAAA-MM-DD
    precisao: str | None = None
    fonte: str = ""
    nota: str | None = None
    homologacao: str | None = None


@dataclass
class VigenciaRegra:
    codigo: str
    producao_crt3: Vig
    por_crt_modelo: dict[tuple[int, int], Vig]
    descartadas: list[dict[str, Any]] = field(default_factory=list)


def _iso(dd: str, mm: str, aaaa: str) -> str:
    return f"{aaaa}-{mm}-{dd}"


def _frases(texto: str) -> list[str]:
    return [
        f.strip() for f in re.split(r"(?=Observação\s*\d*\s*:)|(?=Nota\s*:)", texto) if f.strip()
    ]


def _crts_citados(frase: str) -> set[int]:
    """'CRT 3=Regime Normal' -> {3}; 'CRT com 1=Simples…, 2=…, 4=…' -> {1, 2, 4}; sem CRT -> {}."""
    if "CRT" not in frase:
        return set()
    return {int(x) for x in re.findall(r"\b([1-4])\s*=", frase)} | {
        int(x) for x in re.findall(r"CRT\s*(?:com\s*)?([1-4])\b", frase)
    }


@dataclass
class _Observacoes:
    producao: dict[int | None, Vig] = field(default_factory=dict)  # CRT (None = todos) -> vigência
    homologacao: str | None = None
    ano_minimo: int | None = None


def ler_observacoes(texto: str) -> _Observacoes:
    obs = _Observacoes()
    for f in _frases(texto):
        fl = f.lower()
        if m := re.search(r"somente dever[áa] ser informad[oa] a partir de (\d{4})", fl):
            obs.ano_minimo = int(m.group(1))
        if "homologa" in fl and (d := _RX_DATA.search(f)) and "produ" not in fl:
            obs.homologacao = _iso(*d.groups())
            continue
        crts: set[int | None] = set(_crts_citados(f)) or {None}
        if re.search(r"implementa[çc][ãa]o\s+futura", fl):
            if "homologa" in fl and "produ" not in fl:
                continue  # "implementação futura para homologação": não afeta a produção
            for c in crts:
                obs.producao[c] = Vig("implementacao_futura", fonte="observacao")
            continue
        if re.search(r"(implementa|implanta)[çc][ãa]o.{0,40}produ[çc][ãa]o", fl) and (
            d := _RX_DATA.search(f)
        ):
            for c in crts:
                obs.producao[c] = Vig("definida", _iso(*d.groups()), "dia", "observacao")
    return obs


def _com_ano(ano_minimo: int | None, v: Vig) -> Vig:
    """'Somente a partir de AAAA': maior data entre a vigência e 1º/1/AAAA; não mexe em
    implementacao_futura / nao_aplicavel / incerta."""
    if ano_minimo is None or v.situacao != "definida" or not v.inicio:
        return v
    ano = f"{ano_minimo}-01-01"
    if ano <= v.inicio:
        return v
    return Vig(
        "definida",
        ano,
        "ano",
        f"{v.fonte} + 'somente a partir de {ano_minimo}'",
        v.nota,
        v.homologacao,
    )


def _ultima_data(datas: list[DataNT]) -> DataNT | None:
    if any(d.futura for d in datas):
        return next(d for d in datas if d.futura)
    com_data = [d for d in datas if d.inicio]
    return max(com_data, key=lambda d: d.inicio or "") if com_data else None


def _vig_de_linha(
    linha: LinhaCronograma, d: DataNT, prefixo: str = "", rotulo: str = ROTULO_CRONOGRAMA
) -> Vig:
    fonte = f"{rotulo} v{linha.versao}, linha '{linha.descricao[:70]}'"
    if prefixo:
        fonte = f"{prefixo}: {fonte}"
    if d.futura:
        return Vig("implementacao_futura", fonte=fonte)
    return Vig("definida", d.inicio, d.precisao, fonte, NOTA_ATE if d.ate else None)


def linha_de_entrada(cronograma: list[LinhaCronograma]) -> tuple[LinhaCronograma, DataNT] | None:
    """Linha que dá a produção das regras não citadas (ex.: v1.30 'Entrada do schema, das RV…')."""
    for linha in cronograma:  # ordem do documento = ordem cronológica
        if re.search(r"regras de valida[çc][ãa]o", linha.descricao, re.I) and not linha.regras:
            d = _ultima_data(linha.producao)
            if d is not None and not d.futura:
                return linha, d
    return None


XPATH_IBSCBS = "/NFe/infNFe/det/imposto/IBSCBS"


def campo_da_regra(regra: RegraNT) -> str:
    """'UB12-10' -> 'UB12' (o código da regra é ID do campo + sequência)."""
    return regra.codigo.split("~")[0].rsplit("-", 1)[0]


def grupo_ibscbs_heuristica(regra: RegraNT) -> bool:
    """Heurística ANTIGA (mantida só para o relatório de comparação): UB12+ ou texto cita IBSCBS."""
    m = re.match(r"UB(\d+)", regra.codigo)
    return bool(m and int(m.group(1)) >= 12) or "IBSCBS" in regra.texto


def grupo_ibscbs(regra: RegraNT, xpaths: dict[str, str | None]) -> bool | None:
    """Pelo LEIAUTE da NT: o campo da regra está em det/imposto/IBSCBS? None = campo fora do leiaute
    da NT (campo do MOC geral, que não pertence ao grupo IBSCBS criado pela RTC)."""
    xp = xpaths.get(campo_da_regra(regra))
    if xp is None:
        return None if campo_da_regra(regra) not in xpaths else False
    return xp == XPATH_IBSCBS or xp.startswith(XPATH_IBSCBS + "/")


def calcular(
    regras: list[RegraNT],
    cronograma: list[LinhaCronograma],
    *,
    crts_definidos_pela_nt: frozenset[int] = frozenset({3}),
    nt_mei_sem_ibscbs: bool = False,
    xpaths: dict[str, str | None] | None = None,
    historico: bool = False,
    nota_derivada: str = NOTA_DERIVADA,
) -> dict[str, VigenciaRegra]:
    """`crts_definidos_pela_nt`: CRTs cuja data a própria NT dá (NT 2025.002: só o 3; NT 2026.005,
    específica do Simples: 1, 2 e 3; NTs posteriores: todos). `nt_mei_sem_ibscbs`: a NT 2026.005 já
    foi ingerida.

    `historico` (NTs 2026.006 e 2026.008, especialista 28/11/2026): a produção vem do histórico de
    versões. Linhas GERAIS (sem regra citada, com data de produção, ex.: "Alteração das datas de
    implantação") valem para todas as regras, menos as excetuadas ("exceto RV NB01-30"). Entre
    linhas gerais e linhas que citam a regra, vale a de versão mais recente; empate: a que cita a
    regra. A observação da própria regra continua valendo antes de tudo."""
    rotulo = ROTULO_HISTORICO if historico else ROTULO_CRONOGRAMA
    citacoes: dict[str, list[LinhaCronograma]] = {}
    for linha in cronograma:
        for cod in linha.regras:
            citacoes.setdefault(cod, []).append(linha)
    entrada = linha_de_entrada(cronograma)
    out: dict[str, VigenciaRegra] = {}
    for r in regras:
        codigo = r.codigo.split("~")[0]
        obs = ler_observacoes(r.texto)
        descartadas: list[dict[str, Any]] = []
        if historico:
            citam = {id(x) for x in citacoes.get(codigo, [])}
            ordem = sorted(
                (chave_versao(x.versao), id(x) in citam, i, x)
                for i, x in enumerate(cronograma)
                if id(x) in citam
                or (
                    not x.regras
                    and codigo not in x.excecoes
                    and _ultima_data(x.producao)
                    # linha de EVENTO ("Criação do Evento …", NT 2026.005) não fala das regras
                    and not re.search(r"\bevento\b", x.descricao, re.I)
                )
            )
            linhas = [x[3] for x in ordem]
        else:
            linhas = sorted(citacoes.get(codigo, []), key=lambda x: chave_versao(x.versao))
        candidatas: list[Vig] = []
        for linha in reversed(linhas):  # mais recente primeiro
            d = _ultima_data(linha.producao)
            if d is not None:
                candidatas.append(_vig_de_linha(linha, d, rotulo=rotulo))
        # (1) observação > (2) linha mais recente > (3) antigas > (4) derivada
        if None in obs.producao or 3 in obs.producao:
            base = obs.producao.get(3) or obs.producao[None]
            descartadas = [v.__dict__ for v in candidatas]
        elif candidatas:
            base, descartadas = candidatas[0], [v.__dict__ for v in candidatas[1:]]
        elif entrada is not None:
            linha_e, d_e = entrada
            base = Vig(
                "definida",
                d_e.inicio,
                d_e.precisao,
                f"derivada: {rotulo} v{linha_e.versao}, linha '{linha_e.descricao[:70]}'",
                nota_derivada,
            )
        else:
            base = Vig("incerta", fonte="sem data na NT", nota="nem observação nem cronograma")
        if obs.homologacao:
            base = Vig(
                base.situacao, base.inicio, base.precisao, base.fonte, base.nota, obs.homologacao
            )

        por: dict[tuple[int, int], Vig] = {}
        for modelo in (55, 65):
            for crt in (1, 2, 3, 4):
                if r.modelos and modelo not in r.modelos:
                    v = Vig(
                        "nao_aplicavel",
                        fonte="modelo",
                        nota=f"regra não se aplica ao modelo {modelo}",
                    )
                elif not r.modelos:
                    v = Vig("incerta", fonte="modelo", nota="modelo não identificado no PDF")
                elif crt in obs.producao:
                    v = _com_ano(obs.ano_minimo, obs.producao[crt])
                elif crt == 4 and nt_mei_sem_ibscbs and grupo_ibscbs(r, xpaths or {}):
                    v = Vig(
                        "nao_aplicavel",
                        fonte=FONTE_IBSCBS,
                        nota=f"campo {campo_da_regra(r)} em {XPATH_IBSCBS} (leiaute da NT)",
                    )
                elif crt in crts_definidos_pela_nt:
                    v = _com_ano(obs.ano_minimo, base)
                else:
                    v = Vig(
                        "implementacao_futura",
                        fonte="padrao: a NT remete CRT 1/2/4 a NT futura",
                        nota="sem definição para este CRT em NT específica",
                    )
                if r.modelos_fonte and r.modelos and modelo in r.modelos:
                    v = Vig(
                        v.situacao,
                        v.inicio,
                        v.precisao,
                        v.fonte,
                        " | ".join(x for x in (v.nota, f"modelo {r.modelos_fonte}") if x),
                        v.homologacao,
                    )
                por[(crt, modelo)] = v
        out[r.codigo] = VigenciaRegra(r.codigo, _com_ano(obs.ano_minimo, base), por, descartadas)
    return out
