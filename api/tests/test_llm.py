"""LLMProvider: os dois modos com clientes falsos + smoke test real do modo api (com chave)."""

import asyncio
import logging
import os
from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import pytest

from app.config import Settings
from app.llm import (
    ErroLLM,
    Evento,
    Ferramenta,
    FerramentaChamada,
    FerramentaResultado,
    Fim,
    Mensagem,
    Recusa,
    TextoDelta,
    criar_llm,
)
from app.llm.agent_sdk import AgentSdkLLMProvider, montar_prompt
from app.llm.api import ApiLLMProvider
from app.llm.base import executar_ferramenta

SCHEMA_SOMA = {
    "type": "object",
    "properties": {"a": {"type": "integer"}, "b": {"type": "integer"}},
    "required": ["a", "b"],
    "additionalProperties": False,
}


async def _somar(args: dict[str, Any]) -> str:
    return str(args["a"] + args["b"])


SOMAR = Ferramenta("somar", "Soma dois inteiros.", SCHEMA_SOMA, _somar)
PERGUNTA = [Mensagem("user", "Quanto é 1234 + 4321? Use a ferramenta somar.")]


def _coletar(gen: AsyncIterator[Evento]) -> list[Evento]:
    async def run() -> list[Evento]:
        return [e async for e in gen]

    return asyncio.run(run())


# ---- validação de ferramentas ----


def test_entrada_invalida_vira_resultado_de_erro() -> None:
    texto, erro = asyncio.run(executar_ferramenta(SOMAR, {"a": "1"}))
    assert erro and "entrada inválida" in texto


def test_excecao_na_ferramenta_vira_erro_mascarado() -> None:
    async def explode(args: dict[str, Any]) -> str:
        raise RuntimeError("falhou para o CNPJ 12.345.678/0001-95")

    texto, erro = asyncio.run(
        executar_ferramenta(Ferramenta("x", "x", {"type": "object"}, explode), {})
    )
    assert erro and "[CNPJ]" in texto and "12.345.678" not in texto


# ---- modo api (cliente falso) ----


class _Stream:
    def __init__(self, textos: list[str], final: Any) -> None:
        self._textos, self._final = textos, final

    async def __aenter__(self) -> "_Stream":
        return self

    async def __aexit__(self, *exc: object) -> bool:
        return False

    async def _eventos(self) -> AsyncIterator[Any]:
        for t in self._textos:
            yield SimpleNamespace(type="text", text=t)

    def __aiter__(self) -> AsyncIterator[Any]:
        return self._eventos()

    async def get_final_message(self) -> Any:
        return self._final


class _Mensagens:
    def __init__(self, roteiro: list[_Stream]) -> None:
        self.roteiro = roteiro
        self.chamadas: list[dict[str, Any]] = []

    def stream(self, **kw: Any) -> _Stream:
        self.chamadas.append({**kw, "messages": list(kw["messages"])})
        return self.roteiro.pop(0)


def _msg(stop: str, *blocos: Any) -> Any:
    return SimpleNamespace(
        stop_reason=stop,
        content=list(blocos),
        model="claude-sonnet-5-5",
        usage=SimpleNamespace(input_tokens=10, output_tokens=5),
        stop_details=None,
    )


def test_modo_api_executa_ferramenta_e_devolve_resultado() -> None:
    uso = SimpleNamespace(type="tool_use", id="t1", name="somar", input={"a": 1234, "b": 4321})
    msgs = _Mensagens(
        [
            _Stream(
                ["Vou somar. "],
                _msg("tool_use", SimpleNamespace(type="text", text="Vou somar. "), uso),
            ),
            _Stream(
                ["Resultado: 5555."],
                _msg("end_turn", SimpleNamespace(type="text", text="Resultado: 5555.")),
            ),
        ]
    )
    llm = ApiLLMProvider("claude-sonnet-5-5", None, cliente=SimpleNamespace(messages=msgs))
    eventos = _coletar(llm.responder("sistema", PERGUNTA, [SOMAR]))

    assert [type(e) for e in eventos] == [
        TextoDelta,
        FerramentaChamada,
        FerramentaResultado,
        TextoDelta,
        Fim,
    ]
    assert eventos[1] == FerramentaChamada("t1", "somar", {"a": 1234, "b": 4321})
    assert eventos[2] == FerramentaResultado("t1", "somar", False)
    # 2ª chamada leva o tool_result numa única mensagem de usuário
    ultima = msgs.chamadas[1]["messages"][-1]
    assert ultima["role"] == "user"
    assert ultima["content"] == [
        {"type": "tool_result", "tool_use_id": "t1", "content": "5555", "is_error": False}
    ]
    # parâmetros da requisição
    req = msgs.chamadas[0]
    assert "fallbacks" not in req and "betas" not in req  # recusa para, sem fallback
    assert req["tools"][0]["eager_input_streaming"] is True
    assert req["output_config"] == {"effort": "medium"}
    assert "tool_choice" not in req and "temperature" not in req


