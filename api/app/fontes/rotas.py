"""Explorador de fontes e painel de citação (PROMPT.md RF1 e RF4; ADR 0018).

- `GET /fontes?data=`: normas e NTs da base, por identificador, com as versões e a situação de
  cada uma na data (vigente, futura, encerrada, revogada, só metadados).
- `GET /fontes/diff?de=&para=`: diferença entre duas versões da mesma NT, dispositivo a
  dispositivo (criado, removido, alterado, com os dois textos).
- `GET /trechos/{id}?data=`: o que o painel lateral mostra ao clicar num chip: texto, norma,
  dispositivo, vigência, link oficial, situação da regra e histórico de redações.

Somente leitura, sobre dados públicos da base.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import text

from app.chat.rotas import hoje

router = APIRouter()

_SQL_FONTES = """
    SELECT d.id, d.tipo, d.identificador, d.versao, d.titulo, d.orgao, d.url_oficial,
           d.data_norma, d.data_publicacao, d.vigencia_inicio, d.vigencia_fim, d.status,
           d.somente_metadados,
           count(t.id) FILTER (WHERE t.busca_padrao) AS trechos,
           count(t.id) FILTER (WHERE t.busca_padrao AND t.vigencia @> CAST(:data AS date))
               AS vigentes
    FROM documento_fonte d LEFT JOIN trecho t ON t.documento_id = d.id
    GROUP BY d.id
    ORDER BY d.tipo, d.identificador, d.data_publicacao NULLS FIRST, d.id
"""


def _chave_natural(identificador: str) -> list[tuple[int, int, str]]:
    """Ordem natural: "Aviso 466" vem antes de "Aviso 3022"; "LC 9/2020" antes de "LC 10/2020"."""
    return [
        (0, int(p), "") if p.isdigit() else (1, 0, p.lower())
        for p in re.split(r"(\d+)", identificador)
        if p
    ]


def _data_mais_recente(g: dict[str, Any]) -> int:
    """Quanto maior, mais recente: data de publicação da versão mais nova; sem data = 0."""
    datas = [v["data_publicacao"] for v in g["versoes"] if v["data_publicacao"]]
    return max(datas).toordinal() if datas else 0


def ordenar_fontes(grupos: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mais recente primeiro; sem data no fim. Empate de data: número maior primeiro.

    Duas passadas (a ordenação é estável): primeiro o identificador em ordem natural decrescente
    ("NT 2026.008" antes de "NT 2026.005"; "Aviso 10" antes de "Aviso 9"), depois a data.
    """
    por_nome = sorted(grupos, key=lambda g: _chave_natural(g["identificador"]), reverse=True)
    return sorted(por_nome, key=_data_mais_recente, reverse=True)


def situacao_versao(r: Any, data_ref: date) -> str:
    """Situação de uma versão na data, pelo que está em vigor na base (não só pelo status)."""
    if r.somente_metadados:
        return "somente_metadados"
    if r.status == "revogado":
        return "revogada"
    if r.tipo != "nt" and r.status == "substituido":
        # lei: versão anterior da coleta (o texto em vigor está na versão ativa). Na NT, cada
        # versão tem a própria janela de vigência, e a situação sai dos trechos em vigor.
        return "substituida"
    if r.vigentes:
        return "vigente"
    if r.vigencia_inicio and r.vigencia_inicio > data_ref:
        return "futura"
    return "encerrada"


@router.get("/fontes")
async def fontes(request: Request, data: date | None = None) -> dict[str, Any]:
    data_ref = data or hoje()
    async with request.app.state.sessionmaker() as s:
        linhas = (await s.execute(text(_SQL_FONTES), {"data": data_ref})).all()
    grupos: dict[str, dict[str, Any]] = {}
    for r in linhas:
        g = grupos.setdefault(
            r.identificador,
            {
                "identificador": r.identificador,
                "tipo": r.tipo,
                "orgao": r.orgao,
                "titulo": r.titulo,
                "versoes": [],
            },
        )
        g["titulo"] = r.titulo or g["titulo"]
        g["versoes"].append(
            {
                "documento_id": r.id,
                "versao": r.versao,
                "data_norma": r.data_norma,
                "data_publicacao": r.data_publicacao,
                "vigencia_inicio": r.vigencia_inicio,
                "vigencia_fim": r.vigencia_fim,
                "status": r.status,
                "situacao": situacao_versao(r, data_ref),
                "trechos": r.trechos,
                "trechos_vigentes": r.vigentes,
                "url_oficial": r.url_oficial,
            }
        )
    lista = ordenar_fontes(list(grupos.values()))
    return {"data_referencia": data_ref, "fontes": lista}


_SQL_DOC = """
    SELECT id, tipo, identificador, versao, data_publicacao, vigencia_inicio, url_oficial
    FROM documento_fonte WHERE id = ANY(CAST(:ids AS bigint[]))
"""

