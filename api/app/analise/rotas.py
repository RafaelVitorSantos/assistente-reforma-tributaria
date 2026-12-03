"""POST /xml/analisar (upload) e GET /xml/analises/{id}. Sem LLM; o XML não é gravado nem logado."""

from __future__ import annotations

import logging
from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from app.analise import servico
from app.analise.leitura import MAX_BYTES, ErroXml
from app.chat.rotas import hoje

router = APIRouter()
log = logging.getLogger(__name__)


@router.post("/xml/analisar")
async def analisar(
    request: Request,
    arquivo: Annotated[UploadFile, File()],
    data_referencia: Annotated[date | None, Form()] = None,
) -> dict[str, Any]:
    conteudo = await arquivo.read(MAX_BYTES + 1)  # limite lido, não carrega o excedente
    data_ref = data_referencia or hoje()
    sm = request.app.state.sessionmaker
    try:
        resultado = await servico.analisar(sm, conteudo, data_ref)
    except ErroXml as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception:
        # nada do conteúdo do XML no log: só o tipo do erro
        log.error("falha ao analisar XML (tamanho %d bytes)", len(conteudo), exc_info=False)
        raise HTTPException(500, "não foi possível analisar o arquivo") from None
    analise_id = await servico.gravar(sm, resultado)
    log.info(
        "xml analisado: id=%s modelo=%s achados=%s",
        analise_id,
        resultado["documento"]["modelo"],
        resultado["contagem"],
    )
    return {"id": str(analise_id), **resultado}


@router.get("/xml/analises/{analise_id}")
async def obter(request: Request, analise_id: UUID) -> dict[str, Any]:
    r = await servico.carregar(request.app.state.sessionmaker, analise_id)
    if r is None:
        raise HTTPException(404, "análise não encontrada ou expirada")
    return {"id": str(analise_id), **r}
