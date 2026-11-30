"""Conferência de citações: o PRÓPRIO trecho citado sustenta o fato afirmado?

A validação do chat (citacoes.py) garante que o ID foi recuperado no turno. Isso não garante que
o trecho sustenta a frase: o modelo pode ler o fato no caput e citar o inciso. Esta conferência é
determinística, usada pelo eval do LLM (item 5 da Fase 2) e pela conferência manual (ADR 0017).

1. **Afirmação** de cada marcador: o texto desde o marcador anterior ou o início da linha até o
   marcador. Numa linha de tabela, a linha inteira (a célula do CRT e a da situação). Um marcador
   no fim de um item com várias frases responde por todas elas.
2. **Fatos verificáveis:** números decimais e percentuais ("0,9%"), datas (dd/mm/aaaa) e códigos de
   regra ("UB56-10"). Eles têm de estar no texto próprio do trecho; datas valem também por
   extenso.
3. **Situação de vigência de regra de NT** ("definida desde 05/10/2026", tabela CRT × modelo): o
   ID citado é o da própria regra, cujo painel mostra a situação. Fica sustentada quando a
   situação e as datas afirmadas batem com `regra_vigencia` para os CRTs e modelos da afirmação
   (todos, se ela não disser), na data de referência. Nesses trechos, as datas são conferidas
   contra a vigência, não contra o texto.
4. **Veredito:** `sustenta`, `nao_sustenta` (falta algum fato) ou `nao_verificavel` (nenhum fato
   desses tipos).

`sem_citacao()` conta as frases com número, data ou código que não estão cobertas por marcador.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

_MARCADOR = re.compile(r"\[\[(fonte|doc):(\d+)\]\]")
_NUMERO = re.compile(r"(?<![\d/])(\d+,\d+)(?!\d)|(?<![\d,/])(\d+)\s*%")
_DATA = re.compile(r"\b(\d{2}/\d{2}/\d{4})\b")
_REGRA = re.compile(r"\b([A-Z]{1,3}\d{1,3}[a-z]?-\d{2,3})\b")
_FRASE = re.compile(r"(?<=[.!?])\s+")
_SEPARADOR = re.compile(r"[\s|:\-]*")  # linha separadora de tabela Markdown (ou vazia)
_MESES = [
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
]
# termos -> situação de regra_vigencia (comparados sem acento e em minúsculas)
_SITUACOES = {
    "implementacao futura": "implementacao_futura",
    "nao aplicavel": "nao_aplicavel",
    "sem efeitos": "sem_efeitos",
    "incerta": "incerta",
    "definida": "definida",
}
_CRT = re.compile(r"\bCRTs?\s*((?:[1-4](?:\s*(?:,|e|ou)\s*)?)+)", re.IGNORECASE)
_DIGITO_CRT = re.compile(r"(?<![\d,/.])[1-4](?![\d,/.%])")
_MODELO = re.compile(r"\bmodelos?\s*((?:(?:55|65)(?:\s*(?:,|e|ou|/)\s*)?)+)", re.IGNORECASE)


@dataclass(frozen=True)
class LinhaVigencia:
    crt: int
    modelo: int
    situacao: str
    inicio: date | None
    fim: date | None
    nota: str | None = None  # "data anterior 16/11/2026 (…)": o painel mostra; também sustenta


@dataclass(frozen=True)
class MetaDocumento:
    """Metadados citáveis como [[doc:ID]]: as datas e a identificação do documento."""

    identificacao: str  # identificador, título e versão (números e códigos conferidos aqui)
    datas: frozenset[date]  # data da norma, publicação, início e fim da vigência


@dataclass(frozen=True)
class Conferencia:
    trecho_id: int  # ID citado (trecho, ou documento quando tipo == "doc")
    afirmacao: str
    fatos: tuple[str, ...]
    ausentes: tuple[str, ...]
    tipo: str = "fonte"  # "fonte" (trecho) | "doc" (metadados do documento)

    @property
    def veredito(self) -> str:
        if not self.fatos:
            return "nao_verificavel"
        return "nao_sustenta" if self.ausentes else "sustenta"


def _sem_acento(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn"
    )


def fatos_da_afirmacao(afirmacao: str, *, com_datas: bool = True) -> tuple[str, ...]:
    fatos: list[str] = []
    for m in _NUMERO.finditer(afirmacao):
        fatos.append(m.group(1) or m.group(2))
    if com_datas:
        fatos += _DATA.findall(afirmacao)
    fatos += _REGRA.findall(afirmacao)
    return tuple(dict.fromkeys(fatos))  # sem repetição, na ordem


def _data_presente(fato: str, texto: str) -> bool:
    """dd/mm/aaaa no texto literal ou por extenso ("31 de dezembro de 2026", "1º de março…")."""
    if fato in texto:
        return True
    d, m, a = (int(x) for x in fato.split("/"))
    if not 1 <= m <= 12:
        return False
    dia = r"1\s*[º°o]?" if d == 1 else str(d)
    padrao = rf"(?<!\d){dia}\s+de\s+{_MESES[m - 1]}\s+de\s+{a}"
    if re.search(padrao, texto, re.IGNORECASE):
        return True
    # forma abreviada dos avisos do Portal DF-e: "16-nov", "14-DEZ" (o ano é o do aviso)
    abrev = _sem_acento(_MESES[m - 1][:3])
    return re.search(rf"(?<!\d)0?{d}\s*-\s*{abrev}\b", _sem_acento(texto)) is not None


def _e_data(fato: str) -> bool:
    return bool(_DATA.fullmatch(fato))


def _como_data(fato: str) -> date:
    d, m, a = (int(x) for x in fato.split("/"))
    return date(a, m, d)


def _presente(fato: str, texto: str) -> bool:
    if "/" in fato:
        return _data_presente(fato, texto)
    if "-" in fato:
        return fato in texto
    return re.search(rf"(?<![\d,]){re.escape(fato)}(?![\d])", texto) is not None


# ---- situação de vigência de regra de NT ----


def _datas_da_nota(nota: str | None) -> list[tuple[str, str, str]]:
    """Datas anotadas na nota da linha, em dd/mm/aaaa ou aaaa-mm-dd (como (dia, mês, ano))."""
    br = re.findall(r"(\d{2})/(\d{2})/(\d{4})", nota or "")
    iso = [(d, m, a) for a, m, d in re.findall(r"\b(\d{4})-(\d{2})-(\d{2})\b", nota or "")]
    return br + iso


def _situacao_afirmada(afirmacao: str) -> str | None:
    """A situação mencionada primeiro ("Sem efeitos: … era implementação futura" -> sem_efeitos)."""
    s = _sem_acento(afirmacao)
    achadas = [
        (m.start(), situacao)
        for termo, situacao in _SITUACOES.items()
        for m in re.finditer(rf"\b{termo}\b", s)
        if not (
            situacao == "definida"
            and re.search(r"\b(nao|sem|nenhuma)\b[^.;|]{0,40}$", s[: m.start()])
        )
    ]
    return min(achadas)[1] if achadas else None


def _crts(afirmacao: str) -> set[int]:
    m = _CRT.search(afirmacao)
    if m:
        return {int(x) for x in re.findall(r"[1-4]", m.group(1))}
    if "|" in afirmacao:  # linha de tabela: a 1ª célula com CRTs ("3 (regime normal)", "1 e 2")
        celulas = [c for c in afirmacao.split("|") if c.strip()]
        if celulas:
            return {int(x) for x in _DIGITO_CRT.findall(celulas[0])}
    return set()


def _modelos(afirmacao: str) -> set[int]:
    m = _MODELO.search(afirmacao)
    if m:
        return {int(x) for x in re.findall(r"55|65", m.group(1))}
    s = _sem_acento(afirmacao)
    # "Só 55 (não se aplica ao 65)": o modelo depois de "não/exceto/sem" fica de fora
    positivos = set()
    for mm in re.finditer(r"\b(55|65)\b", s):
        antes = s[max(0, mm.start() - 25) : mm.start()]
        if not re.search(r"\b(nao|exceto|sem|salvo)\b", antes):
            positivos.add(int(mm.group(1)))
    if positivos:
        return positivos
    achados = set()
    if re.search(r"\bnfc-e\b", s):
        achados.add(65)
    if re.search(r"\bnf-e\b", s):
        achados.add(55)
    return achados


def _vigente(linha: LinhaVigencia, data_ref: date | None) -> str:
    """Situação da linha na data: uma linha encerrada antes da data não vale mais."""
    if data_ref is not None and linha.fim is not None and linha.fim <= data_ref:
        return "encerrada"
    return linha.situacao


def _conferir_situacao(
    afirmacao: str, linhas: Sequence[LinhaVigencia], data_ref: date | None
) -> tuple[list[str], list[str]] | None:
    """(fatos, ausentes) da situação afirmada; None se a afirmação não fala de situação."""
    situacao = _situacao_afirmada(afirmacao)
    if situacao is None:
        return None
    crts = _crts(afirmacao) or {x.crt for x in linhas}
    modelos = _modelos(afirmacao) or {x.modelo for x in linhas}
    alvo = [x for x in linhas if x.crt in crts and x.modelo in modelos]
    rotulo = f"situação {situacao} (CRT {sorted(crts)}, modelo {sorted(modelos)})"
    fatos, ausentes = [rotulo], []
    divergentes = [x for x in alvo if _vigente(x, data_ref) != situacao]
    if not alvo or divergentes:
        ausentes.append(
            rotulo
            + "".join(f"; CRT {x.crt}/{x.modelo}: {_vigente(x, data_ref)}" for x in divergentes)
        )
    datas_vigencia = {d for x in alvo for d in (x.inicio, x.fim) if d}
    for x in alvo:
        for dd, mm, aa in _datas_da_nota(x.nota):
            datas_vigencia.add(date(int(aa), int(mm), int(dd)))
    for d in _DATA.findall(afirmacao):
        fatos.append(d)
        dia, mes, ano = (int(p) for p in d.split("/"))
        if date(ano, mes, dia) not in datas_vigencia:
            ausentes.append(d)
    return fatos, ausentes


# ---- conferência por marcador ----


def _fmt(d: date) -> str:
    return f"{d:%d/%m/%Y}"


def conferir(
    resposta: str,
    textos: Mapping[int, str],
    vigencias: Mapping[int, Sequence[LinhaVigencia]] | None = None,
    data_referencia: date | None = None,
    documentos: Mapping[int, MetaDocumento] | None = None,
    datas_trecho: Mapping[int, frozenset[date]] | None = None,
) -> list[Conferencia]:
    """Uma conferência por marcador.

    - `textos`: texto próprio de cada trecho citado (sem contexto);
    - `vigencias`: linhas de `regra_vigencia` dos trechos que são regra de NT;
    - `documentos`: metadados dos documentos citados como [[doc:ID]];
    - `datas_trecho`: início e fim da vigência de cada trecho citado (o painel mostra; sustentam
      "redação vigente desde/até").

    A data de referência da pergunta não é fato a conferir. Marcadores seguidos
    ("… W59h-20, W59i-10 e W59j-10 [[fonte:1]][[fonte:2]][[fonte:3]]") sustentam a afirmação em
    conjunto: um número, data ou código basta estar numa das fontes do grupo. Data que não está em
    nenhuma (derivada, como a véspera de uma data) não sustenta.
    """
    vigencias = vigencias or {}
    documentos = documentos or {}
    datas_trecho = datas_trecho or {}
    ignorar = {_fmt(data_referencia)} if data_referencia else set()

    # grupos de marcadores seguidos (só espaço entre eles)
    grupos: list[tuple[str, list[tuple[str, int]]]] = []
    inicio = 0
    ultimo_fim = -1
    for m in _MARCADOR.finditer(resposta):
        par = (m.group(1), int(m.group(2)))
        if grupos and resposta[ultimo_fim : m.start()].strip() == "":
            grupos[-1][1].append(par)
        else:
            afirmacao = resposta[inicio : m.start()].split("\n")[-1].strip(" \t.;:,|")
            if not afirmacao and grupos:
                afirmacao = grupos[-1][0]
            grupos.append((afirmacao, [par]))
        inicio = ultimo_fim = m.end()

    def sustenta(fato: str, tipo: str, tid: int) -> bool:
        if tipo == "doc":
            doc = documentos.get(tid)
            if doc is None:
                return False
            if _e_data(fato):
                return _como_data(fato) in doc.datas
            return _presente(fato, doc.identificacao)
        if _e_data(fato) and _como_data(fato) in datas_trecho.get(tid, frozenset()):
            return True
        if tid in vigencias and _e_data(fato):
            linhas = list(vigencias[tid])
            if _situacao_afirmada(afirmacao_atual) is not None:
                # afirmação de situação: só as linhas dos CRTs e modelos afirmados
                crts = _crts(afirmacao_atual) or {x.crt for x in linhas}
                modelos = _modelos(afirmacao_atual) or {x.modelo for x in linhas}
                linhas = [x for x in linhas if x.crt in crts and x.modelo in modelos]
            datas = {d for x in linhas for d in (x.inicio, x.fim) if d}
            for x in linhas:
                for dd, mm, aa in _datas_da_nota(x.nota):
                    datas.add(date(int(aa), int(mm), int(dd)))
            return _como_data(fato) in datas or _presente(fato, textos.get(tid, ""))
        return _presente(fato, textos.get(tid, ""))

    resultado: list[Conferencia] = []
    afirmacao_atual = ""
    for afirmacao, membros in grupos:
        afirmacao_atual = afirmacao
        fatos = [f for f in fatos_da_afirmacao(afirmacao) if f not in ignorar]
        faltam = [f for f in fatos if not any(sustenta(f, t, i) for t, i in membros)]
        for tipo, tid in membros:
            proprios = list(fatos)
            ausentes = list(faltam)
            if tipo == "fonte" and tid in vigencias:
                sit = _conferir_situacao(afirmacao, vigencias[tid], data_referencia)
                if sit is not None:
                    # as datas da situação já foram conferidas contra a vigência acima
                    proprios += [f for f in sit[0] if not _e_data(f)]
                    ausentes += [f for f in sit[1] if not _e_data(f)]
            resultado.append(
                Conferencia(tid, afirmacao, tuple(proprios), tuple(ausentes), tipo=tipo)
            )
    return resultado


def sem_citacao(resposta: str) -> list[str]:
    """Frases com número, data ou código de regra que nenhum marcador cobre.

    Um marcador cobre o texto da linha até ele; o que vem depois do último marcador da linha (ou a
    linha inteira, se não tiver marcador) está descoberto. Blocos de código, cabeçalhos e
    separadores de tabela são ignorados.
    """
    frases: list[str] = []
    em_codigo = False
    linhas = resposta.splitlines()
    for i, linha in enumerate(linhas):
        if linha.strip().startswith("```"):
            em_codigo = not em_codigo
            continue
        if em_codigo or _SEPARADOR.fullmatch(linha):
            continue
        if i + 1 < len(linhas) and "-" in linhas[i + 1] and _SEPARADOR.fullmatch(linhas[i + 1]):
            continue  # cabeçalho de tabela: rótulo de coluna, não afirmação

        marcadores = list(_MARCADOR.finditer(linha))
        descoberto = linha[marcadores[-1].end() :] if marcadores else linha
        for frase in _FRASE.split(descoberto):
            frase = frase.strip(" \t|")
            if frase and fatos_da_afirmacao(frase):
                frases.append(frase)
    return frases


# SQL para montar as entradas a partir da base (eval e conferência manual)
# o aviso do Portal DF-e traz a data no cabeçalho ("Aviso de 12/11/2026"): faz parte dele
SQL_TEXTOS = """
    SELECT id, CASE WHEN tipo_trecho = 'aviso' THEN caminho_hierarquico || E'\n' || texto
                    ELSE texto END AS texto, vigencia_inicio, vigencia_fim
    FROM trecho WHERE id = ANY(CAST(:ids AS bigint[]))
"""
SQL_DOCUMENTOS = """
    SELECT id, identificador, titulo, versao, data_norma, data_publicacao, vigencia_inicio,
           vigencia_fim
    FROM documento_fonte WHERE id = ANY(CAST(:ids AS bigint[]))
"""


def meta_documento(r: Any) -> MetaDocumento:
    """Linha de SQL_DOCUMENTOS -> MetaDocumento."""
    return MetaDocumento(
        identificacao=" ".join(x for x in (r.identificador, r.titulo, r.versao) if x),
        datas=frozenset(
            d for d in (r.data_norma, r.data_publicacao, r.vigencia_inicio, r.vigencia_fim) if d
        ),
    )


SQL_VIGENCIAS = """
    SELECT r.trecho_id, rv.crt, rv.modelo, rv.situacao, rv.vigencia_inicio, rv.vigencia_fim,
           rv.nota
    FROM regra_validacao r JOIN regra_vigencia rv ON rv.regra_validacao_id = r.id
    WHERE r.trecho_id = ANY(CAST(:ids AS bigint[]))
"""
