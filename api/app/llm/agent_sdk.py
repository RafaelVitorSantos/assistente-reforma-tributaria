"""Modo `agent_sdk` (padrão): Claude Agent SDK, autenticado pela assinatura do Claude Code.

- Autenticação: CLAUDE_CODE_OAUTH_TOKEN (gerado com `claude setup-token` no host). O container não
  enxerga o login do host, por isso o token vai pelo .env. Uso pessoal, sujeito aos termos da
  Anthropic (ver README).
- `tools=[]` desliga TODAS as ferramentas nativas do Claude Code (Bash, Read, Edit); o assistente só
  enxerga as nossas, expostas por um servidor MCP em processo (`mcp__chatrt__<nome>`).
- `setting_sources=[]`: não carrega configurações do usuário/projeto do Claude Code.
- O SDK não aceita um histórico de turnos do assistente como entrada; o histórico da conversa vai
  como transcrição no prompt.
"""

from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator, Callable, Sequence
from typing import Any

from app.llm.base import (
    ErroLLM,
    Evento,
    Ferramenta,
    FerramentaChamada,
    FerramentaResultado,
    Fim,
    Mensagem,
    TextoDelta,
    executar_ferramenta,
)

log = logging.getLogger(__name__)
SERVIDOR = "chatrt"
PREFIXO = f"mcp__{SERVIDOR}__"
MAX_TURNOS = 10


def montar_prompt(historico: Sequence[Mensagem]) -> str:
    if not historico or historico[-1].papel != "user":
        raise ErroLLM("o histórico deve terminar com uma mensagem do usuário")
    *anteriores, atual = historico
    if not anteriores:
        return atual.conteudo
    linhas = [
        f"[{'usuário' if m.papel == 'user' else 'assistente'}]: {m.conteudo}" for m in anteriores
    ]
    return (
        "<historico_da_conversa>\n" + "\n\n".join(linhas) + "\n</historico_da_conversa>\n\n"
        f"Pergunta atual: {atual.conteudo}"
    )


class AgentSdkLLMProvider:
    def __init__(
        self,
        modelo: str,
        oauth_token: str | None,
        *,
        effort: str = "medium",
        query_fn: Callable[..., AsyncIterator[Any]] | None = None,
    ) -> None:
        if not oauth_token and query_fn is None:
            raise ErroLLM(
                "falta configurar o acesso ao Claude: abra Configurações no ChatRT "
                "(ou defina CLAUDE_CODE_OAUTH_TOKEN no .env)"
            )
        if os.environ.get("ANTHROPIC_API_KEY"):
            log.warning(
                "ANTHROPIC_API_KEY definida no ambiente com LLM_PROVIDER=agent_sdk: o CLI pode "
                "preferir a chave (cobrança por API). Deixe-a vazia para usar a assinatura."
            )
        self._modelo = modelo
        self._token = oauth_token
        self._effort = effort
        self._query_fn = query_fn

    @property
    def nome(self) -> str:
        return f"agent_sdk/{self._modelo}"

    def opcoes(self, system: str, ferramentas: Sequence[Ferramenta]) -> Any:
        from claude_agent_sdk import ClaudeAgentOptions, create_sdk_mcp_server, tool

        sdk_tools = []
        for f in ferramentas:

            async def handler(args: dict[str, Any], _f: Ferramenta = f) -> dict[str, Any]:
                texto, erro = await executar_ferramenta(_f, args)
                return {"content": [{"type": "text", "text": texto}], "is_error": erro}

            sdk_tools.append(tool(f.nome, f.descricao, f.schema)(handler))
        servidor = create_sdk_mcp_server(name=SERVIDOR, version="1.0.0", tools=sdk_tools)
        return ClaudeAgentOptions(
            system_prompt=system,
            tools=[],  # nenhuma ferramenta nativa do Claude Code
            mcp_servers={SERVIDOR: servidor},
            allowed_tools=[f"{PREFIXO}{f.nome}" for f in ferramentas],
            model=self._modelo,
            effort=self._effort,  # type: ignore[arg-type]
            max_turns=MAX_TURNOS,
            include_partial_messages=True,
            setting_sources=[],
            env={"CLAUDE_CODE_OAUTH_TOKEN": self._token} if self._token else {},
        )

    async def responder(
        self, system: str, historico: Sequence[Mensagem], ferramentas: Sequence[Ferramenta]
    ) -> AsyncIterator[Evento]:
        from claude_agent_sdk import (
            AssistantMessage,
            ResultMessage,
            StreamEvent,
            ToolResultBlock,
            ToolUseBlock,
            UserMessage,
            query,
        )

        consulta = self._query_fn or query
        nomes: dict[str, str] = {}
        fim: Fim | None = None
        async for msg in consulta(
            prompt=montar_prompt(historico), options=self.opcoes(system, ferramentas)
        ):
            if isinstance(msg, StreamEvent):
                ev = msg.event or {}
                delta = ev.get("delta") or {}
                if ev.get("type") == "content_block_delta" and delta.get("type") == "text_delta":
                    yield TextoDelta(delta.get("text", ""))
            elif isinstance(msg, AssistantMessage):
                # o texto já veio em StreamEvent (include_partial_messages); aqui só as chamadas
                for b in msg.content:
                    if isinstance(b, ToolUseBlock):
                        nome = b.name.removeprefix(PREFIXO)
                        nomes[b.id] = nome
                        yield FerramentaChamada(b.id, nome, dict(b.input or {}))
            elif isinstance(msg, UserMessage) and isinstance(msg.content, list):
                for b in msg.content:
                    if isinstance(b, ToolResultBlock):
                        yield FerramentaResultado(
                            b.tool_use_id, nomes.get(b.tool_use_id, "?"), bool(b.is_error)
                        )
            elif isinstance(msg, ResultMessage):
                if msg.is_error:
                    raise ErroLLM(
                        f"Agent SDK terminou com erro ({msg.subtype}): {msg.errors or msg.result}"
                    )
                # Não sair do `async for` aqui: fechar o gerador do SDK no meio da iteração gera
                # "aclose(): asynchronous generator is already running". O ResultMessage é a última
                # mensagem; o Fim sai depois que o SDK encerra a consulta.
                fim = Fim(self._modelo, msg.stop_reason, dict(msg.usage or {}), msg.total_cost_usd)
        if fim is not None:
            yield fim
