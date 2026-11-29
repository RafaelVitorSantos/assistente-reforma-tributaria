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


def linhas_gerais_por_versao(
    cronograma: list[LinhaCronograma],
) -> dict[str, tuple[LinhaCronograma, DataNT]]:
    """Por versão, a 1ª linha GERAL de regras de validação (sem regra citada, com data de produção):
    vale para as regras criadas nessa versão que não têm linha própria."""
    out: dict[str, tuple[LinhaCronograma, DataNT]] = {}
    for linha in cronograma:
        if re.search(r"regras de valida[çc][ãa]o", linha.descricao, re.I) and not linha.regras:
            d = _ultima_data(linha.producao)
            if d is not None and not d.futura:
                out.setdefault(linha.versao, (linha, d))
    return out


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


def _inicio_da_sequencia(historia: list[tuple[str, tuple[int, ...]]]) -> str | None:
    """Versão em que começa a última sequência contínua da regra (depois da última lacuna `()`)."""
    inicio: str | None = None
    for versao, mods in historia:
        if not mods:
            inicio = None
        elif inicio is None:
            inicio = versao
    return inicio


def _extensoes(
    historia: list[tuple[str, tuple[int, ...]]],
) -> tuple[dict[int, str], dict[str, frozenset[int]]]:
    """Da história dos modelos de uma regra (versões em ordem): a versão em que cada modelo entrou
    (início da última sequência contínua) e os modelos ACRESCENTADOS em cada versão."""
    intro: dict[int, str] = {}
    ext: dict[str, frozenset[int]] = {}
    anterior: frozenset[int] | None = None
    for versao, mods in historia:
        atual = frozenset(mods)
        if anterior is not None and atual - anterior and anterior:
            ext[versao] = atual - anterior
        for m in atual:
            if anterior is None or m not in anterior:
                intro[m] = versao
        for m in list(intro):
            if m not in atual:
                del intro[m]
        anterior = atual
    return intro, ext


