from app.config import Settings
from app.embeddings.base import EmbeddingProvider, ErroEmbedding

__all__ = ["MODELO_PADRAO_POR_PROVEDOR", "EmbeddingProvider", "ErroEmbedding", "criar_provider"]

# EMBEDDING_MODEL vazio => modelo padrão do provedor escolhido
MODELO_PADRAO_POR_PROVEDOR = {
    "bge_m3": "BAAI/bge-m3",
    "bge_m3_onnx": "BAAI/bge-m3",
    "voyage": "voyage-4",
}


def criar_provider(settings: Settings) -> EmbeddingProvider:
    """EMBEDDING_PROVIDER=bge_m3_onnx (padrão, leve) | bge_m3 (torch) | voyage (API)."""
    provedor = settings.embedding_provider
    modelo = settings.embedding_model or MODELO_PADRAO_POR_PROVEDOR.get(provedor, "")
    if provedor == "bge_m3":
        from app.embeddings.bge_m3_local import BgeM3LocalProvider

        return BgeM3LocalProvider(modelo, settings.embedding_dim)
    if provedor == "bge_m3_onnx":
        from pathlib import Path

        from app.embeddings.bge_m3_onnx import REPO_ONNX_PADRAO, BgeM3OnnxProvider

        return BgeM3OnnxProvider(
            modelo,
            settings.embedding_dim,
            diretorio=Path(settings.embedding_onnx_dir),
            repo=settings.embedding_onnx_repo or REPO_ONNX_PADRAO,
            threads=settings.embedding_threads,
            ocioso_s=settings.embedding_ocioso_s,
        )
    if provedor == "voyage":
        from app.embeddings.voyage import VoyageEmbeddingProvider

        chave = settings.voyage_api_key.get_secret_value() if settings.voyage_api_key else None
        return VoyageEmbeddingProvider(modelo, settings.embedding_dim, chave)
    raise ErroEmbedding(f"EMBEDDING_PROVIDER desconhecido: {provedor}")
