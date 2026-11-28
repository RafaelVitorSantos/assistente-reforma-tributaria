"""Provedor padrão: Voyage AI via API (SDK oficial `voyageai`)."""

from collections.abc import Sequence
from typing import Any, Protocol

from app.embeddings.base import ErroEmbedding, lotes, validar_dimensao
from app.logging_config import mascarar

# Limite do SDK (voyageai.VOYAGE_EMBED_BATCH_SIZE). O teto de caracteres é uma margem conservadora
# para não estourar o limite de tokens por requisição com trechos longos (anexos, tabelas).
MAX_ITENS_POR_LOTE = 128
MAX_CHARS_POR_LOTE = 200_000


class _ClienteVoyage(Protocol):
    def embed(
        self,
        texts: list[str],
        model: str | None = ...,
        input_type: str | None = ...,
        truncation: bool = ...,
        output_dtype: str | None = ...,
        output_dimension: int | None = ...,
    ) -> Any: ...


class VoyageEmbeddingProvider:
    def __init__(
        self,
        modelo: str,
        dimensao: int,
        api_key: str | None = None,
        *,
        cliente: _ClienteVoyage | None = None,
        max_retries: int = 3,
        timeout: float = 60.0,
    ) -> None:
        if cliente is None:
            if not api_key:
                raise ErroEmbedding("EMBEDDING_PROVIDER=voyage exige VOYAGE_API_KEY no .env")
            from voyageai.client import Client

            cliente = Client(api_key=api_key, max_retries=max_retries, timeout=timeout)
        self._cliente = cliente
        self._modelo = modelo
        self._dimensao = dimensao

    @property
    def identificador(self) -> str:
        return f"voyage/{self._modelo}@{self._dimensao}"

    @property
    def dimensao(self) -> int:
        return self._dimensao

    def _embutir(self, textos: Sequence[str], input_type: str) -> list[list[float]]:
        resultado: list[list[float]] = []
        for lote in lotes(textos, MAX_ITENS_POR_LOTE, MAX_CHARS_POR_LOTE):
            resp = self._cliente.embed(
                list(lote),
                model=self._modelo,
                input_type=input_type,
                # Sem truncamento silencioso: um trecho grande demais é erro de chunking a corrigir,
                # não algo para embutir pela metade.
                truncation=False,
                output_dimension=self._dimensao,
            )
            vetores = [list(map(float, v)) for v in resp.embeddings]
            validar_dimensao(vetores, self._dimensao, len(lote))
            resultado.extend(vetores)
        return resultado

    def embutir_documentos(self, textos: Sequence[str]) -> list[list[float]]:
        if not textos:
            return []
        return self._embutir(textos, "document")

    def embutir_consulta(self, texto: str) -> list[float]:
        return self._embutir([mascarar(texto)], "query")[0]
