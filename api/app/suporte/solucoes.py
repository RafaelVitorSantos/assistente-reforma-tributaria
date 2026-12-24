"""Soluções conhecidas: a especificação aprovada que volta para a base do Suporte.

Nasce quando um analista fiscal aprova uma especificação ligada a um chamado (gancho em
`app/aprovacoes/rotas.py`). O Suporte consulta pela ferramenta `buscar_solucoes_conhecidas`: só
soluções `ativa` (revogada continua na base, fora da busca). Busca por código exato (cStat e regra
de NT) e por texto (full text em português), sem LLM.
"""

from __future__ import annotations

import json
import re
from typing import Any

from fastapi import APIRouter, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.chat.secoes import sem_marcadores

router = APIRouter()

RX_REGRA = re.compile(r"\b[A-Z]{1,2}\d{2}[a-z]?-\d{2,3}\b")
RX_CSTAT = re.compile(r"(?:rejei[cç][aã]o|cstat)\s*:?\s*(\d{3,4})\b", re.IGNORECASE)
RX_SO_NUMERO = re.compile(r"^\s*(\d{3,4})\s*$")
MAX_TEXTO = 1200


def extrair_codigos(texto: str) -> list[str]:
    """Regras de NT (UB18-10) e cStat ("Rejeição 1026", "cStat 1026" ou só "1026")."""
    codigos = {m.group(0).upper() for m in RX_REGRA.finditer(texto)}
    codigos |= {m.group(1) for m in RX_CSTAT.finditer(texto)}
    if m := RX_SO_NUMERO.match(texto):
        codigos.add(m.group(1))
    return sorted(codigos)


def _juntar(*partes: tuple[str, str | None]) -> str:
    return "\n\n".join(f"{rotulo}: {sem_marcadores(v)}" for rotulo, v in partes if v and v.strip())


def montar_solucao(chamado: Any | None, especificacao: Any) -> dict[str, Any]:
    """Campos da solução conhecida (função pura). Sintoma do chamado; solução da especificação."""
    sec = especificacao.secoes or {}
    sintoma = (
        _juntar(
            ("Causa", chamado.causa),
            ("Resumo", chamado.resumo),
            ("Evidência", chamado.evidencia),
        )
        if chamado is not None
        else ""
    ) or _juntar(("Resumo", sec.get("resumo_da_mudanca")))
    solucao = _juntar(
        ("Resumo da mudança", sec.get("resumo_da_mudanca")),
        ("Regras de validação", sec.get("regras_de_validacao")),
        ("Cálculos", sec.get("calculos")),
        ("Exceções", sec.get("excecoes")),
        ("Critérios de aceite", sec.get("criterios_de_aceite")),
        ("Correção no atendimento", chamado.correcao if chamado is not None else None),
    )
    fonte_txt = " ".join([sintoma, solucao, especificacao.titulo])
    return {
        "titulo": especificacao.titulo,
        "sintoma": sintoma or especificacao.titulo,
        "solucao": solucao or especificacao.titulo,
        "codigos": extrair_codigos(fonte_txt),
    }


async def criar_solucao(s: AsyncSession, especificacao_id: Any) -> dict[str, Any] | None:
    """Chamado pelo gancho da aprovação. Só especificação ligada a chamado vira solução."""
    e = (
        await s.execute(
            text("""SELECT id, chamado_id, titulo, secoes, fontes, analista, decidido_em
                    FROM especificacao WHERE id = :i AND status = 'aprovada'"""),
            {"i": especificacao_id},
        )
    ).first()
    if e is None or e.chamado_id is None:
        return None
    c = (
        await s.execute(
            text("SELECT id, causa, resumo, evidencia, correcao FROM chamado WHERE id = :i"),
            {"i": e.chamado_id},
        )
    ).first()
    campos = montar_solucao(c, e)
    r = (
        await s.execute(
            text("""INSERT INTO solucao_conhecida (especificacao_id, chamado_id, titulo, sintoma,
                    solucao, codigos, fontes, analista, aprovado_em)
                    VALUES (:e, :c, :titulo, :sintoma, :solucao, CAST(:codigos AS text[]),
                    CAST(:fontes AS jsonb), :an, :em)
                    ON CONFLICT (especificacao_id) DO NOTHING
                    RETURNING id"""),
            {
                "e": e.id,
                "c": e.chamado_id,
                **campos,
                "fontes": json.dumps(e.fontes, ensure_ascii=False),
                "an": e.analista,
                "em": e.decidido_em,
            },
        )
    ).scalar()
    return {"solucao_conhecida_id": r} if r is not None else None


_SQL_BUSCA = """
    SELECT s.id, s.titulo, s.sintoma, s.solucao, s.codigos, s.fontes, s.analista, s.aprovado_em,
           e.numero AS especificacao_numero, ch.numero AS chamado_numero,
           (s.codigos && CAST(:cods AS text[])) AS por_codigo,
           ts_rank(to_tsvector('portuguese', s.titulo || ' ' || s.sintoma || ' ' || s.solucao),
                   websearch_to_tsquery('portuguese', :q)) AS relevancia
    FROM solucao_conhecida s
    JOIN especificacao e ON e.id = s.especificacao_id
    LEFT JOIN chamado ch ON ch.id = s.chamado_id
    WHERE s.status = 'ativa'
      AND (s.codigos && CAST(:cods AS text[])
           OR to_tsvector('portuguese', s.titulo || ' ' || s.sintoma || ' ' || s.solucao)
              @@ websearch_to_tsquery('portuguese', :q))
    ORDER BY por_codigo DESC, relevancia DESC, s.aprovado_em DESC
    LIMIT :n
"""


def _cortar(t: str) -> str:
    return t if len(t) <= MAX_TEXTO else t[:MAX_TEXTO] + " […]"


async def buscar(s: AsyncSession, consulta: str, limite: int = 5) -> list[dict[str, Any]]:
    linhas = await s.execute(
        text(_SQL_BUSCA),
        {"cods": extrair_codigos(consulta), "q": consulta, "n": max(1, min(limite, 10))},
    )
    return [
        {
            "solucao_id": r.id,
            "titulo": r.titulo,
            "sintoma": _cortar(r.sintoma),
            "solucao": _cortar(r.solucao),
            "codigos": r.codigos,
            "fontes": r.fontes,
            "aprovada_por": r.analista,
            "aprovada_em": r.aprovado_em,
            "especificacao_numero": r.especificacao_numero,
            "chamado_numero": r.chamado_numero,
            "casou_por": "codigo" if r.por_codigo else "texto",
        }
        for r in linhas
    ]


@router.get("/solucoes")
async def listar_solucoes(request: Request, status: str | None = None) -> list[dict[str, Any]]:
    async with request.app.state.sessionmaker() as s:
        linhas = await s.execute(
            text("""SELECT s.id, s.titulo, s.codigos, s.status, s.analista, s.aprovado_em,
                    s.revogado_por, s.revogado_em, s.motivo_revogacao, s.especificacao_id,
                    s.chamado_id, e.numero AS especificacao_numero
                    FROM solucao_conhecida s JOIN especificacao e ON e.id = s.especificacao_id
                    WHERE CAST(:st AS text) IS NULL OR s.status = :st
                    ORDER BY s.aprovado_em DESC"""),
            {"st": status},
        )
        return [dict(r._mapping) for r in linhas]
