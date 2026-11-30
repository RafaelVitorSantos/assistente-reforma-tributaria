"""Provedor PADRÃO (ADR 0005, revisto): BGE-M3 local, sem chave e sem chamada externa.

- Vetores densos de 1024 dimensões, normalizados (cosseno = produto interno).
- O modelo (~2,2 GB) é baixado do Hugging Face no 1º uso e fica no cache (HF_HOME; no Docker, um
  volume). Carregamento preguiçoso: a API e os testes não pagam esse custo ao iniciar.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from typing import Any

from app.embeddings.base import ErroEmbedding, validar_dimensao
from app.logging_config import mascarar

DIMENSAO_BGE_M3 = 1024
MODELO_PADRAO = "BAAI/bge-m3"
# Teto de tokens por texto. Os trechos são curtos (dispositivo + caput); o limite só protege contra
# um anexo anômalo travar a CPU.
MAX_SEQ = 2048


def _carregar_padrao(nome: str) -> Any:
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as exc:  # dependência principal; só falta se o ambiente estiver quebrado
        raise ErroEmbedding("sentence-transformers não instalado: pip install -e ./api") from exc
    modelo = SentenceTransformer(nome)
    modelo.max_seq_length = MAX_SEQ
    return modelo


class BgeM3LocalProvider:
    def __init__(
        self,
        modelo: str = MODELO_PADRAO,
        dimensao: int = DIMENSAO_BGE_M3,
        *,
        lote: int = 16,
        carregar: Callable[[str], Any] = _carregar_padrao,
    ) -> None:
        if dimensao != DIMENSAO_BGE_M3:
            raise ErroEmbedding(f"BGE-M3 gera {DIMENSAO_BGE_M3} dimensões, não {dimensao}")
        self._nome = modelo
        self._lote = lote
        self._carregar = carregar
        self._st: Any = None
        # pré-carga na subida da API e a 1ª busca podem chegar juntas: carrega uma vez só
        self._trava = threading.Lock()

    @property
    def identificador(self) -> str:
        return f"bge_m3/{self._nome}@{DIMENSAO_BGE_M3}"

    @property
    def dimensao(self) -> int:
        return DIMENSAO_BGE_M3

    def _modelo(self) -> Any:
        if self._st is None:
            with self._trava:
                if self._st is None:
                    self._st = self._carregar(self._nome)
        return self._st

    def embutir_documentos(self, textos: Sequence[str]) -> list[list[float]]:
        if not textos:
            return []
        matriz = self._modelo().encode(
            list(textos), batch_size=self._lote, normalize_embeddings=True, show_progress_bar=False
        )
        vetores = [list(map(float, v)) for v in matriz]
        validar_dimensao(vetores, DIMENSAO_BGE_M3, len(textos))
        return vetores

    def embutir_consulta(self, texto: str) -> list[float]:
        # Mesmo rodando local, mascarar mantém o comportamento idêntico entre provedores.
        return self.embutir_documentos([mascarar(texto)])[0]
