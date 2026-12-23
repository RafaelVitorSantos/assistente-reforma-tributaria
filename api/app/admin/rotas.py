"""GET /admin/ingestao (log, curadoria, agenda), POST /admin/coleta (pedido manual) e
POST /admin/curadoria/{id}/desfazer (desfaz um item da curadoria automática, ADR 0026).

A API não roda o coletor: grava o pedido em `coleta_pedido` e o agendador (contêiner `coletor`) o
pega em até 1 minuto. Com `ADMIN_TOKEN` definido, o POST exige o cabeçalho `x-admin-token`.
"""

from __future__ import annotations

import hmac
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Header, HTTPException, Request
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.config import get_settings

router = APIRouter()
BRASILIA = timezone(timedelta(hours=-3))

_SQL_LOG = """
    SELECT id, iniciado_em, finalizado_em, origem, fonte, url, status, mensagem,
           detalhes->>'documentos_novos' AS documentos_novos,
           detalhes->'curadoria_pendente' AS curadoria, left(detalhes->>'saida', 3000) AS saida
    FROM ingestao_log ORDER BY iniciado_em DESC, id DESC LIMIT :n
"""
# último ciclo de cada passo do coletor: a curadoria pendente vale até a próxima coleta limpar
_SQL_CURADORIA = """
    SELECT DISTINCT ON (fonte) fonte, iniciado_em, detalhes->'curadoria_pendente' AS curadoria
    FROM ingestao_log WHERE fonte LIKE 'coletor:%' ORDER BY fonte, iniciado_em DESC
"""
# um passo do coletor sem fim registrado: coleta rodando (o limite ignora linha de um coletor que
# morreu no meio; o primeiro cálculo dos embeddings pode levar horas)
_SQL_EM_ANDAMENTO = """
    SELECT EXISTS (SELECT 1 FROM ingestao_log WHERE fonte LIKE 'coletor:%'
                   AND finalizado_em IS NULL AND iniciado_em > now() - interval '12 hours')
"""
_SQL_PEDIDO = """
    SELECT id, pedido_em, status, iniciado_em, finalizado_em FROM coleta_pedido
    ORDER BY id DESC LIMIT 1
"""


_SQL_CURADORIA_AUTOMATICA = """
    SELECT id, tipo, chave, criada_em, veredito, motivo, aplicado, desfeita_em
    FROM curadoria_automatica ORDER BY criada_em DESC, id DESC LIMIT 50
"""


def _exigir_token(x_admin_token: str | None) -> None:
    token = get_settings().admin_token
    if token is not None and not hmac.compare_digest(
        (x_admin_token or "").encode(), token.get_secret_value().encode()
    ):
        raise HTTPException(401, "token de administração inválido")


def _proxima(hora: int, agora: datetime) -> date:
    return agora.date() if agora.hour < hora else (agora + timedelta(days=1)).date()


@router.get("/admin/ingestao")
async def ingestao(request: Request, limite: int = 60) -> dict[str, Any]:
    limite = max(1, min(limite, 200))
    hora = get_settings().coletor_hora
    async with request.app.state.sessionmaker() as s:
        linhas = (await s.execute(text(_SQL_LOG), {"n": limite})).all()
        curadoria = (await s.execute(text(_SQL_CURADORIA))).all()
        pedido = (await s.execute(text(_SQL_PEDIDO))).first()
        em_andamento = bool((await s.execute(text(_SQL_EM_ANDAMENTO))).scalar_one())
        automatica = (await s.execute(text(_SQL_CURADORIA_AUTOMATICA))).all()
    return {
        "agenda": {
            "hora_brasilia": hora,
            "proxima": _proxima(hora, datetime.now(BRASILIA)),
        },
        "pedido": dict(pedido._mapping) if pedido else None,
        "coleta_em_andamento": em_andamento,
        "curadoria_automatica": [dict(x._mapping) for x in automatica],
        "curadoria_pendente": [
            {
                "passo": c.fonte.removeprefix("coletor:"),
                "desde": c.iniciado_em,
                "itens": c.curadoria,
            }
            for c in curadoria
            if c.curadoria
        ],
        "log": [dict(x._mapping) for x in linhas],
    }


