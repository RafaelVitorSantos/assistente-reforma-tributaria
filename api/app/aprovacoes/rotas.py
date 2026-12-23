"""Aprovação pelo analista fiscal: nada fiscal novo vale antes de um analista validar.

- `GET /aprovacoes`: o que aguarda aprovação (alíquotas e especificações).
- `POST /aliquotas`: propõe uma alíquota nova. Entra `aguardando_aprovacao`, com fonte obrigatória.
- `POST /aprovacoes/aliquota/{id}`: aprova ou rejeita. Aprovar uma linha que cobre o mesmo período
  de outra aprovada (mesmo tributo e ambiente) marca a antiga `substituida` (que continua na base).
- `POST /aprovacoes/especificacao/{id}`: aprova ou rejeita uma especificação enviada pelo modo
  Desenvolvimento (só as que estão `aguardando_aprovacao`). Aprovada e ligada a um chamado, vira
  solução conhecida na base do Suporte (`app/suporte/solucoes.py`).
- `POST /aprovacoes/solucao/{id}/revogar`: tira uma solução conhecida da busca do Suporte (ela
  continua na base, com quem revogou, quando e por quê).

Com `ADMIN_TOKEN` definido, os POST exigem o cabeçalho `x-admin-token` (o mesmo da tela Ingestão).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import text

from app.admin.rotas import _exigir_token
from app.suporte.solucoes import criar_solucao

router = APIRouter()


class Decisao(BaseModel):
    decisao: Literal["aprovar", "rejeitar"]
    analista: str = Field(min_length=2, max_length=120)
    nota: str | None = Field(default=None, max_length=2000)

    @field_validator("analista")
    @classmethod
    def _limpo(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("informe o nome do analista")
        return v


class PropostaAliquota(BaseModel):
    tributo: Literal["IBS_UF", "IBS_MUN", "CBS"]
    ambiente: Literal["producao", "homologacao"] = "producao"
    vigencia_inicio: date
    vigencia_fim: date | None = None
    aliquota: Decimal = Field(ge=0, le=100, max_digits=7, decimal_places=4)
    fonte_identificador: str = Field(min_length=3, max_length=60)
    fonte_versao: str = Field(min_length=1, max_length=30)
    fonte_dispositivo: str = Field(min_length=3, max_length=200)
    fonte_lei: str | None = Field(default=None, max_length=200)
    nota: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _periodo(self) -> PropostaAliquota:
        if self.vigencia_fim is not None and self.vigencia_fim <= self.vigencia_inicio:
            raise ValueError("vigencia_fim deve ser depois de vigencia_inicio")
        return self


_SQL_ALIQUOTAS_PENDENTES = """
    SELECT id, versao_tabela, tributo, ambiente, vigencia_inicio, vigencia_fim, aliquota::text,
           fonte_identificador, fonte_versao, fonte_dispositivo, fonte_lei, nota, criado_em
    FROM aliquota_tributo WHERE status = 'aguardando_aprovacao' ORDER BY criado_em, id
"""


@router.get("/aprovacoes")
async def pendentes(request: Request) -> dict[str, Any]:
    async with request.app.state.sessionmaker() as s:
        aliquotas = [dict(r._mapping) for r in await s.execute(text(_SQL_ALIQUOTAS_PENDENTES))]
        extras = await _pendentes_extras(s)
    return {"aliquotas": aliquotas, **extras}


_SQL_ESPECIFICACOES_PENDENTES = """
    SELECT id, numero, titulo, chamado_id, conversa_id, criado_em, atualizado_em
    FROM especificacao WHERE status = 'aguardando_aprovacao' ORDER BY atualizado_em, numero
