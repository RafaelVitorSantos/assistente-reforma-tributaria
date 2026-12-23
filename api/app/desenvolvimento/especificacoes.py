"""Especificação registrada a partir de uma resposta do modo Desenvolvimento.

- `POST /especificacoes {mensagem_id}`: lê as seções da resposta (código, não modelo) e grava um
  rascunho com as fontes VÁLIDAS daquela resposta. Repetir o pedido devolve a mesma.
- `GET /especificacoes?status=`, `GET /especificacoes/{id}` (com as seções que faltam).
- `PATCH /especificacoes/{id}`: edita título e seções enquanto `rascunho`; envia para aprovação
  (`aguardando_aprovacao`) só com todas as seções obrigatórias e ao menos uma fonte; volta a
  `rascunho` (retirar do envio, ou corrigir depois de rejeitada).

A decisão do analista fiscal (aprovar/rejeitar) fica em `app/aprovacoes/rotas.py`. O impacto no
sistema da empresa é sempre o do ConectorSistema ("impacto a confirmar no Delphi" por enquanto).
"""

from __future__ import annotations

import json
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.chat.secoes import campos_em_negrito, extrair_secoes, sem_marcadores
from app.suporte.chamados import fontes_da_mensagem, impacto_no_sistema, obter_mensagem

router = APIRouter()

STATUS = ("rascunho", "aguardando_aprovacao", "aprovada", "rejeitada")
# título da seção no prompt (prompts/modo_desenvolvimento.md) -> chave normalizada
SECOES = {
    "resumo_da_mudanca": "Resumo da mudança",
    "campos": "Campos",
    "regras_de_validacao": "Regras de validação",
    "calculos": "Cálculos",
    "excecoes": "Exceções",
    "criterios_de_aceite": "Critérios de aceite",
    "casos_de_teste": "Casos de teste",
    "fonte": "Fonte",
}
OBRIGATORIAS = (
    "campos",
    "regras_de_validacao",
    "calculos",
    "excecoes",
    "criterios_de_aceite",
    "casos_de_teste",
    "fonte",
)
TRANSICOES: dict[str, set[str]] = {
    "rascunho": {"aguardando_aprovacao"},
    "aguardando_aprovacao": {"rascunho"},
    "aprovada": set(),
    "rejeitada": {"rascunho"},
}

_COLUNAS = """id, numero, conversa_id, mensagem_id, chamado_id, status, titulo, secoes, fontes,
    impacto_sistema, analista, decidido_em, nota_decisao, criado_em, atualizado_em"""
_SQL_POR_MENSAGEM = "SELECT {c} FROM especificacao WHERE mensagem_id = :m".replace("{c}", _COLUNAS)
SQL_POR_ID = "SELECT {c} FROM especificacao WHERE id = :i".replace("{c}", _COLUNAS)
_SQL_INSERIR = """
    INSERT INTO especificacao (conversa_id, mensagem_id, chamado_id, titulo, secoes, fontes,
        impacto_sistema)
    SELECT :c, :m, cv.chamado_id, :titulo, CAST(:secoes AS jsonb), CAST(:fontes AS jsonb),
        :impacto
    FROM conversa cv WHERE cv.id = :c
    RETURNING {c}""".replace("{c}", _COLUNAS)
_SQL_EDITAR = """
    UPDATE especificacao SET titulo = coalesce(:titulo, titulo),
        secoes = secoes || CAST(:secoes AS jsonb), atualizado_em = now()
    WHERE id = :i RETURNING {c}""".replace("{c}", _COLUNAS)
_SQL_STATUS = """
    UPDATE especificacao SET status = :status, analista = NULL, decidido_em = NULL,
        atualizado_em = now()
    WHERE id = :i RETURNING {c}""".replace("{c}", _COLUNAS)


def faltando(secoes: dict[str, Any]) -> list[str]:
    """Seções obrigatórias ausentes ou vazias (pelo título como está no prompt)."""
    return [SECOES[k] for k in OBRIGATORIAS if not str(secoes.get(k) or "").strip()]


def _titulo(texto: str | None) -> str | None:
    if not texto:
        return None
    for linha in sem_marcadores(texto).splitlines():
        linha = linha.strip(" -*#")
        if linha:
            return linha[:199] + "…" if len(linha) > 200 else linha
    return None


def montar_especificacao(conteudo: str, titulo_conversa: str | None) -> dict[str, Any]:
    """Título e seções a partir do texto da resposta (função pura, testável)."""
    sec = extrair_secoes(conteudo)
    cabecalho = campos_em_negrito(sec.get("", ""))
    secoes = {k: sec[k] for k in SECOES if sec.get(k)}
    titulo = (
        _titulo(cabecalho.get("titulo"))
        or _titulo(secoes.get("resumo_da_mudanca"))
        or _titulo(titulo_conversa)
        or "Especificação sem título"
    )
    return {"titulo": titulo, "secoes": secoes}


def _linha(r: Any) -> dict[str, Any]:
    d = dict(r._mapping)
    d["faltando"] = faltando(d["secoes"])
    return d


class NovaEspecificacao(BaseModel):
    mensagem_id: int


