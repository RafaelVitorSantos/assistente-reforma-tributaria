"""GET /admin/ingestao (log, curadoria, agenda) e POST /admin/coleta (pedido manual).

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
_SQL_PEDIDO = """
    SELECT id, pedido_em, status, iniciado_em, finalizado_em FROM coleta_pedido
    ORDER BY id DESC LIMIT 1
"""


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
    return {
        "agenda": {
            "hora_brasilia": hora,
            "proxima": _proxima(hora, datetime.now(BRASILIA)),
        },
        "pedido": dict(pedido._mapping) if pedido else None,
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
    token = get_settings().admin_token
    if token is not None and not hmac.compare_digest(
        (x_admin_token or "").encode(), token.get_secret_value().encode()
    ):
        raise HTTPException(401, "token de administração inválido")
    try:
        async with request.app.state.sessionmaker() as s, s.begin():
            novo = (
                await s.execute(text("INSERT INTO coleta_pedido DEFAULT VALUES RETURNING id"))
            ).scalar_one()
    except IntegrityError:
        raise HTTPException(409, "já existe uma coleta pedida ou em andamento") from None
    return {"id": novo, "status": "pendente"}
