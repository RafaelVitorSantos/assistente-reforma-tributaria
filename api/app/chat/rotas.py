"""POST /chat (SSE) e GET /conversas/{id}.

Eventos SSE (`event:` + `data:` JSON), na ordem em que acontecem:

| evento | dados |
|---|---|
| `inicio` | conversa_id, mensagem_usuario_id, data_referencia |
| `ferramenta` | nome, estado (chamada/resultado), erro, entrada (na chamada) |
| `citacao` | metadados do trecho citado (chega antes do texto que contém o marcador) |
| `texto` | pedaço da resposta, já sem citações inválidas |
| `citacao_removida` | marcador inválido retirado do texto |
| `recusa` | categoria |
| `erro` | mensagem genérica (detalhe só no log, mascarado) |
| `fim` | mensagem_id, citacoes_validas, citacoes_invalidas, uso |

Comentários `: ping` a cada 15 s mantêm a conexão viva enquanto o modelo pensa ou busca.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import AsyncGenerator, AsyncIterator
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text

from app.chat.orquestrador import (
    Citacao,
    CitacaoRemovida,
    ConversaNaoEncontrada,
    ErroEvento,
    EventoChat,
    FerramentaEvento,
    Final,
    Inicio,
    RecusaEvento,
    ServicoChat,
    Texto,
)
from app.llm import ErroLLM

router = APIRouter()
INTERVALO_PING = 15.0
DATA_MIN, DATA_MAX = date(2020, 1, 1), date(2040, 12, 31)
# Brasília sem horário de verão desde 2019: offset fixo dispensa tzdata na imagem slim.
BRASILIA = timezone(timedelta(hours=-3))


def hoje() -> date:
    return datetime.now(BRASILIA).date()


class PedidoChat(BaseModel):
    mensagem: str = Field(min_length=1, max_length=8000)
    data_referencia: date | None = None  # vazio = hoje (Brasília)
    conversa_id: UUID | None = None
    regenerar: bool = False  # substitui o último par pergunta/resposta (mesmo texto)
    # modo da conversa nova; numa conversa existente vale o modo gravado nela
    modo: Literal["suporte", "desenvolvimento"] = "suporte"

    @field_validator("mensagem")
    @classmethod
    def _nao_vazia(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("mensagem vazia")
        return v.strip()

    @field_validator("data_referencia")
    @classmethod
    def _faixa(cls, v: date | None) -> date | None:
        if v is not None and not DATA_MIN <= v <= DATA_MAX:
            raise ValueError(f"data_referencia fora de {DATA_MIN} a {DATA_MAX}")
        return v


_NOMES: dict[type, str] = {
    Inicio: "inicio",
    Texto: "texto",
    Citacao: "citacao",
    CitacaoRemovida: "citacao_removida",
    FerramentaEvento: "ferramenta",
    RecusaEvento: "recusa",
    ErroEvento: "erro",
    Final: "fim",
}


def formatar_sse(ev: EventoChat) -> str:
    dados: Any = ev.trecho if isinstance(ev, Citacao) else asdict(ev)
    corpo = json.dumps(dados, ensure_ascii=False, default=str)
    return f"event: {_NOMES[type(ev)]}\ndata: {corpo}\n\n"


async def _com_ping(eventos: AsyncIterator[EventoChat]) -> AsyncGenerator[str]:
    """Consome o turno numa tarefa à parte e intercala pings; desconexão cancela o turno."""
    fila: asyncio.Queue[EventoChat | None] = asyncio.Queue()

    async def produzir() -> None:
        try:
            async for ev in eventos:
                await fila.put(ev)
        finally:
            await fila.put(None)

    tarefa = asyncio.create_task(produzir())
    try:
        while True:
            try:
                ev = await asyncio.wait_for(fila.get(), INTERVALO_PING)
            except TimeoutError:
                yield ": ping\n\n"
                continue
            if ev is None:
                break
            yield formatar_sse(ev)
        await tarefa  # propaga exceção inesperada do produtor
    finally:
        if not tarefa.done():
            tarefa.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await tarefa


async def _contando(servico: ServicoChat, fluxo: AsyncGenerator[str]) -> AsyncGenerator[str]:
    """Conta o turno como ativo enquanto o fluxo existir (solta também se o cliente desconectar)."""
    servico.turnos_ativos += 1
    try:
        async for parte in fluxo:
            yield parte
    finally:
        servico.turnos_ativos -= 1
        await fluxo.aclose()


def _servico(request: Request) -> ServicoChat:
    servico: ServicoChat | None = getattr(request.app.state, "chat", None)
    if servico is None:
        raise HTTPException(503, "chat indisponível (prompt de sistema não carregado)")
    return servico


@router.post("/chat")
async def chat(pedido: PedidoChat, request: Request) -> StreamingResponse:
    servico = _servico(request)
    try:
        servico.verificar_llm()
    except ErroLLM as exc:
        raise HTTPException(503, str(exc)) from exc
    if servico.turnos_ativos >= servico.max_simultaneos:
        raise HTTPException(
            429,
            "muitas respostas em andamento; tente novamente em instantes",
            headers={"Retry-After": "10"},
        )
    data_ref = pedido.data_referencia or hoje()
    try:
        conversa_id, mid, anteriores = await servico.abrir(
            pedido.mensagem, data_ref, pedido.conversa_id, pedido.regenerar, pedido.modo
        )
    except ConversaNaoEncontrada as exc:
        raise HTTPException(404, "conversa não encontrada") from exc
    modo = await servico.modo_da_conversa(conversa_id)
    eventos = servico.responder(conversa_id, mid, anteriores, pedido.mensagem, data_ref, modo)
    return StreamingResponse(
        _contando(servico, _com_ping(eventos)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class RenomearConversa(BaseModel):
    titulo: str = Field(min_length=1, max_length=120)

    @field_validator("titulo")
    @classmethod
    def _sem_espacos(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("título vazio")
        return v


@router.get("/conversas")
async def listar_conversas(request: Request, limite: int = 100) -> list[dict[str, Any]]:
    """Conversas mais recentes primeiro. As do eval (título "[eval …]") ficam de fora."""
    sm = request.app.state.sessionmaker
    async with sm() as s:
        linhas = (
            await s.execute(
                text("""SELECT c.id, c.titulo, c.modo, c.criado_em, c.atualizado_em,
                               (SELECT count(*) FROM mensagem m
                                WHERE m.conversa_id = c.id) AS mensagens
                        FROM conversa c
                        WHERE coalesce(c.titulo, '') NOT LIKE '[eval%'
                        ORDER BY c.atualizado_em DESC, c.criado_em DESC
                        LIMIT :n"""),
                {"n": max(1, min(limite, 500))},
            )
        ).all()
    return [
        {
            "id": r.id,
            "titulo": r.titulo or "Sem título",
            "modo": r.modo,
            "criado_em": r.criado_em,
            "atualizado_em": r.atualizado_em,
            "mensagens": r.mensagens,
        }
        for r in linhas
    ]


@router.patch("/conversas/{conversa_id}")
async def renomear_conversa(
    conversa_id: UUID, corpo: RenomearConversa, request: Request
) -> dict[str, Any]:
    sm = request.app.state.sessionmaker
    async with sm() as s, s.begin():
        linha = (
            await s.execute(
                text("UPDATE conversa SET titulo = :t WHERE id = :c RETURNING id, titulo"),
                {"t": corpo.titulo, "c": conversa_id},
            )
        ).first()
    if linha is None:
        raise HTTPException(404, "conversa não encontrada")
    return {"id": linha.id, "titulo": linha.titulo}


@router.delete("/conversas/{conversa_id}", status_code=204)
async def apagar_conversa(conversa_id: UUID, request: Request) -> None:
    """Apaga a conversa com as mensagens, recuperações e citações (ON DELETE CASCADE)."""
    sm = request.app.state.sessionmaker
    async with sm() as s, s.begin():
        apagadas = (
            await s.execute(
                text("DELETE FROM conversa WHERE id = :c RETURNING id"), {"c": conversa_id}
            )
        ).first()
    if apagadas is None:
        raise HTTPException(404, "conversa não encontrada")


@router.get("/conversas/{conversa_id}")
async def conversa(conversa_id: UUID, request: Request) -> dict[str, Any]:
    sm = request.app.state.sessionmaker
    async with sm() as s:
        c = (
            await s.execute(
                text("""SELECT id, titulo, modo, criado_em, atualizado_em FROM conversa
                        WHERE id = :c"""),
                {"c": conversa_id},
            )
        ).first()
        if c is None:
            raise HTTPException(404, "conversa não encontrada")
        mensagens = (
            await s.execute(
                text("""SELECT id, papel, conteudo, data_referencia, modelo, criado_em,
                               uso->'encaminhamento' AS encaminhamento
                        FROM mensagem WHERE conversa_id = :c ORDER BY criado_em, id"""),
                {"c": conversa_id},
            )
        ).all()
        citacoes = (
            await s.execute(
                text("""
                SELECT ci.mensagem_id, 'trecho' AS tipo_citacao, t.id, d.identificador AS norma,
                       d.versao, t.caminho_hierarquico AS caminho, t.vigencia_inicio,
                       t.vigencia_fim, d.url_oficial, ci.id AS ordem
                FROM citacao ci JOIN mensagem m ON m.id = ci.mensagem_id
                JOIN trecho t ON t.id = ci.trecho_id
                JOIN documento_fonte d ON d.id = t.documento_id
                WHERE m.conversa_id = :c AND ci.valida
                UNION ALL
                SELECT ci.mensagem_id, 'documento', d.id, d.identificador, d.versao,
                       'dados do documento', d.vigencia_inicio, d.vigencia_fim, d.url_oficial,
                       ci.id
                FROM citacao ci JOIN mensagem m ON m.id = ci.mensagem_id
                JOIN documento_fonte d ON d.id = ci.documento_id
                WHERE m.conversa_id = :c AND ci.valida AND ci.trecho_id IS NULL
                ORDER BY ordem
                """),
                {"c": conversa_id},
            )
        ).all()
    por_msg: dict[int, list[dict[str, Any]]] = {}
    for r in citacoes:
        por_msg.setdefault(r.mensagem_id, []).append(
            {
                "tipo_citacao": r.tipo_citacao,
                "id": r.id,
                "norma": r.norma,
                "versao": r.versao,
                "caminho": r.caminho,
                "vigencia_inicio": r.vigencia_inicio,
                "vigencia_fim": r.vigencia_fim,
                "url_oficial": r.url_oficial,
            }
        )
    return {
        "id": c.id,
        "titulo": c.titulo,
        "modo": c.modo,
        "criado_em": c.criado_em,
        "atualizado_em": c.atualizado_em,
        "mensagens": [
            {
                "id": m.id,
                "papel": m.papel,
                "conteudo": m.conteudo,
                "data_referencia": m.data_referencia,
                "modelo": m.modelo,
                "criado_em": m.criado_em,
                "citacoes": por_msg.get(m.id, []),
                **({"encaminhamento": m.encaminhamento} if m.encaminhamento else {}),
            }
            for m in mensagens
        ],
    }
