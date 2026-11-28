"""Interface do LLM (ADR 0009). Duas implementações com o MESMO contrato:

- `agent_sdk` (padrão, self-hosted com assinatura do Claude Code): Claude Agent SDK, que roda o loop
  de ferramentas no CLI embutido, autenticado por CLAUDE_CODE_OAUTH_TOKEN.
- `api` (CI e quem preferir chave de API): SDK da Anthropic, loop de ferramentas no nosso código.

Quem chama (o chat da Fase 2) só conhece `responder()`: entrega system prompt, histórico e
ferramentas, e recebe eventos em streaming. As ferramentas são sempre as NOSSAS (buscar_legislacao):
nenhuma ferramenta nativa do Claude Code (Bash, Read…) é exposta.
"""

from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import jsonschema

from app.logging_config import mascarar

log = logging.getLogger(__name__)


class ErroLLM(RuntimeError):
    pass


@dataclass(frozen=True)
class Ferramenta:
    nome: str
    descricao: str
    schema: dict[str, Any]  # JSON Schema do input (object, additionalProperties: false)
    executar: Callable[[dict[str, Any]], Awaitable[str]]


@dataclass(frozen=True)
class Mensagem:
    papel: Literal["user", "assistant"]
    conteudo: str


# ---- eventos em streaming ----


@dataclass(frozen=True)
class TextoDelta:
    texto: str


@dataclass(frozen=True)
class FerramentaChamada:
    id: str
    nome: str
    entrada: dict[str, Any]


@dataclass(frozen=True)
class FerramentaResultado:
    id: str
    nome: str
    erro: bool


@dataclass(frozen=True)
class Recusa:
    categoria: str | None
    explicacao: str | None = None


@dataclass(frozen=True)
class Fim:
    modelo: str | None
    motivo: str | None
    uso: dict[str, Any] = field(default_factory=dict)
    custo_usd: float | None = None  # só o modo agent_sdk informa


Evento = TextoDelta | FerramentaChamada | FerramentaResultado | Recusa | Fim


class LLMProvider(Protocol):
    @property
    def nome(self) -> str: ...

    def responder(
        self, system: str, historico: Sequence[Mensagem], ferramentas: Sequence[Ferramenta]
    ) -> AsyncIterator[Evento]: ...


async def executar_ferramenta(f: Ferramenta, entrada: Any) -> tuple[str, bool]:
    """Valida a entrada contra o schema e executa. Retorna (texto, erro).

    A entrada vem do modelo: é dado não confiável. Schema inválido ou exceção viram resultado de
    erro (o modelo pode corrigir e tentar de novo), nunca exceção que derruba a conversa.
    """
    try:
        jsonschema.validate(entrada, f.schema)
    except jsonschema.ValidationError as exc:
        return json.dumps(
            {"erro": "entrada inválida", "detalhe": exc.message}, ensure_ascii=False
        ), True
    try:
        return await f.executar(entrada), False
    except Exception as exc:
        log.exception("ferramenta %s falhou", f.nome)
        return json.dumps(
            {"erro": mascarar(f"{type(exc).__name__}: {exc}")[:500]}, ensure_ascii=False
        ), True
