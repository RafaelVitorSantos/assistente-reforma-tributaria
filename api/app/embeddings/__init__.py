from app.config import Settings
from app.embeddings.base import EmbeddingProvider, ErroEmbedding

__all__ = ["EmbeddingProvider", "ErroEmbedding", "criar_provider"]


def criar_provider(settings: Settings) -> EmbeddingProvider:
    """Instancia o provedor configurado em EMBEDDING_PROVIDER (padrão: voyage)."""
    if settings.embedding_provider == "voyage":
        from app.embeddings.voyage import VoyageEmbeddingProvider

        chave = settings.voyage_api_key.get_secret_value() if settings.voyage_api_key else None
        return VoyageEmbeddingProvider(settings.embedding_model, settings.embedding_dim, chave)
    if settings.embedding_provider == "local":
        from app.embeddings.bge_m3_local import BgeM3LocalProvider

        return BgeM3LocalProvider(settings.embedding_model, settings.embedding_dim)
    raise ErroEmbedding(f"EMBEDDING_PROVIDER desconhecido: {settings.embedding_provider}")
