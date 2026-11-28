"""Motor de vigência: dispositivos parseados + regras -> trechos com período de produção de efeitos.

Sem banco e sem rede: recebe uma função `efeito` que diz QUANDO uma norma alteradora produziu
efeitos (resolvida pelo pipeline com o YAML dela, se estiver no corpus, ou com a data de
publicação).

Regras (docs/adr/0008):
- base(d)   = regra do YAML da própria norma (art. 544 da LC 214…) ou, se não houver,
              a data de publicação (provisória, `vigencia_incerta`).
- anotação "(Vigência: X a Y)" do Planalto tem precedência (é explícita no texto oficial).
- redação atual alterada/incluída pela norma A: início = max(base, efeito(A)).
- redação anterior: [base, início da atual). Se o intervalo for vazio, ela nunca produziu efeitos:
  vai para `metadados.redacoes_sem_efeitos` do trecho atual (não vira trecho).
- revogado pela norma R: a última redação vale [base, efeito(R)).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from chatrt_ingest.parsers import Anotacao, Dispositivo, NormaParseada
from chatrt_ingest.vigencia.regras import RegrasNorma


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


@dataclass
class _Construtor:
    """Acumula os trechos de UM dispositivo (fora do loop, sem capturar variáveis dele)."""

    d: Dispositivo
    meta: dict[str, Any]
    validada: bool
    publicacao: date | None
    trechos: list[TrechoPlanejado]
    avisos: list[str]

    def _meta(self, redacao: str, inc: bool, fonte_v: str) -> dict[str, Any]:
        m = {k: v for k, v in self.meta.items() if v is not None}
        m.update(
            redacao=redacao,
            vigencia_incerta=inc,
            vigencia_validada=self.validada and not inc,
            fonte_vigencia=fonte_v,
            revogado=self.d.revogado or None,
        )
        if self.publicacao:
            m["vigencia_formal_inicio"] = self.publicacao.isoformat()
        return {k: v for k, v in m.items() if v is not None}

    def adicionar(
        self,
        texto: str,
        ini: date,
        fim: date | None,
        redacao: str,
        inc: bool,
        fonte_v: str,
        alterado: str | None,
        extra: dict[str, Any] | None = None,
        busca_padrao: bool = True,
    ) -> None:
        d = self.d
        if fim is not None and fim <= ini:
            self.avisos.append(f"{d.chave} ({redacao}): intervalo vazio {ini}..{fim}; não gravado")
            return
        m = self._meta(redacao, inc, fonte_v)
        if extra:
            m.update(extra)
        self.trechos.append(
            TrechoPlanejado(
                d.chave,
                d.caminho,
                d.tipo,
                d.ordem,
                d.contexto,
                texto,
                ini,
                fim,
                alterado,
                redacao,
                m,
                busca_padrao,
            )
        )


def _ancestrais(chave: str) -> list[str]:
    partes = chave.split(".")
    return [".".join(partes[:i]) for i in range(len(partes) - 1, 0, -1)]


def _fim_herdado(d: Dispositivo, por_chave: dict[str, Dispositivo]) -> tuple[Anotacao, str] | None:
    """Filho riscado sem anotação própria: o fim vem do ancestral revogado/reescrito mais próximo.

    Ex.: art. 217 revogado pela LC 227 => seus incisos (riscados, sem anotação) acabam junto; o
    § 4º do art. 33 reescrito pela LC 227 sem incisos => os incisos antigos acabam na reescrita.
    """
    for chave in _ancestrais(d.chave):
        pai = por_chave.get(chave)
        if pai is None:
            continue
        anot = _anot(pai, "revogado") or _anot(pai, "redacao_dada")
        if anot is not None:
            return anot, chave
    return None


def regras_com_clausula_alterada(
    norma: NormaParseada, identificador: str, regras: RegrasNorma | None
) -> set[str] | None:
    """Ids das regras cuja origem (inciso da cláusula de efeitos) foi alterada por outra norma.

    Retorna None se o CAPUT da cláusula foi alterado (todas as regras ficam em dúvida).
    Decisão do especialista (28/11/2026): alteração na cláusula de efeitos => vigencia_incerta,
    não recalcular.
    """
    if regras is None or not regras.clausula:
        return set()
    afetadas: set[str] = set()
    for d in norma.dispositivos:
        if d.chave != regras.clausula and not d.chave.startswith(regras.clausula + "."):
            continue
        anot = _anot(d, "redacao_dada", "incluido", "revogado")
        if anot is None or anot.norma == identificador:
            continue
        if d.chave == regras.clausula:
            return None
        # "art544.inc3.ala" afeta a regra "art544.inc3"
        afetadas.add(".".join(d.chave.split(".")[:2]))
    return afetadas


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
    clausula_alterada = regras_com_clausula_alterada(norma, identificador, regras)
    if clausula_alterada is None or clausula_alterada:
        avisos.append(
            "cláusula de efeitos alterada "
            f"({'caput' if clausula_alterada is None else sorted(clausula_alterada)}): "
            "trechos dessas regras ficam com vigencia_incerta"
        )

    for d in norma.dispositivos:
        meta: dict[str, Any] = {
            "ancora": d.ancora,
            "estrutura": d.estrutura or None,
            "citado_de": d.citado_de,
            "anotacoes": [
                {
                    k: (v.isoformat() if isinstance(v, date) else v)
                    for k, v in a.__dict__.items()
                    if v
                }
                for a in d.anotacoes
            ]
            or None,
        }

        # ---- base: anotação explícita > regra do YAML > publicação (provisória) ----
        incerta = False
        validada = False
        fim: date | None = None
        av = _anot_vigencia(d)
        if av is not None and av.vigencia_inicio:
            base, fim, fonte = av.vigencia_inicio, av.vigencia_fim, "anotacao"
        else:
            res = regras.resolver(d.chave) if regras else None
            if res is not None and res.nota:
                meta["vigencia_nota"] = res.nota
            if res is not None and res.inicio is not None:
                base, fim, fonte = res.inicio, res.fim, f"regra:{res.regra_id}"
                validada = res.validado
                if clausula_alterada is None or res.regra_id in clausula_alterada:
                    incerta, validada = True, False
                    fonte += ":clausula-alterada"
            else:
                if publicacao is None:
                    avisos.append(f"{d.chave}: sem regra e sem data de publicação; ignorado")
                    continue
                base, fonte, incerta = publicacao, "provisoria:publicacao", True
                if res is not None:
                    fonte = f"provisoria:regra-nao-interpretada:{res.regra_id}"

        # ---- alteração (redação dada / incluído) e revogação ----
        alt = _anot(d, "redacao_dada", "incluido")
        if alt and alt.norma == identificador:
            alt = None
        rev = _anot(d, "revogado")
        herdado_de: str | None = None
        if d.revogado and rev is None and (h := _fim_herdado(d, por_chave)) is not None:
            rev, herdado_de = h
        ef_alt = efeito(alt.norma, alt.href) if alt and alt.norma else None
        ef_rev = efeito(rev.norma, rev.href) if rev and rev.norma else None

        c = _Construtor(d, meta, validada, publicacao, trechos, avisos)

        if not d.revogado and d.texto:
            inicio = base
            inc_atual = incerta
            fonte_atual = fonte
            if ef_alt is not None:
                if ef_alt.data is None:
                    inc_atual = True
                    avisos.append(f"{d.chave}: efeito de {alt.norma if alt else '?'} desconhecido")
                elif ef_alt.data > base:
                    inicio, fonte_atual = (
                        ef_alt.data,
                        f"alteracao:{alt.norma if alt else ''}:{ef_alt.fonte}",
                    )
                    inc_atual = inc_atual or ef_alt.incerta
            extra: dict[str, Any] = {}
            anteriores = list(d.redacoes_anteriores)
            if anteriores:
                ultima = anteriores.pop()
                if len(anteriores):
                    extra["redacoes_mais_antigas"] = anteriores  # sem datas intermediárias na fonte
                if alt is None:
                    extra["redacao_anterior_sem_data"] = ultima
                    avisos.append(f"{d.chave}: redação anterior sem anotação de alteração")
                elif base < inicio:
                    c.adicionar(
                        ultima,
                        base,
                        inicio,
                        "anterior",
                        incerta or inc_atual,
                        fonte,
                        None,
                        {"substituida_por": alt.norma},
                    )
                else:
                    extra["redacoes_sem_efeitos"] = [ultima]  # alterada antes de produzir efeitos
            c.adicionar(
                d.texto,
                inicio,
                fim,
                "atual",
                inc_atual,
                fonte_atual,
                alt.norma if alt else None,
                extra,
            )
        elif d.redacoes_anteriores:
            ultima = d.redacoes_anteriores[-1]
            if ef_rev is None or ef_rev.data is None:
                # Decisão do especialista (28/11/2026): grava com vigencia_incerta, FORA da busca
                # padrão (visível no explorador e no histórico), em vez de descartar.
                avisos.append(f"{d.chave}: revogado sem data de fim; gravado fora da busca padrão")
                extra_sem_fim: dict[str, Any] = {"fim_desconhecido": True}
                if rev is not None:
                    extra_sem_fim["revogado_por"] = rev.norma
                c.adicionar(
                    ultima,
                    base,
                    None,
                    "anterior",
                    True,
                    fonte,
                    rev.norma if rev else None,
                    extra_sem_fim,
                    busca_padrao=False,
                )
                continue
            if ef_rev.data <= base:
                avisos.append(
                    f"{d.chave}: revogado ({ef_rev.data}) antes de produzir efeitos ({base}); "
                    "não gravado"
                )
                continue
            extra_rev: dict[str, Any] = {"revogado_por": rev.norma if rev else None}
            if herdado_de:
                extra_rev["fim_herdado_de"] = herdado_de
            c.adicionar(
                ultima,
                base,
                ef_rev.data,
                "anterior",
                incerta or ef_rev.incerta,
                fonte,
                rev.norma if rev else None,
                extra_rev,
            )
    return Plano(trechos, avisos)
