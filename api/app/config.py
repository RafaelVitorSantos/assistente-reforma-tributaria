import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import SecretStr, field_validator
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
    embedding_provider: Literal["bge_m3", "bge_m3_onnx", "voyage"] = "bge_m3_onnx"
    embedding_model: str | None = None  # vazio = padrão do provedor (BAAI/bge-m3 | voyage-4)
    # Precisa casar com a coluna `trecho.embedding vector(N)` da migration 0001.
    embedding_dim: int = 1024
    voyage_api_key: SecretStr | None = None
    # bge_m3_onnx (ADR 0025): int8 sem torch; descarrega o modelo após `embedding_ocioso_s` sem uso.
    embedding_onnx_dir: str = "models/bge-m3-int8"
    embedding_onnx_repo: str | None = None  # vazio = repositório padrão do provedor
    embedding_threads: int = 0  # 0 = automático (metade dos núcleos, entre 1 e 4)
    embedding_ocioso_s: float = 300

    # Busca híbrida (Fase 2). Reranker desligado por padrão: só liga se o eval de recuperação
    # melhorar.
    busca_k: int = 12  # trechos enviados ao LLM (8 a 15, PROMPT.md)
    busca_candidatos: int = 80  # por canal, antes da fusão (50 até o Decreto 12.955; ADR 0024)
    # normalização do ts_rank_cd (bits do PostgreSQL: 1 = log do tamanho, 2 = tamanho, 32 = r/(r+1))
    busca_norma_texto: int = 34  # 2|32: divide pelo tamanho (eval de recuperação, 29/11/2026)
    # penalidade suave por comprimento na cobertura: cobertura / (1 + ln(1 + tamanho/escala))
    busca_escala_tamanho: float = 800  # eval de recuperação, 29/11/2026 (ADR 0014)
    busca_reranker: Literal["nenhum", "bge"] = "nenhum"
    busca_reranker_modelo: str = "BAAI/bge-reranker-v2-m3"
    busca_reranker_candidatos: int = 30

    # Chat (Fase 2). PROMPTS_DIR vazio = <repo>/prompts (local) ou /app/prompts (volume no compose).
    prompts_dir: str | None = None
    chat_max_historico: int = 20  # mensagens anteriores da conversa enviadas ao LLM
    chat_max_simultaneos: int = 6  # turnos em andamento; acima disso o /chat responde 429
    chat_pre_carregar_embeddings: bool = (
        True  # carrega o BGE-M3 na subida (evita ~2 min na 1ª busca)
    )

    # Fase 4: tela admin da ingestão. ADMIN_TOKEN vazio = sem autenticação (uso pessoal local).
    admin_token: SecretStr | None = None
    coletor_hora: int = 4  # coleta diária, hora de Brasília

    cors_origins: list[str] = ["http://localhost:3001"]

    # Sistema fiscal da empresa (Delphi): integração futura. Só existe "indisponivel".
    conector_sistema: str = "indisponivel"

    # Instalação Windows (ADR 0025): o chatrt.ps1 passa o caminho do .env para a tela Configurações
    # gravar a credencial e a hora da coleta. Vazio (Docker, dev, testes) = tela só de leitura.
    chatrt_env_file: str | None = None

    @field_validator(
        "claude_code_oauth_token", "anthropic_api_key", "voyage_api_key", mode="before"
    )
    @classmethod
    def _vazio_e_nenhum(cls, v: Any) -> Any:
        # `CHAVE=` no .env não é credencial
        return None if isinstance(v, str) and not v.strip() else v


@lru_cache
def get_settings() -> Settings:
    return Settings()


# chaves que a tela Configurações grava no .env e que os processos recarregam sem reiniciar
CHAVES_EDITAVEIS = ("LLM_PROVIDER", "CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY", "COLETOR_HORA")
_LINHA = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")


def arquivo_env() -> Path | None:
    caminho = os.environ.get("CHATRT_ENV_FILE")
    return Path(caminho) if caminho else None


def ler_env(caminho: Path) -> dict[str, str]:
    valores: dict[str, str] = {}
    for linha in caminho.read_text(encoding="utf-8-sig").splitlines():
        if m := _LINHA.match(linha):
            valores[m.group(1)] = m.group(2).strip()
    return valores


def gravar_env(caminho: Path, novos: dict[str, str]) -> None:
    """Troca ou acrescenta chaves, mantendo o resto. Regrava o mesmo arquivo (mantém a permissão
    que o instalador deu: só o usuário do Windows lê)."""
    linhas = caminho.read_text(encoding="utf-8-sig").splitlines() if caminho.exists() else []
    faltam = dict(novos)
    saida = []
    for linha in linhas:
        m = _LINHA.match(linha)
        if m and m.group(1) in faltam:
            chave = m.group(1)
            saida.append(f"{chave}={faltam.pop(chave)}")
        else:
            saida.append(linha)
    saida += [f"{k}={v}" for k, v in faltam.items()]
    with caminho.open("w", encoding="utf-8", newline="\r\n") as f:
        f.write("\n".join(saida) + "\n")


def recarregar_do_arquivo() -> None:
    """Relê do .env as chaves editáveis (a tela Configurações pode tê-las mudado)."""
    caminho = arquivo_env()
    if caminho is None or not caminho.exists():
        return
    valores = ler_env(caminho)
    for chave in CHAVES_EDITAVEIS:
        if valores.get(chave):
            os.environ[chave] = valores[chave]
        else:
            os.environ.pop(chave, None)
    get_settings.cache_clear()