class SecoesEditadas(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resumo_da_mudanca: str | None = Field(default=None, max_length=20000)
    campos: str | None = Field(default=None, max_length=20000)
    regras_de_validacao: str | None = Field(default=None, max_length=20000)
    calculos: str | None = Field(default=None, max_length=20000)
    excecoes: str | None = Field(default=None, max_length=20000)
    criterios_de_aceite: str | None = Field(default=None, max_length=20000)
    casos_de_teste: str | None = Field(default=None, max_length=20000)
    fonte: str | None = Field(default=None, max_length=20000)


class EdicaoEspecificacao(BaseModel):
    model_config = ConfigDict(extra="forbid")
    titulo: str | None = Field(default=None, min_length=1, max_length=200)
    secoes: SecoesEditadas | None = None
    status: Literal["rascunho", "aguardando_aprovacao"] | None = None


@router.post("/especificacoes", status_code=201)
async def criar_especificacao(request: Request, pedido: NovaEspecificacao) -> dict[str, Any]:
    async with request.app.state.sessionmaker() as s, s.begin():
        m = await obter_mensagem(s, pedido.mensagem_id)
        if m.papel != "assistant":
            raise HTTPException(422, "a especificação nasce de uma resposta do ChatRT")
        if m.modo != "desenvolvimento":
            raise HTTPException(
                422, "especificação só a partir de resposta do modo Desenvolvimento"
            )
        existente = (await s.execute(text(_SQL_POR_MENSAGEM), {"m": m.id})).first()
        if existente is not None:
            return {**_linha(existente), "ja_existia": True}
        campos = montar_especificacao(m.conteudo, m.titulo)
        nova = (
            await s.execute(
                text(_SQL_INSERIR),
                {
                    "c": m.conversa_id,
                    "m": m.id,
                    "titulo": campos["titulo"],
                    "secoes": json.dumps(campos["secoes"], ensure_ascii=False),
                    "fontes": json.dumps(await fontes_da_mensagem(s, m.id), ensure_ascii=False),
                    "impacto": impacto_no_sistema(),
                },
            )
        ).one()
    return _linha(nova)


@router.get("/especificacoes")
async def listar_especificacoes(
    request: Request, status: str | None = None, limite: int = 100
) -> list[dict[str, Any]]:
    if status is not None and status not in STATUS:
        raise HTTPException(422, f"status deve ser um de {', '.join(STATUS)}")
    async with request.app.state.sessionmaker() as s:
        linhas = await s.execute(
            text("""SELECT id, numero, status, titulo, chamado_id, criado_em, atualizado_em
                    FROM especificacao WHERE CAST(:st AS text) IS NULL OR status = :st
                    ORDER BY criado_em DESC LIMIT :n"""),
            {"st": status, "n": max(1, min(limite, 500))},
        )
        return [dict(r._mapping) for r in linhas]


@router.get("/especificacoes/{especificacao_id}")
async def obter_especificacao(request: Request, especificacao_id: UUID) -> dict[str, Any]:
    async with request.app.state.sessionmaker() as s:
        r = (await s.execute(text(SQL_POR_ID), {"i": especificacao_id})).first()
    if r is None:
        raise HTTPException(404, "especificação não encontrada")
    return _linha(r)


@router.patch("/especificacoes/{especificacao_id}")
async def editar_especificacao(
    request: Request, especificacao_id: UUID, edicao: EdicaoEspecificacao
) -> dict[str, Any]:
    secoes = edicao.secoes.model_dump(exclude_none=True) if edicao.secoes else {}
    if edicao.titulo is None and not secoes and edicao.status is None:
        raise HTTPException(422, "nada a alterar")
    async with request.app.state.sessionmaker() as s, s.begin():
        atual = (
            await s.execute(
                text(SQL_POR_ID.replace("WHERE id = :i", "WHERE id = :i FOR UPDATE")),
                {"i": especificacao_id},
            )
        ).first()
        if atual is None:
            raise HTTPException(404, "especificação não encontrada")
        if (edicao.titulo is not None or secoes) and atual.status != "rascunho":
            raise HTTPException(409, "só dá para editar a especificação em rascunho")
        r = atual
        if edicao.titulo is not None or secoes:
            r = (
                await s.execute(
                    text(_SQL_EDITAR),
                    {
                        "titulo": edicao.titulo,
                        "secoes": json.dumps(secoes, ensure_ascii=False),
                        "i": especificacao_id,
                    },
                )
            ).one()
        novo = edicao.status
        if novo and novo != r.status:
            if novo not in TRANSICOES[r.status]:
                raise HTTPException(409, f"não dá para ir de '{r.status}' para '{novo}'")
            if novo == "aguardando_aprovacao":
                if falta := faltando(r.secoes):
                    raise HTTPException(422, f"faltam seções obrigatórias: {', '.join(falta)}")
                if not r.fontes:
                    raise HTTPException(
                        422, "sem fonte citada: a especificação não vai para aprovação"
                    )
            r = (await s.execute(text(_SQL_STATUS), {"status": novo, "i": especificacao_id})).one()
    return _linha(r)