"""


async def _pendentes_extras(s: Any) -> dict[str, Any]:
    """Especificações aguardando o analista."""
    especificacoes = [
        dict(r._mapping) for r in await s.execute(text(_SQL_ESPECIFICACOES_PENDENTES))
    ]
    return {"especificacoes": especificacoes}


@router.get("/aliquotas")
async def listar_aliquotas(request: Request) -> list[dict[str, Any]]:
    """Toda a tabela, com o histórico (substituídas e rejeitadas continuam listadas)."""
    async with request.app.state.sessionmaker() as s:
        linhas = await s.execute(
            text("""SELECT id, versao_tabela, tributo, ambiente, vigencia_inicio, vigencia_fim,
                aliquota::text, fonte_identificador, fonte_versao, fonte_dispositivo, fonte_lei,
                status, analista, decidido_em, nota, substituida_por
                FROM aliquota_tributo ORDER BY tributo, ambiente, vigencia_inicio, id""")
        )
        return [dict(r._mapping) for r in linhas]


@router.post("/aliquotas", status_code=201)
async def propor_aliquota(
    request: Request,
    proposta: PropostaAliquota,
    x_admin_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    _exigir_token(x_admin_token)
    async with request.app.state.sessionmaker() as s, s.begin():
        versao = (
            await s.execute(
                text("SELECT coalesce(max(versao_tabela), 0) + 1 FROM aliquota_tributo")
            )
        ).scalar_one()
        novo = (
            await s.execute(
                text("""INSERT INTO aliquota_tributo (versao_tabela, tributo, ambiente,
                    vigencia_inicio, vigencia_fim, aliquota, fonte_identificador, fonte_versao,
                    fonte_dispositivo, fonte_lei, nota)
                    VALUES (:v, :t, :a, :vi, :vf, :al, :fi, :fv, :fd, :fl, :n) RETURNING id"""),
                {
                    "v": versao,
                    "t": proposta.tributo,
                    "a": proposta.ambiente,
                    "vi": proposta.vigencia_inicio,
                    "vf": proposta.vigencia_fim,
                    "al": proposta.aliquota,
                    "fi": proposta.fonte_identificador,
                    "fv": proposta.fonte_versao,
                    "fd": proposta.fonte_dispositivo,
                    "fl": proposta.fonte_lei,
                    "n": proposta.nota,
                },
            )
        ).scalar_one()
    return {"id": novo, "status": "aguardando_aprovacao", "versao_tabela": versao}


@router.post("/aprovacoes/aliquota/{aliquota_id}")
async def decidir_aliquota(
    request: Request,
    aliquota_id: int,
    decisao: Decisao,
    x_admin_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    _exigir_token(x_admin_token)
    async with request.app.state.sessionmaker() as s, s.begin():
        linha = (
            await s.execute(
                text("""SELECT id, tributo, ambiente, vigencia_inicio, vigencia_fim, status
                    FROM aliquota_tributo WHERE id = :i FOR UPDATE"""),
                {"i": aliquota_id},
            )
        ).first()
        if linha is None:
            raise HTTPException(404, "alíquota não encontrada")
        if linha.status != "aguardando_aprovacao":
            raise HTTPException(409, f"alíquota já decidida ({linha.status})")
        substituidas: list[int] = []
        periodo = {
            "t": linha.tributo,
            "a": linha.ambiente,
            "vi": linha.vigencia_inicio,
            "vf": linha.vigencia_fim,
        }
        if decisao.decisao == "aprovar":
            parcial = (
                await s.execute(
                    text("""SELECT id FROM aliquota_tributo
                        WHERE status = 'aprovada' AND tributo = :t AND ambiente = :a
                          AND vigencia && daterange(CAST(:vi AS date), CAST(:vf AS date), '[)')
                          AND NOT vigencia <@ daterange(CAST(:vi AS date), CAST(:vf AS date), '[)')
                        LIMIT 1"""),
                    periodo,
                )
            ).scalar()
            if parcial is not None:
                raise HTTPException(
                    409,
                    f"a alíquota aprovada {parcial} cobre período que esta não cobre inteiro; "
                    "proponha linhas que cubram o período todo dela antes de aprovar",
                )
            substituidas = list(
                (
                    await s.execute(
                        text("""UPDATE aliquota_tributo SET status = 'substituida',
                            substituida_por = :i
                            WHERE status = 'aprovada' AND tributo = :t AND ambiente = :a
                              AND vigencia && daterange(CAST(:vi AS date), CAST(:vf AS date), '[)')
                            RETURNING id"""),
                        {"i": aliquota_id, **periodo},
                    )
                ).scalars()
            )
        await s.execute(
            text("""UPDATE aliquota_tributo SET status = :st, analista = :an, decidido_em = now(),
                nota = coalesce(:n, nota) WHERE id = :i"""),
            {
                "st": "aprovada" if decisao.decisao == "aprovar" else "rejeitada",
                "an": decisao.analista,
                "n": decisao.nota,
                "i": aliquota_id,
            },
        )
    return {
        "id": aliquota_id,
        "status": "aprovada" if decisao.decisao == "aprovar" else "rejeitada",
        "substituidas": substituidas,
    }


@router.post("/aprovacoes/especificacao/{especificacao_id}")
async def decidir_especificacao(
    request: Request,
    especificacao_id: UUID,
    decisao: Decisao,
    x_admin_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    _exigir_token(x_admin_token)
    status = "aprovada" if decisao.decisao == "aprovar" else "rejeitada"
    async with request.app.state.sessionmaker() as s, s.begin():
        atual = (
            await s.execute(
                text("SELECT status FROM especificacao WHERE id = :i FOR UPDATE"),
                {"i": especificacao_id},
            )
        ).scalar()
        if atual is None:
            raise HTTPException(404, "especificação não encontrada")
        if atual != "aguardando_aprovacao":
            raise HTTPException(409, f"a especificação não está aguardando aprovação ({atual})")
        await s.execute(
            text("""UPDATE especificacao SET status = :st, analista = :an, decidido_em = now(),
                nota_decisao = :n, atualizado_em = now() WHERE id = :i"""),
            {"st": status, "an": decisao.analista, "n": decisao.nota, "i": especificacao_id},
        )
        efeitos = await _ao_decidir_especificacao(s, especificacao_id, status)
    return {"id": especificacao_id, "status": status, **efeitos}


async def _ao_decidir_especificacao(s: Any, especificacao_id: UUID, status: str) -> dict[str, Any]:
    """Aprovada e ligada a um chamado: a solução volta para a base do Suporte."""
    if status != "aprovada":
        return {}
    return await criar_solucao(s, especificacao_id) or {}


class Revogacao(BaseModel):
    analista: str = Field(min_length=2, max_length=120)
    motivo: str = Field(min_length=3, max_length=2000)


@router.post("/aprovacoes/solucao/{solucao_id}/revogar")
async def revogar_solucao(
    request: Request,
    solucao_id: int,
    revogacao: Revogacao,
    x_admin_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    _exigir_token(x_admin_token)
    async with request.app.state.sessionmaker() as s, s.begin():
        r = (
            await s.execute(
                text("""UPDATE solucao_conhecida SET status = 'revogada', revogado_por = :an,
                        revogado_em = now(), motivo_revogacao = :m
                        WHERE id = :i AND status = 'ativa' RETURNING id"""),
                {
                    "an": " ".join(revogacao.analista.split()),
                    "m": revogacao.motivo,
                    "i": solucao_id,
                },
            )
        ).scalar()
        if r is None:
            existe = (
                await s.execute(
                    text("SELECT status FROM solucao_conhecida WHERE id = :i"), {"i": solucao_id}
                )
            ).scalar()
            if existe is None:
                raise HTTPException(404, "solução não encontrada")
            raise HTTPException(409, "solução já revogada")
    return {"id": solucao_id, "status": "revogada"}
