"""Modo `api`: SDK oficial da Anthropic, loop de ferramentas manual com streaming.

- Streaming com `eager_input_streaming` nas ferramentas; a entrada é validada por nós antes de
  executar (com eager streaming o servidor não valida).
- SEM fallback de recusa (decisão do especialista em 28/11/2026): uma recusa encerra a resposta e
  fica registrada no log, para o eval continuar comparável (sempre o mesmo modelo). Documentação do
  parâmetro desligado: https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback
- Sem `temperature` e sem `tool_choice` forçado (400 nos modelos atuais); pensamento adaptativo é o
  padrão do modelo; profundidade via `output_config.effort`.
- `cache_control` automático: system prompt + ferramentas são estáveis entre turnos.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Sequence
from typing import Any

from app.llm.base import (
    ErroLLM,
    Evento,
    Ferramenta,
    FerramentaChamada,
    FerramentaResultado,
    Fim,
    Mensagem,
    Recusa,
    TextoDelta,
    executar_ferramenta,
)

log = logging.getLogger(__name__)
MAX_RODADAS = 10  # rodadas de ferramenta por resposta
MAX_JSON_RETRIES = 2


class ApiLLMProvider:
    def __init__(
        self,
        modelo: str,
        api_key: str | None,
        *,
        effort: str = "medium",
        max_tokens: int = 64000,
        cliente: Any | None = None,
    ) -> None:
        if cliente is None:
            if not api_key:
                raise ErroLLM(
                    "falta configurar o acesso ao Claude: abra Configurações no ChatRT "
                    "(ou defina ANTHROPIC_API_KEY no .env)"
                )
            from anthropic import AsyncAnthropic

            cliente = AsyncAnthropic(api_key=api_key)
        # Any: os blocos de resposta são tratados pelo campo `type` (união de ~19 tipos no SDK)
        self._cliente: Any = cliente
        self._modelo = modelo
        self._effort = effort
        self._max_tokens = max_tokens

    @property
    def nome(self) -> str:
        return f"api/{self._modelo}"

    def _tools(self, ferramentas: Sequence[Ferramenta]) -> list[dict[str, Any]]:
        return [
            {
                "name": f.nome,
                "description": f.descricao,
                "input_schema": f.schema,
                "eager_input_streaming": True,
            }
            for f in ferramentas
        ]

    async def responder(
        self, system: str, historico: Sequence[Mensagem], ferramentas: Sequence[Ferramenta]
    ) -> AsyncIterator[Evento]:
        por_nome = {f.nome: f for f in ferramentas}
        mensagens: list[dict[str, Any]] = [
            {"role": m.papel, "content": m.conteudo} for m in historico
        ]
        tools = self._tools(ferramentas)
        retries = 0
        for _ in range(MAX_RODADAS):
            try:
                async with self._cliente.messages.stream(
                    model=self._modelo,
                    max_tokens=self._max_tokens,
                    system=system,
                    messages=mensagens,
                    tools=tools,
                    output_config={"effort": self._effort},
                    cache_control={"type": "ephemeral"},
                ) as stream:
                    async for ev in stream:
                        if ev.type == "text":
                            yield TextoDelta(ev.text)
                    resposta = await stream.get_final_message()
                retries = 0
            except ValueError:
                # JSON de ferramenta que o SDK não conseguiu interpretar: refaz o turno (limitado).
                retries += 1
                if retries > MAX_JSON_RETRIES:
                    raise
                continue

            mensagens.append({"role": "assistant", "content": resposta.content})
            if resposta.stop_reason == "refusal":
                det = getattr(resposta, "stop_details", None)
                log.warning(
                    "recusa do modelo %s (categoria=%s): resposta encerrada, sem fallback",
                    resposta.model,
                    getattr(det, "category", None),
                )
                yield Recusa(getattr(det, "category", None), getattr(det, "explanation", None))
                yield Fim(resposta.model, "refusal", _uso(resposta))
                return
            if resposta.stop_reason == "pause_turn":
                continue
            chamadas = [b for b in resposta.content if b.type == "tool_use"]
            if not chamadas:
                yield Fim(resposta.model, resposta.stop_reason, _uso(resposta))
                return
            if resposta.stop_reason == "max_tokens":
                raise ErroLLM("entrada de ferramenta truncada (max_tokens)")

            for b in chamadas:
                yield FerramentaChamada(b.id, b.name, b.input if isinstance(b.input, dict) else {})
            resultados = await asyncio.gather(
                *[self._executar(por_nome, b.name, b.input) for b in chamadas]
            )
            blocos = []
            for b, (texto, erro) in zip(chamadas, resultados, strict=True):
                yield FerramentaResultado(b.id, b.name, erro)
                blocos.append(
                    {"type": "tool_result", "tool_use_id": b.id, "content": texto, "is_error": erro}
                )
            # todos os resultados numa única mensagem (preserva chamadas paralelas)
            mensagens.append({"role": "user", "content": blocos})
        raise ErroLLM(f"limite de {MAX_RODADAS} rodadas de ferramentas atingido")

    async def _executar(
        self, por_nome: dict[str, Ferramenta], nome: str, entrada: Any
    ) -> tuple[str, bool]:
        f = por_nome.get(nome)
        if f is None:
            return json.dumps({"erro": f"ferramenta desconhecida: {nome}"}), True
        return await executar_ferramenta(f, entrada)


def _uso(resposta: Any) -> dict[str, Any]:
    u = getattr(resposta, "usage", None)
    if u is None:
        return {}
    campos = (
        "input_tokens",
        "output_tokens",
        "cache_read_input_tokens",
        "cache_creation_input_tokens",
    )
    return {c: getattr(u, c, None) for c in campos if getattr(u, c, None) is not None}