_SQL_DIFF = """
    WITH a AS (SELECT chave_dispositivo AS chave, id, caminho_hierarquico, texto, ordem
               FROM trecho WHERE documento_id = :de AND busca_padrao),
         b AS (SELECT chave_dispositivo AS chave, id, caminho_hierarquico, texto, ordem
               FROM trecho WHERE documento_id = :para AND busca_padrao)
    SELECT coalesce(b.chave, a.chave) AS chave,
           coalesce(b.caminho_hierarquico, a.caminho_hierarquico) AS dispositivo,
           CASE WHEN a.id IS NULL THEN 'criado' WHEN b.id IS NULL THEN 'removido'
                ELSE 'alterado' END AS tipo,
           a.id AS id_anterior, a.texto AS texto_anterior, b.id AS id_novo, b.texto AS texto_novo
    FROM a FULL JOIN b ON a.chave = b.chave
    WHERE a.id IS NULL OR b.id IS NULL OR a.texto IS DISTINCT FROM b.texto
    ORDER BY coalesce(b.ordem, a.ordem), 1
"""

# o cronograma muda em toda versão e não é dispositivo: fica fora do diff
_FORA_DO_DIFF = {"cronograma"}


@router.get("/fontes/diff")
async def diff(
    request: Request, de: int = Query(..., ge=1), para: int = Query(..., ge=1)
) -> dict[str, Any]:
    async with request.app.state.sessionmaker() as s:
        docs = {r.id: r for r in await s.execute(text(_SQL_DOC), {"ids": [de, para]})}
        if de not in docs or para not in docs:
            raise HTTPException(404, "versão não encontrada")
        if docs[de].identificador != docs[para].identificador or docs[de].tipo != "nt":
            raise HTTPException(422, "o diff compara duas versões da mesma NT")
        linhas = (await s.execute(text(_SQL_DIFF), {"de": de, "para": para})).all()

    def doc(r: Any) -> dict[str, Any]:
        return {
            "documento_id": r.id,
            "identificador": r.identificador,
            "versao": r.versao,
            "data_publicacao": r.data_publicacao,
            "vigencia_inicio": r.vigencia_inicio,
            "url_oficial": r.url_oficial,
        }

    diferencas = [dict(r._mapping) for r in linhas if r.chave not in _FORA_DO_DIFF]
    contagem = {
        t: sum(1 for d in diferencas if d["tipo"] == t) for t in ("criado", "alterado", "removido")
    }
    return {
        "de": doc(docs[de]),
        "para": doc(docs[para]),
        "contagem": contagem,
        "diferencas": diferencas,
    }


_SQL_TRECHO = """
    SELECT t.id, t.documento_id, t.chave_dispositivo, t.caminho_hierarquico, t.tipo_trecho, t.texto,
           t.contexto, t.vigencia_inicio, t.vigencia_fim, t.metadados->>'redacao' AS redacao,
           d.tipo, d.identificador, d.versao, d.titulo, d.orgao, d.url_oficial, d.data_publicacao,
           d.data_norma, d.vigencia_inicio AS doc_vigencia_inicio, d.status,
           a.identificador AS alterado_por
    FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
    LEFT JOIN documento_fonte a ON a.id = t.alterado_por_id
    WHERE t.id = :id
"""

_SQL_HISTORICO = """
    SELECT t.id, d.versao, t.vigencia_inicio, t.vigencia_fim, t.texto,
           t.metadados->>'redacao' AS redacao, a.identificador AS alterado_por
    FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
    LEFT JOIN documento_fonte a ON a.id = t.alterado_por_id
    WHERE d.identificador = :i AND t.chave_dispositivo = :c
      AND (d.tipo = 'nt' OR d.status = 'ativo')
    ORDER BY t.vigencia_inicio, d.data_publicacao NULLS FIRST, t.id
"""

_SQL_REGRA = """
    SELECT r.codigo, r.metadados, rv.crt, rv.modelo, rv.situacao, rv.vigencia_inicio,
           rv.vigencia_fim, rv.precisao, rv.nota, ae.trecho_id AS aviso_trecho_id,
           a.data_publicacao AS aviso_data, a.url_oficial AS aviso_url
    FROM regra_validacao r JOIN regra_vigencia rv ON rv.regra_validacao_id = r.id
    LEFT JOIN aviso_efeito ae ON ae.id = rv.aviso_efeito_id
    LEFT JOIN documento_fonte a ON a.id = ae.documento_id
    WHERE r.trecho_id = :id
    ORDER BY rv.modelo, rv.crt
"""


