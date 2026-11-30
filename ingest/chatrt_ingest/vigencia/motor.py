"""Motor de vigência: dispositivos parseados + regras -> trechos com período de produção de efeitos.

Sem banco e sem rede: recebe uma função `efeito` que diz QUANDO uma norma alteradora produziu
efeitos (resolvida pelo pipeline com o YAML dela, se estiver no corpus, ou com a data de
publicação).

Modelo (docs/adr/0008):
- JANELAS de efeito do dispositivo (uma ou mais):
  anotação "(Vigência: X a Y)" do Planalto > regra do YAML da própria norma > publicação
  (provisória, `vigencia_incerta`). Quando a cláusula de efeitos foi alterada e o dispositivo MUDOU
  de inciso entre as redações (ex.: LC 227 incluindo o art. 168 no art. 544, III, da LC 214), a
  sucessão literal gera DUAS janelas: [efeito pela redação original, efeito da alteração) e
  [efeito pela redação atual, ∞) — com `vigencia_incerta` e nota para o especialista.
- VALIDADE de cada redação: atual alterada/incluída pela norma A vale a partir de efeito(A);
  a anterior vale até efeito(A); revogada pela norma R vale até efeito(R).
- trecho = janela ∩ validade (uma linha por período). Redação anterior sem nenhuma interseção nunca
  produziu efeitos: vai para `metadados.redacoes_sem_efeitos` do trecho atual.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Any

from chatrt_ingest.parsers import Anotacao, Dispositivo, NormaParseada
from chatrt_ingest.vigencia.rascunho import interpretar_data
from chatrt_ingest.vigencia.regras import Regra, RegrasNorma
from chatrt_ingest.vigencia.seletores import interpretar_lista

# Entra no hash da versão do documento: mudar a lógica do motor gera versão nova na reingestão.
VERSAO_MOTOR = "2026-11-30"  # + ementa e estrutura como trechos (ADR 0020)
NOTA_SUCESSAO = "sucessão literal das normas; revisar com especialista"


@dataclass(frozen=True)
class Efeito:
    data: date | None
    incerta: bool
    fonte: str  # "regra:<id>" | "publicacao" | "desconhecida"


EfeitoFn = Callable[[str, str | None], Efeito]  # (sigla da norma, href da anotação) -> Efeito


@dataclass
class TrechoPlanejado:
    chave: str
    caminho: str
    tipo: str
    ordem: int
    contexto: str | None
    texto: str
    vigencia_inicio: date
    vigencia_fim: date | None
    alterado_por: str | None  # sigla da norma alteradora (resolvida para id pelo pipeline)
    redacao: str  # "atual" | "anterior"
    metadados: dict[str, Any] = field(default_factory=dict)
    # False = fora da busca padrão do RAG (só explorador/histórico): ex. revogado sem data de fim
    busca_padrao: bool = True


@dataclass
class Plano:
    trechos: list[TrechoPlanejado]
    avisos: list[str]


@dataclass(frozen=True)
class _Janela:
    inicio: date
    fim: date | None
    fonte: str
    incerta: bool
    validada: bool
    nota: str | None = None


_RX_ANCORA = re.compile(r"art(?P<n>\d+)(?:-?(?P<s>[a-zA-Z]))?(?:§(?P<p>\d+))?", re.I)


def ancora_para_chave(href: str | None) -> str | None:
    """'Lcp227.htm#art174' -> 'art174'; '#art4§4' -> 'art4.par4'."""
    if not href or "#" not in href:
        return None
    m = _RX_ANCORA.match(href.split("#", 1)[1])
    if not m:
        return None
    chave = f"art{int(m['n'])}" + (f"-{m['s'].lower()}" if m["s"] else "")
    return chave + (f".par{int(m['p'])}" if m["p"] else "")


def efeito_por_regras(regras: RegrasNorma, href: str | None) -> Efeito:
    """Quando a alteração feita pelo dispositivo `href` de uma norma do corpus produz efeitos."""
    chave = ancora_para_chave(href) or "*"
    res = regras.resolver(chave)
    if res is None or res.inicio is None:
        if regras.data_publicacao:
            return Efeito(regras.data_publicacao, True, "publicacao")
        return Efeito(None, True, "desconhecida")
    return Efeito(res.inicio, res.incerta, f"regra:{res.regra_id}")


def _anot(d: Dispositivo, *tipos: str) -> Anotacao | None:
    escolhida = None
    for a in d.anotacoes:
        if a.tipo in tipos and a.norma:
            escolhida = a  # a última é a mais recente
    return escolhida


def _anot_vigencia(d: Dispositivo) -> Anotacao | None:
    return next(
        (a for a in reversed(d.anotacoes) if a.tipo == "vigencia" and a.vigencia_inicio), None
    )


def _ancestrais(chave: str) -> list[str]:
    partes = chave.split(".")
    return [".".join(partes[:i]) for i in range(len(partes) - 1, 0, -1)]


def _fim_herdado(d: Dispositivo, por_chave: dict[str, Dispositivo]) -> tuple[Anotacao, str] | None:
    """Filho riscado sem anotação própria: fim herdado do ancestral revogado/reescrito."""
    for chave in _ancestrais(d.chave):
        pai = por_chave.get(chave)
        if pai is None:
            continue
        anot = _anot(pai, "revogado") or _anot(pai, "redacao_dada")
        if anot is not None:
            return anot, chave
    return None


def _intersecao(
    a_ini: date, a_fim: date | None, b_ini: date | None, b_fim: date | None
) -> tuple[date, date | None] | None:
    ini = max(a_ini, b_ini) if b_ini else a_ini
    fins = [f for f in (a_fim, b_fim) if f is not None]
    fim = min(fins) if fins else None
    return None if (fim is not None and fim <= ini) else (ini, fim)


# ---------------------------------------------------------------------------------------------
# cláusula de efeitos alterada


@dataclass
class ClausulaAlterada:
    """Resultado da análise da cláusula de efeitos (ex.: art. 544 da LC 214)."""

    caput_alterado: bool
    # regra_id -> (regras com a redação ORIGINAL daquele inciso, efeito da alteração)
    originais: dict[str, tuple[RegrasNorma, Efeito]]


def analisar_clausula(
    norma: NormaParseada, identificador: str, regras: RegrasNorma | None, efeito: EfeitoFn
) -> ClausulaAlterada:
    if regras is None or not regras.clausula:
        return ClausulaAlterada(False, {})
    originais: dict[str, tuple[RegrasNorma, Efeito]] = {}
    for d in norma.dispositivos:
        if d.chave != regras.clausula and not d.chave.startswith(regras.clausula + "."):
            continue
        anot = _anot(d, "redacao_dada", "incluido", "revogado")
        if anot is None or anot.norma == identificador or not anot.norma:
            continue
        if d.chave == regras.clausula:
            return ClausulaAlterada(True, {})
        regra_id = ".".join(d.chave.split(".")[:2])  # "art544.inc3.ala" -> "art544.inc3"
        ef = efeito(anot.norma, anot.href)
        anterior = d.redacoes_anteriores[-1] if d.redacoes_anteriores else None
        regras_orig = [r for r in regras.regras if r.id != regra_id]
        if anterior and anot.tipo == "redacao_dada":
            corpo = re.sub(r"^(?:[IVXLCDM]+\s*[-–—]|[a-z]\))\s*", "", anterior)
            frase, _, refs = corpo.partition("em relação")
            ini, simb, _ = interpretar_data(frase, regras.data_publicacao)
            sels, _ = interpretar_lista(re.sub(r"^\s*(?:aos?|às?)\s+", "", refs.strip()))
            regras_orig.append(Regra(regra_id, sels, anterior, inicio=ini, inicio_simbolico=simb))
        originais[regra_id] = (replace(regras, regras=regras_orig), ef)
    return ClausulaAlterada(False, originais)


def _janelas(
    d: Dispositivo, regras: RegrasNorma | None, clausula: ClausulaAlterada, publicacao: date | None
) -> tuple[list[_Janela], str | None]:
    """Janelas de efeito do dispositivo; retorna também a nota da regra (se houver)."""
    av = _anot_vigencia(d)
    if av is not None and av.vigencia_inicio:
        return [_Janela(av.vigencia_inicio, av.vigencia_fim, "anotacao", False, False)], None
    res = regras.resolver(d.chave) if regras else None
    nota = res.nota if res else None
    if res is None or res.inicio is None:
        if publicacao is None:
            return [], nota
        fonte = "provisoria:publicacao"
        if res is not None:
            fonte = f"provisoria:regra-nao-interpretada:{res.regra_id}"
        return [_Janela(publicacao, None, fonte, True, False)], nota
    atual = _Janela(res.inicio, res.fim, f"regra:{res.regra_id}", False, res.validado)
    if clausula.caput_alterado:
        return [
            replace(atual, incerta=True, validada=False, fonte=atual.fonte + ":clausula-alterada")
        ], nota
    # Mudou de inciso entre a redação original e a atual da cláusula? (só confere incisos alterados)
    for regras_orig, ef in clausula.originais.values():
        orig = regras_orig.resolver(d.chave)
        orig_ini = orig.inicio if orig else None
        if orig_ini == res.inicio:
            continue
        if ef.data is None or orig_ini is None:
            return [
                replace(
                    atual, incerta=True, validada=False, fonte=atual.fonte + ":clausula-alterada"
                )
            ], nota
        janelas = []
        if orig_ini < ef.data:  # produziu efeitos pela redação original até a alteração
            janelas.append(
                _Janela(
                    orig_ini,
                    ef.data,
                    f"regra:{orig.regra_id}:redacao-original",  # type: ignore[union-attr]
                    True,
                    False,
                    NOTA_SUCESSAO,
                )
            )
        janelas.append(
            _Janela(
                max(res.inicio, ef.data),
                res.fim,
                atual.fonte + ":redacao-atual",
                True,
                False,
                NOTA_SUCESSAO,
            )
        )
        return janelas, nota
    return [atual], nota


# ---------------------------------------------------------------------------------------------


def planejar(
    norma: NormaParseada,
    identificador: str,
    regras: RegrasNorma | None,
    efeito: EfeitoFn,
) -> Plano:
    trechos: list[TrechoPlanejado] = []
    avisos: list[str] = []
    publicacao = norma.data_publicacao or norma.data
    por_chave = norma.por_chave()
    clausula = analisar_clausula(norma, identificador, regras, efeito)
    if clausula.caput_alterado or clausula.originais:
        avisos.append(
            "cláusula de efeitos alterada "
            f"({'caput' if clausula.caput_alterado else sorted(clausula.originais)}): "
            "dispositivos que mudaram de inciso seguem a sucessão literal, com vigencia_incerta"
        )

    for d in norma.dispositivos:
        janelas, nota_regra = _janelas(d, regras, clausula, publicacao)
        if not janelas:
            avisos.append(f"{d.chave}: sem regra e sem data de publicação; ignorado")
            continue
        base = min(j.inicio for j in janelas)

        alt = _anot(d, "redacao_dada", "incluido")
        if alt and alt.norma == identificador:
            alt = None
        rev = _anot(d, "revogado")
        herdado_de: str | None = None
        if d.revogado and rev is None and (h := _fim_herdado(d, por_chave)) is not None:
            rev, herdado_de = h
        ef_alt = efeito(alt.norma, alt.href) if alt and alt.norma else None
        ef_rev = efeito(rev.norma, rev.href) if rev and rev.norma else None

        meta_base: dict[str, Any] = {
            k: v
            for k, v in {
                "ancora": d.ancora,
                "estrutura": d.estrutura or None,
                "citado_de": d.citado_de,
                "anotacoes": [
                    {
                        k2: (v2.isoformat() if isinstance(v2, date) else v2)
                        for k2, v2 in a.__dict__.items()
                        if v2
                    }
                    for a in d.anotacoes
                ]
                or None,
                "vigencia_formal_inicio": publicacao.isoformat() if publicacao else None,
                "revogado": d.revogado or None,
                "vigencia_nota": nota_regra,
            }.items()
            if v is not None
        }

        def emitir(
            texto: str,
            redacao: str,
            val_ini: date | None,
            val_fim: date | None,
            inc_extra: bool,
            fonte_extra: str | None,
            alterado: str | None,
            extra: dict[str, Any],
            busca: bool = True,
            _d: Dispositivo = d,
            _janelas_d: list[_Janela] = janelas,
            _meta: dict[str, Any] = meta_base,
        ) -> int:
            """Uma linha por janela que intersecta a validade da redação. Retorna quantas gerou."""
            gerados = 0
            multiplas = len(_janelas_d) > 1
            for i, j in enumerate(_janelas_d, start=1):
                inter = _intersecao(j.inicio, j.fim, val_ini, val_fim)
                if inter is None:
                    continue
                inc = j.incerta or inc_extra
                m = dict(_meta)
                m.update(
                    redacao=redacao,
                    vigencia_incerta=inc,
                    vigencia_validada=j.validada and not inc,
                    fonte_vigencia=fonte_extra or j.fonte,
                    **extra,
                )
                if j.nota:
                    m["vigencia_nota"] = j.nota
                if multiplas:
                    m["periodo"] = f"{i}/{len(_janelas_d)}"
                trechos.append(
                    TrechoPlanejado(
                        _d.chave,
                        _d.caminho,
                        _d.tipo,
                        _d.ordem,
                        _d.contexto,
                        texto,
                        inter[0],
                        inter[1],
                        alterado,
                        redacao,
                        m,
                        busca,
                    )
                )
                gerados += 1
            return gerados

        if not d.revogado and d.texto:
            inc_alt = False
            fonte_alt = None
            ini_atual: date | None = None
            if ef_alt is not None:
                if ef_alt.data is None:
                    inc_alt = True
                    avisos.append(f"{d.chave}: efeito de {alt.norma if alt else '?'} desconhecido")
                else:
                    ini_atual = ef_alt.data
                    inc_alt = ef_alt.incerta
                    if ef_alt.data > base:
                        fonte_alt = f"alteracao:{alt.norma if alt else ''}:{ef_alt.fonte}"
            extra: dict[str, Any] = {}
            anteriores = list(d.redacoes_anteriores)
            if anteriores:
                ultima = anteriores.pop()
                if anteriores:
                    extra["redacoes_mais_antigas"] = anteriores  # sem datas intermediárias na fonte
                if alt is None:
                    extra["redacao_anterior_sem_data"] = ultima
                    avisos.append(f"{d.chave}: redação anterior sem anotação de alteração")
                elif ini_atual is not None:
                    n = emitir(
                        ultima,
                        "anterior",
                        None,
                        ini_atual,
                        inc_alt,
                        None,
                        None,
                        {"substituida_por": alt.norma},
                    )
                    if n == 0:
                        extra["redacoes_sem_efeitos"] = [
                            ultima
                        ]  # alterada antes de produzir efeitos
            emitir(
                d.texto,
                "atual",
                ini_atual,
                None,
                inc_alt,
                fonte_alt,
                alt.norma if alt else None,
                extra,
            )
        elif d.redacoes_anteriores:
            ultima = d.redacoes_anteriores[-1]
            extra_rev: dict[str, Any] = {"revogado_por": rev.norma if rev else None}
            if herdado_de:
                extra_rev["fim_herdado_de"] = herdado_de
            if ef_rev is None or ef_rev.data is None:
                # grava com vigencia_incerta, FORA da busca padrão (decisão de 28/11/2026)
                avisos.append(f"{d.chave}: revogado sem data de fim; gravado fora da busca padrão")
                extra_rev["fim_desconhecido"] = True
                emitir(
                    ultima,
                    "anterior",
                    None,
                    None,
                    True,
                    None,
                    rev.norma if rev else None,
                    extra_rev,
                    busca=False,
                )
                continue
            if (
                emitir(
                    ultima,
                    "anterior",
                    None,
                    ef_rev.data,
                    ef_rev.incerta,
                    None,
                    rev.norma if rev else None,
                    extra_rev,
                )
                == 0
            ):
                avisos.append(
                    f"{d.chave}: revogado ({ef_rev.data}) antes de produzir efeitos "
                    f"({base}); não gravado"
                )
    return Plano(trechos, avisos)