def calcular(
    regras: list[RegraNT],
    cronograma: list[LinhaCronograma],
    *,
    crts_definidos_pela_nt: frozenset[int] = frozenset({3}),
    nt_mei_sem_ibscbs: bool = False,
    xpaths: dict[str, str | None] | None = None,
    historico: bool = False,
    nota_derivada: str = NOTA_DERIVADA,
    historia_modelos: dict[str, list[tuple[str, tuple[int, ...]]]] | None = None,
    datas_confirmadas: dict[tuple[str, int], tuple[str | None, str]] | None = None,
) -> dict[str, VigenciaRegra]:
    """`crts_definidos_pela_nt`: CRTs cuja data a própria NT dá (NT 2025.002: só o 3; NT 2026.005,
    específica do Simples: 1, 2 e 3; NTs posteriores: todos). `nt_mei_sem_ibscbs`: a NT 2026.005 já
    foi ingerida.

    `historico` (NTs 2026.006 e 2026.008, especialista 28/11/2026): a produção vem do histórico de
    versões. Linhas GERAIS (sem regra citada, com data de produção, ex.: "Alteração das datas de
    implantação") valem para todas as regras, menos as excetuadas ("exceto RV NB01-30"). Entre
    linhas gerais e linhas que citam a regra, vale a de versão mais recente; empate: a que cita a
    regra. A observação da própria regra continua valendo antes de tudo.

    `historia_modelos` (especialista, 29/11/2026): a data de uma linha do cronograma vale para a
    ALTERAÇÃO que ela introduz, não para a regra inteira. Para cada modelo, só contam as linhas a
    partir da versão em que o modelo entrou na regra; e a linha de uma versão que estendeu a regra a
    outro modelo (ex.: W16-40 na v1.10 da NT 2026.002, 65 -> 55/65) só vale para o modelo
    acrescentado."""
    rotulo = ROTULO_HISTORICO if historico else ROTULO_CRONOGRAMA
    citacoes: dict[str, list[LinhaCronograma]] = {}
    for linha in cronograma:
        for cod in linha.regras:
            citacoes.setdefault(cod, []).append(linha)
    entrada = linha_de_entrada(cronograma)
    gerais_por_versao = linhas_gerais_por_versao(cronograma)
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

        historia = (historia_modelos or {}).get(codigo, [])
        criada_em = _inicio_da_sequencia(historia)

        def escolher(
            linhas_m: list[LinhaCronograma], obs: _Observacoes = obs, desde: str | None = criada_em
        ) -> tuple[Vig, list[dict[str, Any]]]:
            candidatas: list[Vig] = []
            for linha in reversed(linhas_m):  # mais recente primeiro
                d = _ultima_data(linha.producao)
                if d is not None:
                    candidatas.append(_vig_de_linha(linha, d, rotulo=rotulo))
            # (1) observação > (2) linha mais recente > (3) antigas > (4) derivada
            desc: list[dict[str, Any]] = []
            if None in obs.producao or 3 in obs.producao:
                b = obs.producao.get(3) or obs.producao[None]
                desc = [v.__dict__ for v in candidatas]
            elif candidatas:
                b, desc = candidatas[0], [v.__dict__ for v in candidatas[1:]]
            elif (
                entrada is not None
                and desde is not None
                and chave_versao(entrada[0].versao) < chave_versao(desde)
                and desde in gerais_por_versao
            ):
                # linha geral de "regras de validação" da PRÓPRIA versão que criou a regra (NT
                # 2025.002 v1.50, "Reformulação do layout da tributação monofásica…": 16/11/2026;
                # especialista, 29/11/2026)
                linha_g, d_g = gerais_por_versao[desde]
                b = Vig(
                    "definida",
                    d_g.inicio,
                    d_g.precisao,
                    f"derivada: linha da v{linha_g.versao} ('{linha_g.descricao[:70]}')",
                    f"regra criada na v{desde}, sem linha própria no cronograma: vale a linha "
                    "geral "
                    "de regras de validação da própria versão",
                )
            elif (
                entrada is not None
                and desde is not None
                and chave_versao(entrada[0].versao) < chave_versao(desde)
            ):
                # a linha de entrada é de antes da (re)criação da regra: a data dela não vale para a
                # alteração que criou a regra (especialista, 29/11/2026)
                b = Vig(
                    "incerta",
                    fonte="sem data para a versão que criou a regra",
                    nota=(
                        f"regra criada/recriada na v{desde}, sem linha de cronograma a partir "
                        "dela; "
                        f"a linha de entrada é da v{entrada[0].versao} (anterior)"
                    ),
                )
            elif entrada is not None:
                linha_e, d_e = entrada
                b = Vig(
                    "definida",
                    d_e.inicio,
                    d_e.precisao,
                    f"derivada: {rotulo} v{linha_e.versao}, linha '{linha_e.descricao[:70]}'",
                    nota_derivada,
                )
            else:
                b = Vig("incerta", fonte="sem data na NT", nota="nem observação nem cronograma")
            if obs.homologacao:
                b = Vig(b.situacao, b.inicio, b.precisao, b.fonte, b.nota, obs.homologacao)
            return b, desc

        intro, ext = _extensoes((historia_modelos or {}).get(codigo, []))
        bases: dict[int, Vig] = {}
        for m in r.modelos:
            linhas_m = [
                x
                for x in linhas
                if (m not in intro or chave_versao(x.versao) >= chave_versao(intro[m]))
                and (not ext.get(x.versao) or m in ext[x.versao])
            ]
            desde_m = max(
                (v for v in (criada_em, intro.get(m)) if v), key=chave_versao, default=None
            )
            if linhas_m != linhas or desde_m != criada_em:
                b_m, _d = escolher(linhas_m, desde=desde_m)
                nota_ext = (
                    f"data da alteração que introduziu o modelo {m} (v{intro[m]})"
                    if m in intro and ext.get(intro[m])
                    else "linhas que estenderam a regra a outro modelo não contam para este"
                )
                bases[m] = Vig(
                    b_m.situacao,
                    b_m.inicio,
                    b_m.precisao,
                    b_m.fonte,
                    " | ".join(x for x in (b_m.nota, nota_ext) if x),
                    b_m.homologacao,
                )
        for m in r.modelos:
            if conf := (datas_confirmadas or {}).get((codigo, m)):
                bases[m] = (
                    Vig("definida", conf[0], "dia", conf[1], "data por modelo confirmada")
                    if conf[0]
                    else Vig("incerta", fonte="especialista: data por modelo", nota=conf[1])
                )
        base, descartadas = escolher(linhas)
        if r.modelos and min(r.modelos) in bases:
            base = bases[min(r.modelos)]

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
                    v = _com_ano(obs.ano_minimo, bases.get(modelo, base))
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