@router.post("/admin/coleta", status_code=202)
async def pedir_coleta(
    request: Request, x_admin_token: Annotated[str | None, Header()] = None
) -> dict[str, Any]:
    _exigir_token(x_admin_token)
    try:
        async with request.app.state.sessionmaker() as s, s.begin():
            novo = (
                await s.execute(text("INSERT INTO coleta_pedido DEFAULT VALUES RETURNING id"))
            ).scalar_one()
    except IntegrityError:
        raise HTTPException(409, "já existe uma coleta pedida ou em andamento") from None
    return {"id": novo, "status": "pendente"}


# restaura as linhas que um efeito de aviso mudou (cópia gravada por aplicar_avisos)
_SQL_RESTAURAR_LINHAS = """
    UPDATE regra_vigencia SET
        situacao = antes_do_aviso->>'situacao',
        vigencia_inicio = CAST(antes_do_aviso->>'vigencia_inicio' AS date),
        vigencia_fim = CAST(antes_do_aviso->>'vigencia_fim' AS date),
        precisao = antes_do_aviso->>'precisao',
        fonte = antes_do_aviso->>'fonte',
        nota = antes_do_aviso->>'nota',
        aviso_efeito_id = CAST(antes_do_aviso->>'aviso_efeito_id' AS bigint),
        antes_do_aviso = NULL
    WHERE aviso_efeito_id = ANY(CAST(:ids AS bigint[])) AND antes_do_aviso IS NOT NULL
"""
_SQL_RESTAURAR_DOCUMENTOS = """
    UPDATE documento_fonte d SET
        vigencia_inicio = CAST(d.metadados->>'vigencia_inicio_anterior' AS date),
        metadados = d.metadados - 'vigencia_inicio_anterior' - 'adiada_por_aviso'
    FROM aviso_efeito ae
    WHERE ae.id = ANY(CAST(:ids AS bigint[])) AND d.tipo = 'nt'
      AND d.identificador = ae.nt_identificador AND d.versao = ae.nt_versao
      AND d.metadados->>'adiada_por_aviso' = :aviso
"""


@router.post("/admin/curadoria/{curadoria_id}/desfazer")
async def desfazer_curadoria(
    request: Request,
    curadoria_id: int,
    x_admin_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Desfaz um item da curadoria automática. Ele volta para a curadoria manual (o coletor não o
    reaplica). Aviso: os efeitos automáticos saem e as regras voltam ao que eram antes deles. NT: os
    documentos dela ficam `revogado` (saem da busca e do validador). Encerramentos que a NT causou
    em regras de outras NTs (precedência) não voltam sozinhos (ADR 0026)."""
    _exigir_token(x_admin_token)
    async with request.app.state.sessionmaker() as s, s.begin():
        item = (
            await s.execute(
                text("""SELECT id, tipo, chave FROM curadoria_automatica
                        WHERE id = :i AND desfeita_em IS NULL FOR UPDATE"""),
                {"i": curadoria_id},
            )
        ).first()
        if item is None:
            raise HTTPException(404, "item não encontrado ou já desfeito")
        alteradas = 0
        if item.tipo == "aviso":
            ids = [
                r.id
                for r in await s.execute(
                    text("""SELECT ae.id FROM aviso_efeito ae
                            JOIN documento_fonte d ON d.id = ae.documento_id
                            WHERE d.identificador = :i AND ae.origem = 'automatica'"""),
                    {"i": f"Aviso Portal DF-e {item.chave}"},
                )
            ]
            alteradas = (await s.execute(text(_SQL_RESTAURAR_LINHAS), {"ids": ids})).rowcount
            await s.execute(text(_SQL_RESTAURAR_DOCUMENTOS), {"ids": ids, "aviso": item.chave})
            await s.execute(
                text("DELETE FROM aviso_efeito WHERE id = ANY(CAST(:ids AS bigint[]))"),
                {"ids": ids},
            )
        else:
            alteradas = (
                await s.execute(
                    text("""UPDATE documento_fonte SET status = 'revogado'
                            WHERE tipo = 'nt' AND identificador = :i AND status <> 'revogado'"""),
                    {"i": f"NT {item.chave}"},
                )
            ).rowcount
        await s.execute(
            text("UPDATE curadoria_automatica SET desfeita_em = now() WHERE id = :i"),
            {"i": item.id},
        )
    return {"id": item.id, "tipo": item.tipo, "chave": item.chave, "alteradas": alteradas}
