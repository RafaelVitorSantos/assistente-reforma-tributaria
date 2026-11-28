"""Alternativa local: BGE-M3 (sem chamada externa). Requer o extra: pip install -e ".[local]".

Vetores densos de 1024 dimensões, normalizados (similaridade de cosseno = produto interno).
"""

from collections.abc import Sequence
from typing import Any

from app.embeddings.base import ErroEmbedding, validar_dimensao
from app.logging_config import mascarar

DIMENSAO_BGE_M3 = 1024


class BgeM3LocalProvider:
    def __init__(
        self, modelo: str = "BAAI/bge-m3", dimensao: int = DIMENSAO_BGE_M3, *, lote: int = 16
    ) -> None:
        if dimensao != DIMENSAO_BGE_M3:
            raise ErroEmbedding(f"BGE-M3 gera {DIMENSAO_BGE_M3} dimensões, não {dimensao}")
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise ErroEmbedding(
                'EMBEDDING_PROVIDER=local exige o extra opcional: pip install -e ".[local]"'
            ) from exc
        self._st: Any = SentenceTransformer(modelo)
        self._modelo = modelo
        self._lote = lote

    @property
    def identificador(self) -> str:
        return f"local/{self._modelo}@{DIMENSAO_BGE_M3}"

    @property
    def dimensao(self) -> int:
        return DIMENSAO_BGE_M3

    def embutir_documentos(self, textos: Sequence[str]) -> list[list[float]]:
        if not textos:
            return []
        matriz = self._st.encode(list(textos), batch_size=self._lote, normalize_embeddings=True)
        vetores = [list(map(float, v)) for v in matriz]
        validar_dimensao(vetores, DIMENSAO_BGE_M3, len(textos))
        return vetores

    def embutir_consulta(self, texto: str) -> list[float]:
        # Mesmo rodando local, mascarar mantém o comportamento idêntico entre provedores.
        return self.embutir_documentos([mascarar(texto)])[0]