@router.get("/trechos/{trecho_id}")
async def trecho(request: Request, trecho_id: int, data: date | None = None) -> dict[str, Any]:
    data_ref = data or hoje()
    async with request.app.state.sessionmaker() as s:
        t = (await s.execute(text(_SQL_TRECHO), {"id": trecho_id})).first()
        if t is None:
            raise HTTPException(404, "trecho não encontrado")
        historico = (
            await s.execute(text(_SQL_HISTORICO), {"i": t.identificador, "c": t.chave_dispositivo})
        ).all()
        regra = (await s.execute(text(_SQL_REGRA), {"id": trecho_id})).all()
    vigente = t.vigencia_inicio <= data_ref and (
        t.vigencia_fim is None or data_ref < t.vigencia_fim
    )
    corpo: dict[str, Any] = {
        "id": t.id,
        "data_referencia": data_ref,
        "vigente_na_data": vigente,
        "documento": {
            "documento_id": t.documento_id,
            "tipo": t.tipo,
            "identificador": t.identificador,
            "versao": t.versao,
            "titulo": t.titulo,
            "orgao": t.orgao,
            "data_norma": t.data_norma,
            "data_publicacao": t.data_publicacao,
            "vigencia_inicio": t.doc_vigencia_inicio,
            "status": t.status,
            "url_oficial": t.url_oficial,
        },
        "dispositivo": t.caminho_hierarquico,
        "chave": t.chave_dispositivo,
        "tipo_trecho": t.tipo_trecho,
        "texto": t.texto,
        "contexto": t.contexto,
        "vigencia": {"inicio": t.vigencia_inicio, "fim": t.vigencia_fim},
        "redacao": t.redacao,
        "alterado_por": t.alterado_por,
        "historico": [
            {
                "id": h.id,
                "versao": h.versao,
                "vigencia": {"inicio": h.vigencia_inicio, "fim": h.vigencia_fim},
                "redacao": h.redacao,
                "alterado_por": h.alterado_por,
                "texto": h.texto,
                "igual_anterior": i > 0 and h.texto == historico[i - 1].texto,
                "atual": h.id == t.id,
            }
            for i, h in enumerate(historico)
        ],
    }
    if regra:
        meta = regra[0].metadados or {}
        corpo["regra"] = {
            "codigo": regra[0].codigo,
            "situacoes": [
                {
                    "modelo": r.modelo,
                    "crt": r.crt,
                    "situacao": r.situacao,
                    "inicio": r.vigencia_inicio,
                    "fim": r.vigencia_fim,
                    "precisao": r.precisao,
                    "nota": r.nota,
                    "aviso": (
                        {"trecho_id": r.aviso_trecho_id, "data": r.aviso_data, "url": r.aviso_url}
                        if r.aviso_trecho_id
                        else None
                    ),
                }
                for r in regra
            ],
            "alertas": meta.get("alertas", []),
            "precedencia": meta.get("precedencia"),
            "removida_por": meta.get("removida_por"),
        }
    return corpo


_SQL_DOCUMENTO = """
    SELECT id, tipo, identificador, versao, titulo, orgao, url_oficial, data_norma,
           data_publicacao, vigencia_inicio, vigencia_fim, status, somente_metadados
    FROM documento_fonte WHERE id = :id
"""
_SQL_VERSOES_DOC = """
    SELECT id, versao, data_publicacao, vigencia_inicio, status
    FROM documento_fonte WHERE identificador = :i AND NOT somente_metadados
    ORDER BY data_publicacao NULLS FIRST, id
"""


@router.get("/documentos/{documento_id}")
async def documento(request: Request, documento_id: int) -> dict[str, Any]:
    """Painel do chip [[doc:ID]]: os metadados que a citação sustenta (ADR 0021)."""
    async with request.app.state.sessionmaker() as s:
        d = (await s.execute(text(_SQL_DOCUMENTO), {"id": documento_id})).first()
        if d is None:
            raise HTTPException(404, "documento não encontrado")
        versoes = (await s.execute(text(_SQL_VERSOES_DOC), {"i": d.identificador})).all()
    return {
        "id": d.id,
        "tipo": d.tipo,
        "identificador": d.identificador,
        "versao": d.versao,
        "titulo": d.titulo,
        "orgao": d.orgao,
        "url_oficial": d.url_oficial,
        "data_norma": d.data_norma,
        "data_publicacao": d.data_publicacao,
        "vigencia_inicio": d.vigencia_inicio,
        "vigencia_fim": d.vigencia_fim,
        "status": d.status,
        # nas leis as "versões" são coletas: só NT e tabela listam versões
        "versoes": [
            {
                "id": v.id,
                "versao": v.versao,
                "data_publicacao": v.data_publicacao,
                "vigencia_inicio": v.vigencia_inicio,
                "status": v.status,
                "atual": v.id == d.id,
            }
            for v in versoes
        ]
        if d.tipo in ("nt", "tabela")
        else [],
    }


@router.get("/fontes/nt")
async def situacao_da_nt(
    request: Request, identificador: str, data: date | None = None, versao: str | None = None
) -> dict[str, Any]:
    """Versões de uma NT, a versão que vale na data e o cronograma por ambiente (migration 0016)."""
    from app.normas.cronograma import situacao_nt

    async with request.app.state.sessionmaker() as s:
        r = await situacao_nt(s, identificador, data or hoje(), versao)
    if "erro" in r:
        raise HTTPException(404, r["erro"])
    return r