def test_modo_api_recusa_para_e_fica_no_log(caplog: pytest.LogCaptureFixture) -> None:
    final = _msg("refusal")
    final.stop_details = SimpleNamespace(category="cyber", explanation="x")
    msgs = _Mensagens([_Stream([], final)])
    llm = ApiLLMProvider("m", None, cliente=SimpleNamespace(messages=msgs))
    with caplog.at_level(logging.WARNING, logger="app.llm.api"):
        eventos = _coletar(llm.responder("s", PERGUNTA, []))
    assert eventos[0] == Recusa("cyber", "x") and isinstance(eventos[1], Fim)
    assert len(eventos) == 2 and len(msgs.chamadas) == 1  # não tenta outro modelo
    assert any("recusa" in r.message and "cyber" in r.message for r in caplog.records)


def test_modo_api_sem_chave_explica() -> None:
    with pytest.raises(ErroLLM, match="ANTHROPIC_API_KEY"):
        ApiLLMProvider("m", None)


# ---- modo agent_sdk (query falsa) ----


def test_modo_agent_sdk_converte_mensagens_em_eventos() -> None:
    from claude_agent_sdk import (
        AssistantMessage,
        ResultMessage,
        StreamEvent,
        ToolResultBlock,
        ToolUseBlock,
        UserMessage,
    )

    capturado: dict[str, Any] = {}

    async def query_falsa(prompt: str, options: Any) -> AsyncIterator[Any]:
        capturado.update(prompt=prompt, options=options)
        yield StreamEvent(
            uuid="u",
            session_id="s",
            event={
                "type": "content_block_delta",
                "delta": {"type": "text_delta", "text": "Somando."},
            },
        )
        yield AssistantMessage(
            content=[ToolUseBlock(id="t1", name="mcp__chatrt__somar", input={"a": 1, "b": 2})],
            model="m",
        )
        yield UserMessage(content=[ToolResultBlock(tool_use_id="t1", is_error=False)])
        yield ResultMessage(
            subtype="success",
            duration_ms=1,
            duration_api_ms=1,
            is_error=False,
            num_turns=2,
            session_id="s",
            stop_reason="end_turn",
            total_cost_usd=0.01,
            usage={"input_tokens": 3},
        )

    llm = AgentSdkLLMProvider("claude-sonnet-5-5", "tok-teste", query_fn=query_falsa)
    eventos = _coletar(llm.responder("sistema", PERGUNTA, [SOMAR]))
    assert eventos == [
        TextoDelta("Somando."),
        FerramentaChamada("t1", "somar", {"a": 1, "b": 2}),
        FerramentaResultado("t1", "somar", False),
        Fim("claude-sonnet-5-5", "end_turn", {"input_tokens": 3}, 0.01),
    ]
    opt = capturado["options"]
    assert opt.tools == []  # nenhuma ferramenta nativa do Claude Code
    assert opt.allowed_tools == ["mcp__chatrt__somar"]
    assert set(opt.mcp_servers) == {"chatrt"}
    assert opt.setting_sources == []
    assert opt.env == {"CLAUDE_CODE_OAUTH_TOKEN": "tok-teste"}
    assert opt.model == "claude-sonnet-5-5" and opt.system_prompt == "sistema"


def test_modo_agent_sdk_erro_vira_excecao() -> None:
    from claude_agent_sdk import ResultMessage

    async def query_falsa(prompt: str, options: Any) -> AsyncIterator[Any]:
        yield ResultMessage(
            subtype="error_during_execution",
            duration_ms=1,
            duration_api_ms=1,
            is_error=True,
            num_turns=1,
            session_id="s",
            result="falha de auth",
        )

    llm = AgentSdkLLMProvider("m", "tok", query_fn=query_falsa)
    with pytest.raises(ErroLLM, match="falha de auth"):
        _coletar(llm.responder("s", PERGUNTA, []))


def test_historico_vira_transcricao_no_prompt() -> None:
    p = montar_prompt(
        [
            Mensagem("user", "O que é CBS?"),
            Mensagem("assistant", "Uma contribuição."),
            Mensagem("user", "E a alíquota de teste?"),
        ]
    )
    assert p.startswith("<historico_da_conversa>")
    assert "[assistente]: Uma contribuição." in p and p.endswith(
        "Pergunta atual: E a alíquota de teste?"
    )
    assert montar_prompt([Mensagem("user", "oi")]) == "oi"


def test_factory_padrao_e_agent_sdk_e_exige_token() -> None:
    assert Settings().llm_provider == "agent_sdk"
    with pytest.raises(ErroLLM, match="claude setup-token"):
        criar_llm(Settings(llm_provider="agent_sdk", claude_code_oauth_token=None))


# ---- smoke test real (modo api), só com ANTHROPIC_API_KEY no ambiente (CI) ----


@pytest.mark.llm_real
@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="sem ANTHROPIC_API_KEY")
def test_modo_api_real_usa_ferramenta() -> None:
    llm = ApiLLMProvider(
        os.environ.get("LLM_MODEL", "claude-sonnet-5-5"),
        os.environ["ANTHROPIC_API_KEY"],
        effort="low",
        max_tokens=4000,
    )
    eventos = _coletar(llm.responder("Responda em português, curto.", PERGUNTA, [SOMAR]))
    assert any(isinstance(e, FerramentaChamada) and e.nome == "somar" for e in eventos)
    assert "5555" in "".join(e.texto for e in eventos if isinstance(e, TextoDelta)).replace(".", "")
