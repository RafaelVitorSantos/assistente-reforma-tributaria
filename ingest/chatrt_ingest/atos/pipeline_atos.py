"""Atos Conjuntos RFB/CGIBS: texto compilado por dispositivo + camada LEGAL de obrigatoriedade.

- O ato alterado (AC 4/2026) é gravado COMPILADO: cada dispositivo vale de
  [publicação do ato, publicação do alterador) e a nova redação (AC 7/2026, bloco "(NR)") de
  [publicação do alterador, ∞). Dispositivo revogado termina na publicação do revogador.
- O ato alterador também é gravado como documento próprio (os seus artigos).
- `obrigatoriedade_emissao` (ADR 0006): mapeamento CURADO dispositivo -> (modelo, CRT, condição,
  início). Cada linha aponta para a redação (trecho) que a fundamenta, e a pergunta "qual a
  obrigatoriedade na data D" filtra pelo trecho vigente em D. Assim a resposta muda com a data de
  referência (rt-003 / rt-004). Antes de gravar, confere-se que o trecho contém a data mapeada.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import Connection, Engine, text

from chatrt_ingest.parsers.ato_pdf import (
    AtoParseado,
    DispositivoAto,
    parse_ato,
    romano,
    texto_pdf,
)
from chatrt_ingest.visao_geral import data_por_extenso, ler_data_extenso

log = logging.getLogger(__name__)
# entra no hash: mudou o mapeamento, muda o documento (2026-11-30: ementa e data da norma, ADR 0020)
VERSAO_PIPELINE = "2026-11-30"
ORGAO = "RFB / CGIBS"


@dataclass(frozen=True)
class FonteAto:
    sigla: str  # identificador: "Ato Conjunto RFB/CGIBS 4/2026"
    arquivo: str  # nome em data/raw/atos/
    url: str
    publicacao: date  # DOU (os atos entram em vigor na publicação)
    altera: str | None = None


AC4 = FonteAto(
    "Ato Conjunto RFB/CGIBS 4/2026",
    "ac4_2026.pdf",
    "https://www.cgibs.gov.br/upload/arquivos/202607/31091735-20260730-16h30-ato-conjunto-rfb-cgibs-na-c2-ba-4-260731-090909.pdf",
    date(2026, 7, 31),
)
AC7 = FonteAto(
    "Ato Conjunto RFB/CGIBS 7/2026",
    "ac7_2026.pdf",
    "https://www.cgibs.gov.br/upload/arquivos/202611/13061456-ato-conjunto-7-rfb-cgibs-alteracao-ato-4.pdf",
    date(2026, 11, 13),
    altera=AC4.sigla,
)
CATALOGO_ATOS = (AC4, AC7)


@dataclass(frozen=True)
class Obrigatoriedade:
    chave: str  # dispositivo do ato compilado
    redacao: FonteAto  # qual redação fundamenta (AC 4 original ou a dada pelo AC 7)
    modelos: tuple[int, ...]
    crts: tuple[int, ...]
    condicao: str  # geral | monofasica | nao_contribuinte_icms
    inicio: date
    confere: str  # o texto do trecho precisa conter isto


# CRT 1, 2 e 4 = optantes pelo Simples (CRT 2 e MEI continuam optantes; especialista, 28/11/2026).
# Simples + monofásica e Simples + não contribuinte do ICMS: ver COMBINACOES_SIMPLES.
OBRIGATORIEDADE = (
    Obrigatoriedade(
        "art1.inc1", AC4, (55,), (3,), "geral", date(2026, 8, 3), "3 de agosto de 2026"
    ),
    Obrigatoriedade(
        "art1.inc2", AC4, (65,), (3,), "geral", date(2026, 8, 3), "3 de agosto de 2026"
    ),
    Obrigatoriedade(
        "art1.par1", AC4, (55, 65), (1, 2, 4), "geral", date(2027, 1, 1), "1º de janeiro de 2027"
    ),
    Obrigatoriedade(
        "art1.par1.inc2", AC7, (55, 65), (1, 2, 4), "geral", date(2027, 3, 1), "1º de março de 2027"
    ),
    Obrigatoriedade(
        "art1.par2", AC4, (55,), (3,), "monofasica", date(2027, 1, 1), "1º de janeiro de 2027"
    ),
    Obrigatoriedade(
        "art1.par4",
        AC4,
        (55,),
        (3,),
        "nao_contribuinte_icms",
        date(2026, 12, 1),
        "1º de dezembro de 2026",
    ),
)


# Simples (§ 1º) x exceções do caput (§ 2º monofásica, § 4º não contribuinte do ICMS): o ato não
# diz qual prevalece. Decisão do especialista (28/11/2026): NÃO escolher. Datas diferentes -> linha
# 'incerta', sem início, com as candidatas em metadados. Datas iguais -> 'definida' (não há o que
# escolher), com os dois dispositivos em metadados. Busca em 28/11/2026: RFB e CGIBS não publicaram
# Perguntas e Respostas sobre o cronograma; as notícias do CGIBS de 01/08/2026 (tabela do
# cronograma) e 06/08/2026 (adiamento das validações) não tratam da combinação.
@dataclass(frozen=True)
class CombinacaoSimples:
    condicao: str
    excecao: Obrigatoriedade  # § 2º ou § 4º (CRT 3, modelo 55)


COMBINACOES_SIMPLES = tuple(
    CombinacaoSimples(o.condicao, o) for o in OBRIGATORIEDADE if o.condicao != "geral"
)
REDACOES_SIMPLES = tuple(o for o in OBRIGATORIEDADE if o.crts == (1, 2, 4))
MOTIVO_INCERTA = (
    "O § 1º (Simples Nacional) e o § {par} (exceção do caput) dão datas diferentes e o ato não diz "
    "qual prevalece. Sem Perguntas e Respostas oficiais (busca em 28/11/2026). Postura "
    "conservadora: preparar-se para a data mais cedo."
)


@dataclass
class ResumoAtos:
    documentos: dict[str, int] = field(default_factory=dict)
    trechos: int = 0
    obrigatoriedades: int = 0
    pulado: bool = False
    avisos: list[str] = field(default_factory=list)


@dataclass
class _Trecho:
    d: DispositivoAto
    inicio: date
    fim: date | None
    ordem: int
    metadados: dict[str, Any]
    alterado_por: str | None = None
    anterior: str | None = None  # chave do trecho anterior (mesma chave, redação anterior)


def _contexto(chave: str, textos: dict[str, str]) -> str | None:
    """Texto dos dispositivos ancestrais (caput do artigo, caput do inciso…), na redação usada."""
    partes = chave.split(".")
    anc = [
        textos[".".join(partes[:i])]
        for i in range(1, len(partes))
        if ".".join(partes[:i]) in textos
    ]
    return " › ".join(t[:300] for t in anc) or None


def compilar(
    alterado: AtoParseado,
    fonte: FonteAto,
    alterador: AtoParseado | None,
    fonte_alt: FonteAto | None,
) -> list[_Trecho]:
    novos = {d.chave: d for d in (alterador.nova_redacao if alterador else [])}
    revogados: set[str] = set()
    if alterador is not None:
        revogados = _revogacoes(alterador)
    pub_alt = fonte_alt.publicacao if fonte_alt else None
    trechos: list[_Trecho] = []
    ordem_de: dict[str, int] = {}
    for i, d in enumerate(alterado.dispositivos):
        ordem_de[d.chave] = i * 10
        fim = pub_alt if (d.chave in novos or d.chave in revogados) else None
        meta: dict[str, Any] = {"rotulo": d.rotulo, "redacao": "original"}
        if d.chave in novos and fonte_alt:
            meta["redacao_alterada_por"] = fonte_alt.sigla
        if d.chave in revogados and fonte_alt:
            meta["revogado_por"] = fonte_alt.sigla
        trechos.append(_Trecho(d, fonte.publicacao, fim, i * 10, meta))
    if alterador is not None and fonte_alt is not None:
        ultima = 0
        for d in alterador.nova_redacao:
            ordem = ordem_de.get(d.chave, ultima + 1)
            ultima = ordem
            trechos.append(
                _Trecho(
                    d,
                    fonte_alt.publicacao,
                    None,
                    ordem,
                    {"rotulo": d.rotulo, "redacao_dada_por": fonte_alt.sigla},
                    alterado_por=fonte_alt.sigla,
                    anterior=d.chave if d.chave in ordem_de else None,
                )
            )
    # contexto: ancestrais na redação vigente no início de cada trecho
    for t in trechos:
        textos = {
            x.d.chave: x.d.texto
            for x in trechos
            if x.inicio <= t.inicio and (x.fim is None or x.fim > t.inicio)
        }
        t.metadados["contexto"] = _contexto(t.d.chave, textos)
    return trechos


def _revogacoes(alterador: AtoParseado) -> set[str]:
    """'Fica revogado o item 3 da alínea “b” do inciso XVII do caput do art. 1º' -> chave."""
    out: set[str] = set()
    for d in alterador.dispositivos:
        m = re.search(
            r"revogad[oa]s?\s+o\s+item\s+(\d+)\s+da\s+al[íi]nea\s+[“\"]?([a-z])[”\"]?\s+do\s+inciso\s+"
            r"([IVXLC]+)\s+do\s+caput\s+do\s+art\.\s*(\d+)",
            d.texto,
        )
        if m:
            out.add(f"art{m.group(4)}.inc{romano(m.group(3))}.al{m.group(2)}.item{m.group(1)}")
    return out


def _doc(
    conn: Connection,
    fonte: FonteAto,
    ato: AtoParseado,
    versao: str,
    hash_: str,
    meta: dict[str, Any],
) -> int:
    doc_id = int(
        conn.execute(
            text("""
            INSERT INTO documento_fonte (tipo, identificador, versao, titulo, orgao, url_oficial,
                data_norma, data_publicacao, vigencia_inicio, hash_conteudo, status, metadados)
            VALUES ('ato', :i, :v, :t, :o, :u, :dn, :p, :p, :h, 'ativo', CAST(:m AS jsonb))
            RETURNING id"""),
            {
                "i": fonte.sigla,
                "v": versao,
                "t": (
                    f"Ato Conjunto {ato.orgao} nº {ato.numero}, de {ato.data_extenso}: {ato.ementa}"
                ),
                "o": ORGAO,
                "u": fonte.url,
                "dn": ler_data_extenso(ato.data_extenso),
                "p": fonte.publicacao,
                "h": hash_,
                "m": json.dumps(meta, ensure_ascii=False),
            },
        ).scalar_one()
    )
    if ato.ementa:
        data_norma = ler_data_extenso(ato.data_extenso)
        conn.execute(
            text("""
            INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico, tipo_trecho,
                ordem, contexto, texto, vigencia_inicio, metadados)
            VALUES (:d, 'ementa', 'ementa', 'ementa', -2, :ctx, :t, :vi, '{}')
            """),
            {
                "d": doc_id,
                "ctx": (
                    f"Ato Conjunto {ato.orgao} nº {ato.numero}, de {data_por_extenso(data_norma)}"
                    if data_norma
                    else None
                ),
                "t": ato.ementa,
                "vi": fonte.publicacao,
            },
        )
    return doc_id


def _inserir_trechos(
    conn: Connection, doc_id: int, sigla: str, trechos: list[_Trecho], ids_docs: dict[str, int]
) -> dict[tuple[str, date], int]:
    ids: dict[tuple[str, date], int] = {}
    for t in sorted(trechos, key=lambda x: (x.inicio, x.ordem)):
        anterior = None
        if t.anterior is not None:
            anterior = next(
                (v for (c, ini), v in ids.items() if c == t.anterior and ini < t.inicio), None
            )
        ids[(t.d.chave, t.inicio)] = conn.execute(
            text("""
            INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico, tipo_trecho,
                ordem, contexto, texto, vigencia_inicio, vigencia_fim, alterado_por_id,
                versao_anterior_id, metadados, busca_padrao)
            VALUES (:d, :c, :cam, :tipo, :o, :ctx, :t, :vi, :vf, :alt, :ant, CAST(:m AS jsonb),
                true)
            RETURNING id"""),
            {
                "d": doc_id,
                "c": t.d.chave,
                "cam": f"{sigla} > {t.d.caminho}",
                "tipo": t.d.tipo,
                "o": t.ordem,
                "ctx": t.metadados.pop("contexto", None),
                "t": t.d.texto,
                "vi": t.inicio,
                "vf": t.fim,
                "alt": ids_docs.get(t.alterado_por) if t.alterado_por else None,
                "ant": anterior,
                "m": json.dumps(t.metadados, ensure_ascii=False),
            },
        ).scalar_one()
    return ids


def ingerir_atos(
    engine: Engine, conteudos: dict[str, bytes], *, forcar: bool = False
) -> ResumoAtos:
    """`conteudos`: sigla -> bytes do PDF oficial, para AC 4 e AC 7."""
    resumo = ResumoAtos()
    atos = {f.sigla: parse_ato(texto_pdf(conteudos[f.sigla])) for f in CATALOGO_ATOS}
    for f in CATALOGO_ATOS:
        if atos[f.sigla].numero is None:
            raise ValueError(f"{f.sigla}: título não reconhecido no PDF")
    h4 = hashlib.sha256(conteudos[AC4.sigla] + conteudos[AC7.sigla] + VERSAO_PIPELINE.encode())
    h7 = hashlib.sha256(conteudos[AC7.sigla] + VERSAO_PIPELINE.encode())
    with engine.begin() as conn:
        existente = conn.execute(
            text("SELECT id FROM documento_fonte WHERE identificador = :i AND hash_conteudo = :h"),
            {"i": AC4.sigla, "h": h4.hexdigest()},
        ).first()
        if existente and not forcar:
            resumo.pulado = True
            return resumo
        _apagar(conn)
        id7 = _doc(
            conn,
            AC7,
            atos[AC7.sigla],
            AC7.publicacao.isoformat(),
            h7.hexdigest(),
            {"altera": AC4.sigla},
        )
        id4 = _doc(
            conn,
            AC4,
            atos[AC4.sigla],
            AC7.publicacao.isoformat(),
            h4.hexdigest(),
            {"compilado_ate": AC7.sigla, "alterado_por": [AC7.sigla]},
        )
        resumo.documentos = {AC4.sigla: id4, AC7.sigla: id7}
        ids_docs = {AC4.sigla: id4, AC7.sigla: id7}
        comp = compilar(atos[AC4.sigla], AC4, atos[AC7.sigla], AC7)
        ids4 = _inserir_trechos(conn, id4, AC4.sigla, comp, ids_docs)
        proprios = [
            _Trecho(d, AC7.publicacao, None, i * 10, {"rotulo": d.rotulo})
            for i, d in enumerate(atos[AC7.sigla].dispositivos)
        ]
        for t in proprios:
            t.metadados["contexto"] = None
        _inserir_trechos(conn, id7, AC7.sigla, proprios, ids_docs)
        resumo.trechos = len(comp) + len(proprios)
        textos = {k: t.d.texto for t in comp for k in [(t.d.chave, t.inicio)]}
        linhas = []
        for o in OBRIGATORIEDADE:
            chave = (o.chave, o.redacao.publicacao)
            if chave not in ids4:
                raise ValueError(
                    f"obrigatoriedade: trecho {o.chave} ({o.redacao.sigla}) não existe"
                )
            if o.confere not in textos[chave]:
                raise ValueError(
                    f"obrigatoriedade: {o.chave} ({o.redacao.sigla}) não contém '{o.confere}'"
                )
            for modelo in o.modelos:
                for crt in o.crts:
                    linhas.append(
                        {
                            "d": id4,
                            "t": ids4[chave],
                            "m": modelo,
                            "c": crt,
                            "cond": o.condicao,
                            "i": o.inicio,
                        }
                    )
        for li in linhas:
            li.update(s="definida", p="dia", meta="{}")
        linhas += _linhas_simples_x_excecoes(id4, ids4)
        conn.execute(
            text("""INSERT INTO obrigatoriedade_emissao (documento_id, trecho_id, modelo, crt,
                condicao, situacao, vigencia_inicio, precisao, metadados)
                VALUES (:d, :t, :m, :c, :cond, :s, :i, :p, CAST(:meta AS jsonb))"""),
            linhas,
        )
        resumo.obrigatoriedades = len(linhas)
    return resumo


_APAGAR_ATOS = (
    """DELETE FROM obrigatoriedade_emissao WHERE documento_id IN
       (SELECT id FROM documento_fonte WHERE tipo = 'ato' AND identificador = ANY(:s))""",
    """UPDATE trecho SET versao_anterior_id = NULL WHERE documento_id IN
       (SELECT id FROM documento_fonte WHERE tipo = 'ato' AND identificador = ANY(:s))""",
    """DELETE FROM trecho WHERE documento_id IN
       (SELECT id FROM documento_fonte WHERE tipo = 'ato' AND identificador = ANY(:s))""",
    """DELETE FROM documento_fonte
       WHERE tipo = 'ato' AND identificador = ANY(:s) AND somente_metadados = false""",
)


def _apagar(conn: Connection) -> None:
    siglas = [f.sigla for f in CATALOGO_ATOS]
    for sql in _APAGAR_ATOS:
        conn.execute(text(sql), {"s": siglas})


def _linhas_simples_x_excecoes(id4: int, ids4: dict[tuple[str, date], int]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for simples in REDACOES_SIMPLES:
        t_simples = ids4[(simples.chave, simples.redacao.publicacao)]
        for comb in COMBINACOES_SIMPLES:
            exc = comb.excecao
            t_exc = ids4[(exc.chave, exc.redacao.publicacao)]
            candidatas = [
                {
                    "dispositivo": f"{simples.redacao.sigla}, {_rotulo(simples.chave)}",
                    "trecho_id": t_simples,
                    "inicio": simples.inicio.isoformat(),
                },
                {
                    "dispositivo": f"{exc.redacao.sigla}, {_rotulo(exc.chave)}",
                    "trecho_id": t_exc,
                    "inicio": exc.inicio.isoformat(),
                },
            ]
            iguais = simples.inicio == exc.inicio
            meta: dict[str, Any] = {"candidatas": candidatas}
            if iguais:
                meta["nota"] = "os dois dispositivos dão a mesma data: não há o que escolher"
            else:
                meta["motivo"] = MOTIVO_INCERTA.format(par=_rotulo(exc.chave).split()[-1])
                meta["mais_cedo"] = min(simples.inicio, exc.inicio).isoformat()
            for modelo in exc.modelos:
                for crt in simples.crts:
                    out.append(
                        {
                            "d": id4,
                            "t": t_simples,
                            "m": modelo,
                            "c": crt,
                            "cond": comb.condicao,
                            "s": "definida" if iguais else "incerta",
                            "i": simples.inicio if iguais else None,
                            "p": "dia" if iguais else None,
                            "meta": json.dumps(meta, ensure_ascii=False),
                        }
                    )
    return out


def _rotulo(chave: str) -> str:
    """'art1.par1.inc2' -> 'art. 1º, § 1º, II'."""
    partes = []
    for p in chave.split("."):
        if p.startswith("art"):
            partes.append(f"art. {p[3:]}º")
        elif p.startswith("par"):
            partes.append(f"§ {p[3:]}º")
        elif p.startswith("inc"):
            partes.append(_ROMANOS_INV[int(p[3:])])
    return ", ".join(partes)


_ROMANOS_INV = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI"}


def obrigatoriedade_em(
    conn: Connection, data_ref: date, modelo: int, crt: int, condicao: str = "geral"
) -> list[dict[str, Any]]:
    """Linhas da camada legal segundo a redação vigente em `data_ref` (consulta usada pelo chat)."""
    return [
        dict(r._mapping)
        for r in conn.execute(
            text("""
            SELECT o.vigencia_inicio AS obrigatoria_desde, o.condicao, o.situacao, o.metadados,
                   t.id AS trecho_id,
                   t.caminho_hierarquico, t.vigencia_inicio AS redacao_desde,
                   t.vigencia_fim AS redacao_ate
            FROM obrigatoriedade_emissao o JOIN trecho t ON t.id = o.trecho_id
            WHERE o.modelo = :m AND o.crt = :c AND o.condicao = :cond
              AND t.vigencia @> CAST(:d AS date)
            ORDER BY o.vigencia_inicio NULLS LAST"""),
            {"m": modelo, "c": crt, "cond": condicao, "d": data_ref},
        )
    ]
