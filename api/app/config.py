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

    anthropic_api_key: SecretStr | None = None
    llm_model: str = "claude-sonnet-5-5"

    embedding_provider: str = "local"
    embedding_model: str = "BAAI/bge-m3"
    # Precisa casar com a coluna `trecho.embedding vector(N)` da migration 0001.
    embedding_dim: int = 1024

    cors_origins: list[str] = ["http://localhost:3001"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
