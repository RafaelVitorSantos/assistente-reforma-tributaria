from app.config import Settings
from app.llm.base import (
    ErroLLM,
    Evento,
    Ferramenta,
    FerramentaChamada,
    FerramentaResultado,
    Fim,
    LLMProvider,
    Mensagem,
    Recusa,
    TextoDelta,
)

__all__ = [
    "ErroLLM",
    "Evento",
    "Ferramenta",
    "FerramentaChamada",
    "FerramentaResultado",
    "Fim",
    "LLMProvider",
    "Mensagem",
    "Recusa",
    "TextoDelta",
    "criar_llm",
]


def criar_llm(settings: Settings) -> LLMProvider:
    """LLM_PROVIDER=agent_sdk (padrão, assinatura do Claude Code) | api (chave de API)."""
    if settings.llm_provider == "agent_sdk":
        from app.llm.agent_sdk import AgentSdkLLMProvider

        token = settings.claude_code_oauth_token
        return AgentSdkLLMProvider(
            settings.llm_model,
            token.get_secret_value() if token else None,
            effort=settings.llm_effort,
        )
    if settings.llm_provider == "api":
        from app.llm.api import ApiLLMProvider

        chave = settings.anthropic_api_key
        return ApiLLMProvider(
            settings.llm_model,
            chave.get_secret_value() if chave else None,
            effort=settings.llm_effort,
            max_tokens=settings.llm_max_tokens,
        )
    raise ErroLLM(f"LLM_PROVIDER desconhecido: {settings.llm_provider}")
