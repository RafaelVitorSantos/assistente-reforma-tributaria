from app.config import Settings
from app.embeddings.base import EmbeddingProvider, ErroEmbedding

__all__ = ["MODELO_PADRAO_POR_PROVEDOR", "EmbeddingProvider", "ErroEmbedding", "criar_provider"]

# EMBEDDING_MODEL vazio => modelo padrão do provedor escolhido
MODELO_PADRAO_POR_PROVEDOR = {"bge_m3": "BAAI/bge-m3", "voyage": "voyage-4"}


def criar_provider(settings: Settings) -> EmbeddingProvider:
    """EMBEDDING_PROVIDER=bge_m3 (padrão, local, sem chave) | voyage (API, exige VOYAGE_API_KEY)."""
    provedor = settings.embedding_provider
    modelo = settings.embedding_model or MODELO_PADRAO_POR_PROVEDOR.get(provedor, "")
    if provedor == "bge_m3":
        from app.embeddings.bge_m3_local import BgeM3LocalProvider

        return BgeM3LocalProvider(modelo, settings.embedding_dim)
    if provedor == "voyage":
        from app.embeddings.voyage import VoyageEmbeddingProvider

        chave = settings.voyage_api_key.get_secret_value() if settings.voyage_api_key else None
        return VoyageEmbeddingProvider(modelo, settings.embedding_dim, chave)
    raise ErroEmbedding(f"EMBEDDING_PROVIDER desconhecido: {provedor}")
