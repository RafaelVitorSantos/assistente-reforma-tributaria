from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuração lida exclusivamente do ambiente / `.env` (segredos nunca no código)."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["dev", "test", "prod"] = "dev"
    log_level: str = "INFO"

    database_url: str = "postgresql+psycopg://chatrt:chatrt@localhost:5433/chatrt"

    # LLM (ADR 0009). agent_sdk = assinatura do Claude Code via CLAUDE_CODE_OAUTH_TOKEN (padrão,
    # uso pessoal self-hosted); api = ANTHROPIC_API_KEY (CI e quem preferir pagar por uso).
    llm_provider: Literal["agent_sdk", "api"] = "agent_sdk"
    claude_code_oauth_token: SecretStr | None = None
    anthropic_api_key: SecretStr | None = None
    llm_model: str = "claude-sonnet-5-5"
    llm_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    llm_max_tokens: int = 64000

    # Ver docs/adr/0005-provedor-de-embeddings.md. Padrão: BGE-M3 local (sem chave); Voyage é opção.
    embedding_provider: Literal["bge_m3", "voyage"] = "bge_m3"
    embedding_model: str | None = None  # vazio = padrão do provedor (BAAI/bge-m3 | voyage-4)
    # Precisa casar com a coluna `trecho.embedding vector(N)` da migration 0001.
    embedding_dim: int = 1024
    voyage_api_key: SecretStr | None = None

    cors_origins: list[str] = ["http://localhost:3001"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
