"""Avisos do Portal DF-e: ingestão como fonte citável e efeito na vigência das regras (ADR 0019).

Camada de precedência técnica (da mais alta para a mais baixa):
    ato ou aviso que adia/suspende > observação da regra > cronograma > histórico/derivada

`aplicar_avisos` roda depois do cálculo de vigência das NTs e ANTES da precedência entre NTs (o
encerramento de uma regra pela NT que prevalece usa a data já adiada). Para a base já calculada,
também move os encerramentos por precedência que apontam para a versão adiada.

Um adiamento só move datas para frente: linha com início igual ou posterior à nova data não muda.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import Connection, Engine, text

from chatrt_ingest.avisos.parser import URL_AVISOS_NFE, Aviso
from chatrt_ingest.fontes.portal_nfe import chave_versao

log = logging.getLogger(__name__)
ARQUIVO_EFEITOS = Path(__file__).with_name("efeitos.yaml")
# aviso recente sem efeito curado que fala de produção/adiamento de NT: curadoria pendente
# "NT_2026.008" (nome do arquivo, como no aviso 3022) e "Notas Técnicas" também contam
_RX_PEDE_CURADORIA = re.compile(
    r"\b(?:NTs?(?![a-z])|Notas?\s+T[ée]cnicas?).*\b(postergad|adiad|suspens|produ[çc][ãa]o)",
    re.I | re.S,
)
INICIO_CURADORIA = date(2026, 1, 1)


@dataclass(frozen=True)
class Efeito:
    nt: str
    versao: str
    efeito: str  # "adia" | "suspende" | "incerto" (curadoria automática sem concordância)
    de: date | None
    para: date | None


@dataclass
class ResumoAvisos:
    novos: list[str] = field(default_factory=list)
    existentes: int = 0
    pendentes_curadoria: list[str] = field(default_factory=list)
    # os mesmos avisos, para a curadoria automática (ADR 0026)
    avisos_pendentes: list[Aviso] = field(default_factory=list)


@dataclass
class ResumoAplicacao:
    linhas_regra: int = 0
    linhas_precedencia: int = 0
    documentos_nt: int = 0
    por_nt: dict[str, int] = field(default_factory=dict)


def identificador(aviso_id: str) -> str:
    return f"Aviso Portal DF-e {aviso_id}"


def carregar_efeitos(arquivo: Path = ARQUIVO_EFEITOS) -> dict[str, list[Efeito]]:
    dados = yaml.safe_load(arquivo.read_text(encoding="utf-8")) or {}
    saida: dict[str, list[Efeito]] = {}
    for id_, info in (dados.get("avisos") or {}).items():
        saida[str(id_)] = [
            Efeito(e["nt"], str(e["versao"]), e["efeito"], e.get("de"), e.get("para"))
            for e in info.get("efeitos") or []
        ]
    return saida


def _resumo_efeitos(aviso: Aviso, efeitos: list[Efeito]) -> str | None:
    if not efeitos:
        return None
    partes = []
    for e in efeitos:
        if e.efeito == "adia" and e.para:
            de = f" de {e.de:%d/%m/%Y}" if e.de else ""
            partes.append(f"{e.nt} v{e.versao}: produção adiada{de} para {e.para:%d/%m/%Y}")
        elif e.efeito == "incerto":
            partes.append(f"{e.nt} v{e.versao}: produção possivelmente alterada (a conferir)")
        else:
            partes.append(f"{e.nt} v{e.versao}: produção suspensa")
    return f"Aviso do Portal DF-e (SVRS) de {aviso.data:%d/%m/%Y}. Efeito: " + "; ".join(partes)


def ingerir_avisos(
    engine: Engine, avisos: list[Aviso], efeitos: dict[str, list[Efeito]] | None = None
) -> ResumoAvisos:
    efeitos = carregar_efeitos() if efeitos is None else efeitos
    resumo = ResumoAvisos()
    with engine.begin() as conn:
        automaticos = {
            r.chave
            for r in conn.execute(
                text("""SELECT chave FROM curadoria_automatica
                        WHERE tipo = 'aviso' AND desfeita_em IS NULL""")
            )
        }
        for a in sorted(avisos, key=lambda x: (x.data, int(x.id))):
            ident = identificador(a.id)
            hash_ = hashlib.sha256(a.texto.encode("utf-8")).hexdigest()
            ja = conn.execute(
                text(
                    "SELECT id FROM documento_fonte WHERE identificador = :i AND hash_conteudo = :h"
                ),
                {"i": ident, "h": hash_},
            ).first()
            if (
                a.id not in efeitos
                and a.id not in automaticos
                and a.data >= INICIO_CURADORIA
                and _RX_PEDE_CURADORIA.search(a.texto)
            ):
                resumo.pendentes_curadoria.append(f"{a.id} ({a.data:%d/%m/%Y}): {a.titulo}")
                resumo.avisos_pendentes.append(a)
            ef = efeitos.get(a.id, [])
            if ja:
                resumo.existentes += 1
                doc_id = int(ja.id)
                trecho_id = conn.execute(
                    text("""SELECT id FROM trecho
                            WHERE documento_id = :d AND chave_dispositivo = 'aviso'"""),
                    {"d": doc_id},
                ).scalar_one()
                _sincronizar_efeitos(conn, doc_id, int(trecho_id), a, ef)
                continue
            versoes = conn.execute(
                text("SELECT count(*) FROM documento_fonte WHERE identificador = :i"), {"i": ident}
            ).scalar_one()
            doc_id = int(
                conn.execute(
                    text("""
                    INSERT INTO documento_fonte (tipo, identificador, versao, titulo, orgao,
                        url_oficial, data_norma, data_publicacao, vigencia_inicio, hash_conteudo,
                        metadados)
                    VALUES ('aviso', :i, :v, :t, :o, :u, :d, :d, :d, :h, CAST(:m AS jsonb))
                    RETURNING id
                    """),
                    {
                        "i": ident,
                        "v": f"{a.data}" + (f".{versoes + 1}" if versoes else ""),
                        "t": a.titulo,
                        "o": f"{a.autor} (Portal DF-e SVRS)" if a.autor else "Portal DF-e SVRS",
                        "u": a.url,
                        "d": a.data,
                        "h": hash_,
                        "m": json.dumps(
                            {"id_portal": a.id, "autor": a.autor, "pagina": URL_AVISOS_NFE},
                            ensure_ascii=False,
                        ),
                    },
                ).scalar_one()
            )
            # texto do aviso mudou: os efeitos da curadoria automática acompanham a versão nova
            conn.execute(
                text("""INSERT INTO aviso_efeito (documento_id, nt_identificador, nt_versao,
                            efeito, data_anterior, data_nova, observacao, origem)
                        SELECT :d, nt_identificador, nt_versao, efeito, data_anterior, data_nova,
                               observacao, 'automatica'
                        FROM aviso_efeito ae JOIN documento_fonte df ON df.id = ae.documento_id
                        WHERE df.identificador = :i AND df.status = 'ativo'
                          AND ae.origem = 'automatica'
                        ON CONFLICT DO NOTHING"""),
                {"i": ident, "d": doc_id},
            )
            conn.execute(
                text("""UPDATE documento_fonte SET status = 'substituido'
                        WHERE identificador = :i AND id <> :d AND status = 'ativo'"""),
                {"i": ident, "d": doc_id},
            )
            trecho_id = int(
                conn.execute(
                    text("""
                    INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico,
                        tipo_trecho, ordem, contexto, texto, vigencia_inicio, metadados)
                    VALUES (:d, 'aviso', :c, 'aviso', 0, :ctx, :t, :ini, CAST(:m AS jsonb))
                    RETURNING id
                    """),
                    {
                        "d": doc_id,
                        "c": f"Aviso de {a.data:%d/%m/%Y}",
                        "ctx": _resumo_efeitos(a, ef),
                        "t": a.texto,
                        "ini": a.data,
                        "m": json.dumps({"id_portal": a.id}),
                    },
                ).scalar_one()
            )
            _sincronizar_efeitos(conn, doc_id, trecho_id, a, ef)
            resumo.novos.append(a.id)
    return resumo


def _sincronizar_efeitos(
    conn: Connection, doc_id: int, trecho_id: int, aviso: Aviso, efeitos: list[Efeito]
) -> None:
    """Efeitos do aviso = os do efeitos.yaml (a curadoria pode vir depois da ingestão), mais os da
    curadoria automática (ADR 0026), que o YAML substitui para a mesma NT e versão.

    Remover um efeito do YAML apaga o registro, mas não desfaz datas já movidas: para isso,
    recalcule a vigência das NTs (ADR 0019).
    """
    conn.execute(
        text("""DELETE FROM aviso_efeito WHERE documento_id = :d AND origem = 'yaml'
                AND NOT ((nt_identificador, nt_versao) IN
                    (SELECT * FROM unnest(CAST(:nts AS text[]), CAST(:vs AS text[]))))"""),
        {"d": doc_id, "nts": [e.nt for e in efeitos], "vs": [e.versao for e in efeitos]},
    )
    for e in efeitos:
        conn.execute(
            text("""
            INSERT INTO aviso_efeito (documento_id, trecho_id, nt_identificador, nt_versao, efeito,
                data_anterior, data_nova, origem)
            VALUES (:d, :t, :nt, :v, :e, :de, :para, 'yaml')
            ON CONFLICT (documento_id, nt_identificador, nt_versao) DO UPDATE SET
                trecho_id = EXCLUDED.trecho_id, efeito = EXCLUDED.efeito,
                data_anterior = EXCLUDED.data_anterior, data_nova = EXCLUDED.data_nova,
                origem = 'yaml'
            """),
            {
                "d": doc_id,
                "t": trecho_id,
                "nt": e.nt,
                "v": e.versao,
                "e": e.efeito,
                "de": e.de,
                "para": e.para,
            },
        )
    _atualizar_contexto(conn, doc_id, trecho_id, aviso)


def _atualizar_contexto(conn: Connection, doc_id: int, trecho_id: int, aviso: Aviso) -> None:
    """O resumo dos efeitos (YAML e automáticos) vai no contexto do trecho (busca e embedding):
    mudou, re-embute."""
    todos = [
        Efeito(r.nt_identificador, r.nt_versao, r.efeito, r.data_anterior, r.data_nova)
        for r in conn.execute(
            text("""SELECT nt_identificador, nt_versao, efeito, data_anterior, data_nova
                    FROM aviso_efeito WHERE documento_id = :d ORDER BY id"""),
            {"d": doc_id},
        )
    ]
    conn.execute(
        text("""UPDATE trecho SET contexto = :c, embedding = NULL, embedding_modelo = NULL
                WHERE id = :t AND contexto IS DISTINCT FROM :c"""),
        {"t": trecho_id, "c": _resumo_efeitos(aviso, todos)},
    )


def aplicar_efeitos_automaticos(engine: Engine, aviso: Aviso, efeitos: list[dict[str, Any]]) -> int:
    """Grava os efeitos da curadoria automática (origem 'automatica'). Efeito do YAML para a mesma
    NT e versão prevalece (ON CONFLICT DO NOTHING). As datas mudam no próximo `aplicar_avisos`."""
    from chatrt_ingest.curadoria import data_br

    with engine.begin() as conn:
        doc = conn.execute(
            text("""SELECT d.id, t.id AS trecho_id FROM documento_fonte d
                    JOIN trecho t ON t.documento_id = d.id AND t.chave_dispositivo = 'aviso'
                    WHERE d.identificador = :i AND d.status = 'ativo'"""),
            {"i": identificador(aviso.id)},
        ).first()
        if doc is None:
            return 0
        n = 0
        for e in efeitos:
            n += conn.execute(
                text("""INSERT INTO aviso_efeito (documento_id, trecho_id, nt_identificador,
                            nt_versao, efeito, data_anterior, data_nova, origem)
                        VALUES (:d, :t, :nt, :v, :e, :de, :para, 'automatica')
                        ON CONFLICT (documento_id, nt_identificador, nt_versao) DO NOTHING"""),
                {
                    "d": doc.id,
                    "t": doc.trecho_id,
                    "nt": e["nt"],
                    "v": e["versao"],
                    "e": e["efeito"],
                    "de": data_br(e["de"]),
                    "para": data_br(e["para"]),
                },
            ).rowcount
        _atualizar_contexto(conn, int(doc.id), int(doc.trecho_id), aviso)
    return n


_RX_VERSAO_NA_FONTE = re.compile(r"\bv(\d+\.\d+[a-z]?)\b")


def versao_na_fonte(fonte: str | None) -> str | None:
    """Versão citada na fonte da linha ("histórico de versões v1.01, linha…" -> "1.01")."""
    m = _RX_VERSAO_NA_FONTE.search(fonte or "")
    return m.group(1) if m else None


_RX_DATA_ANTERIOR = re.compile(r"data anterior (\d{2})/(\d{2})/(\d{4})")


def _data_original(vigencia_inicio: date | None, nota: str | None) -> date | None:
    """Data da linha antes de qualquer aviso (a 1ª "data anterior" anotada), ou a atual."""
    m = _RX_DATA_ANTERIOR.search(nota or "")
    return date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else vigencia_inicio


def versao_em_que_a_data_surgiu(
    sequencia: list[tuple[str, str, date | None]], versao_doc: str
) -> str:
    """Linha sem versão na fonte (observação da regra): a data vale para a versão em que surgiu.

    `sequencia` = (versão, situação, data original) da mesma regra x CRT x modelo, em ordem de
    versão. Volta enquanto a versão anterior tiver a mesma situação e data: uma observação herdada
    sem mudança não é da versão adiada (ex.: VC02-14 com 01/09/2026 desde a v1.40).
    """
    versoes = [v for v, _s, _d in sequencia]
    if versao_doc not in versoes:
        return versao_doc
    i = versoes.index(versao_doc)
    while i > 0 and sequencia[i - 1][1:] == sequencia[i][1:]:
        i -= 1
    return versoes[i]


def _sequencia(
    conn: Connection, nt: str, codigo: str, crt: int, modelo: int
) -> list[tuple[str, str, date | None]]:
    linhas = conn.execute(
        text("""
        SELECT d.versao, rv.situacao, rv.vigencia_inicio, rv.nota, rv.aviso_efeito_id
        FROM regra_vigencia rv
        JOIN regra_validacao r ON r.id = rv.regra_validacao_id
        JOIN documento_fonte d ON d.id = r.nt_id
        WHERE d.identificador = :nt AND d.tipo = 'nt' AND r.codigo = :c
          AND rv.crt = :crt AND rv.modelo = :m
        """),
        {"nt": nt, "c": codigo, "crt": crt, "m": modelo},
    ).all()
    seq = [
        (
            x.versao,
            "definida" if x.aviso_efeito_id is not None else x.situacao,
            _data_original(x.vigencia_inicio, x.nota),
        )
        for x in linhas
    ]
    return sorted(seq, key=lambda t: chave_versao(t[0]))


def _efeitos_ativos(conn: Connection) -> list[dict[str, Any]]:
    return [
        dict(r._mapping)
        for r in conn.execute(
            text("""
            SELECT ae.id, ae.nt_identificador, ae.nt_versao, ae.efeito, ae.data_anterior,
                   ae.data_nova, d.data_publicacao AS data_aviso,
                   d.metadados->>'id_portal' AS id_portal
            FROM aviso_efeito ae JOIN documento_fonte d ON d.id = ae.documento_id
            WHERE d.status = 'ativo'
            ORDER BY d.data_publicacao, ae.id
            """)
        )
    ]


# como a linha estava antes do efeito (Desfazer da curadoria automática restaura daqui)
_SNAPSHOT = """antes_do_aviso = jsonb_build_object('situacao', situacao,
    'vigencia_inicio', vigencia_inicio, 'vigencia_fim', vigencia_fim, 'precisao', precisao,
    'fonte', fonte, 'nota', nota, 'aviso_efeito_id', aviso_efeito_id)"""


def _linhas_da_versao(conn: Connection, e: dict[str, Any], para: date | None) -> list[Any]:
    """Linhas `definida` da NT cuja data veio da versão que o aviso afeta."""
    linhas = conn.execute(
        text("""
        SELECT rv.regra_validacao_id AS r, rv.crt, rv.modelo, rv.vigencia_inicio,
               rv.vigencia_fim, rv.fonte, d.versao AS versao_doc, r.codigo
        FROM regra_vigencia rv
        JOIN regra_validacao r ON r.id = rv.regra_validacao_id
        JOIN documento_fonte d ON d.id = r.nt_id
        WHERE d.identificador = :nt AND d.tipo = 'nt' AND rv.situacao = 'definida'
          AND (CAST(:para AS date) IS NULL OR rv.vigencia_inicio < :para)
        """),
        {"nt": e["nt_identificador"], "para": para},
    ).all()
    return [
        x
        for x in linhas
        if (
            versao_na_fonte(x.fonte)
            or versao_em_que_a_data_surgiu(
                _sequencia(conn, e["nt_identificador"], x.codigo, x.crt, x.modelo), x.versao_doc
            )
        )
        == e["nt_versao"]
    ]


def _aplicar_incerto(conn: Connection, e: dict[str, Any]) -> int:
    """Curadoria automática sem concordância: as regras da versão ficam `incerta`, nenhuma data muda
    para uma data lida; a anterior fica na nota."""
    fonte = (
        f"aviso Portal DF-e {e['id_portal']} ({e['data_aviso']:%d/%m/%Y}): pode ter alterado a "
        f"produção da {e['nt_identificador']} v{e['nt_versao']} (curadoria automática sem "
        "concordância; confirme na SEFAZ)"
    )
    n = 0
    for x in _linhas_da_versao(conn, e, None):
        conn.execute(
            text(
                f"""UPDATE regra_vigencia SET {_SNAPSHOT}, situacao = 'incerta',
                vigencia_inicio = NULL, precisao = NULL, fonte = :f, aviso_efeito_id = :a,
                nota = concat_ws(' | ', nota, CAST(:n AS text))
                WHERE regra_validacao_id = :r AND crt = :c AND modelo = :m"""  # noqa: S608 (_SNAPSHOT é constante do módulo)
            ),
            {
                "f": fonte,
                "a": e["id"],
                "n": f"data anterior {x.vigencia_inicio:%d/%m/%Y} ({x.fonte})",
                "r": x.r,
                "c": x.crt,
                "m": x.modelo,
            },
        )
        n += 1
    return n


def aplicar_avisos(engine: Engine) -> ResumoAplicacao:
    resumo = ResumoAplicacao()
    with engine.begin() as conn:
        for e in _efeitos_ativos(conn):
            if e["efeito"] == "incerto":
                n = _aplicar_incerto(conn, e)
                resumo.linhas_regra += n
                chave = f"{e['nt_identificador']} v{e['nt_versao']}"
                resumo.por_nt[chave] = resumo.por_nt.get(chave, 0) + n
                continue
            if e["efeito"] != "adia" or e["data_nova"] is None:
                log.warning("efeito %s de aviso ainda não suportado: %s", e["efeito"], e)
                continue
            para: date = e["data_nova"]
            fonte_aviso = (
                f"aviso Portal DF-e {e['id_portal']} ({e['data_aviso']:%d/%m/%Y}): produção da "
                f"{e['nt_identificador']} v{e['nt_versao']} adiada"
                + (f" de {e['data_anterior']:%d/%m/%Y}" if e["data_anterior"] else "")
                + f" para {para:%d/%m/%Y}"
            )
            n = 0
            for x in _linhas_da_versao(conn, e, para):
                anterior = f"data anterior {x.vigencia_inicio:%d/%m/%Y} ({x.fonte})"
                chave_rv = {"r": x.r, "c": x.crt, "m": x.modelo}
                if x.vigencia_fim is not None and x.vigencia_fim <= para:
                    conn.execute(
                        text(
                            f"""UPDATE regra_vigencia SET {_SNAPSHOT}, situacao = 'sem_efeitos',
                            vigencia_inicio = NULL, vigencia_fim = NULL, precisao = NULL,
                            fonte = :f, aviso_efeito_id = :a,
                            nota = concat_ws(' | ', nota, CAST(:n AS text))
                            WHERE regra_validacao_id = :r AND crt = :c AND modelo = :m"""  # noqa: S608 (_SNAPSHOT é constante do módulo)
                        ),
                        {
                            "f": fonte_aviso,
                            "a": e["id"],
                            "n": f"{anterior}; adiada para depois do fim previsto: sem efeitos",
                            **chave_rv,
                        },
                    )
                else:
                    conn.execute(
                        text(
                            f"""UPDATE regra_vigencia SET {_SNAPSHOT}, vigencia_inicio = :p,
                            precisao = 'dia',
                            fonte = :f, aviso_efeito_id = :a,
                            nota = concat_ws(' | ', nota, CAST(:n AS text))
                            WHERE regra_validacao_id = :r AND crt = :c AND modelo = :m"""  # noqa: S608 (_SNAPSHOT é constante do módulo)
                        ),
                        {"p": para, "f": fonte_aviso, "a": e["id"], "n": anterior, **chave_rv},
                    )
                n += 1
            resumo.linhas_regra += n
            chave = f"{e['nt_identificador']} v{e['nt_versao']}"
            resumo.por_nt[chave] = resumo.por_nt.get(chave, 0) + n

            # encerramentos por precedência que apontam para a versão adiada (base já calculada)
            rotulo = f"prevalece {e['nt_identificador']} v{e['nt_versao']} "
            for x in conn.execute(
                text("""SELECT regra_validacao_id AS r, crt, modelo, vigencia_fim, nota
                        FROM regra_vigencia
                        WHERE strpos(nota, :rot) > 0 AND vigencia_fim IS NOT NULL
                          AND vigencia_fim < :p"""),
                {"rot": rotulo, "p": para},
            ).all():
                antigo = f"a partir de {x.vigencia_fim}"
                nova_nota = x.nota.replace(
                    antigo, f"a partir de {para} (adiada pelo aviso Portal DF-e {e['id_portal']})"
                )
                conn.execute(
                    text("""UPDATE regra_vigencia SET vigencia_fim = :p, nota = :n
                            WHERE regra_validacao_id = :r AND crt = :c AND modelo = :m"""),
                    {"p": para, "n": nova_nota, "r": x.r, "c": x.crt, "m": x.modelo},
                )
                resumo.linhas_precedencia += 1

            # início de vigência da versão da NT (explorador de fontes)
            resumo.documentos_nt += conn.execute(
                text("""UPDATE documento_fonte SET vigencia_inicio = :p,
                        metadados = metadados || jsonb_build_object(
                            'vigencia_inicio_anterior', vigencia_inicio::text,
                            'adiada_por_aviso', CAST(:a AS text))
                        WHERE identificador = :nt AND versao = :v AND tipo = 'nt'
                          AND (vigencia_inicio IS NULL OR vigencia_inicio < :p)"""),
                {"p": para, "a": e["id_portal"], "nt": e["nt_identificador"], "v": e["nt_versao"]},
            ).rowcount
    return resumo
