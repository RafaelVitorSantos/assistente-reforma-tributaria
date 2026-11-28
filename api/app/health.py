from typing import Any

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

router = APIRouter(tags=["health"])


@router.get("/health")
async def liveness() -> dict[str, str]:
    """Processo de pé. Não toca no banco (para o orquestrador não matar a API por causa do DB)."""
    return {"status": "ok"}


@router.get("/health/ready")
async def readiness(request: Request, response: Response) -> dict[str, Any]:
    """Pronto para atender: banco acessível, pgvector instalado e migrations aplicadas."""
    engine: AsyncEngine = request.app.state.engine
    checks: dict[str, Any] = {}
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            checks["database"] = "ok"
            vector = await conn.scalar(
                text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
            )
            checks["pgvector"] = vector or "ausente"
            revisao = await conn.scalar(text("SELECT version_num FROM alembic_version"))
            checks["migration"] = revisao or "nenhuma"
    except Exception as exc:
        checks.setdefault("database", "erro")
        checks["erro"] = type(exc).__name__

    pronto = (
        checks.get("database") == "ok"
        and checks.get("pgvector") not in (None, "ausente")
        and checks.get("migration") not in (None, "nenhuma")
        and "erro" not in checks
    )
    if not pronto:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "ok" if pronto else "indisponivel", "checks": checks}
