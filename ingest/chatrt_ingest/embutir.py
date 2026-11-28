"""Gera embeddings dos trechos pendentes (sem vetor ou com vetor de outro modelo). Retomável."""

from __future__ import annotations

import logging

from app.embeddings import EmbeddingProvider
from sqlalchemy import Engine, text

log = logging.getLogger(__name__)


def texto_para_embedding(
    identificador: str, caminho: str, contexto: str | None, texto: str, redacao: str | None
) -> str:
    """Embedding contextual: norma › caminho + caput/ancestrais + texto (ADR 0005/0007).

    Um inciso como "I - 0,9%" sozinho não significa nada; com "LC 214/2025 › art. 346" e o caput,
    a busca vetorial encontra.
    """
    partes = [f"{identificador} › {caminho}"]
    if contexto:
        partes.append(contexto)
    partes.append(texto)
    if redacao == "anterior":
        partes.append("[redação anterior, não mais vigente]")
    return "\n".join(partes)


def _vetor_sql(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in v) + "]"


def embutir_pendentes(engine: Engine, provider: EmbeddingProvider, lote: int = 256) -> int:
    total = 0
    while True:
        with engine.begin() as conn:
            linhas = conn.execute(
                text("""
                SELECT t.id, d.identificador, t.caminho_hierarquico, t.contexto, t.texto,
                       t.metadados->>'redacao' AS redacao
                FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
                -- só versões ativas: versões substituídas não entram na busca, não gastam CPU/API
                WHERE d.status = 'ativo' AND (t.embedding IS NULL OR t.embedding_modelo <> :m)
                ORDER BY t.id LIMIT :n
                """),
                {"m": provider.identificador, "n": lote},
            ).all()
            if not linhas:
                return total
            vetores = provider.embutir_documentos(
                [
                    texto_para_embedding(
                        r.identificador, r.caminho_hierarquico, r.contexto, r.texto, r.redacao
                    )
                    for r in linhas
                ]
            )
            conn.execute(
                text("""UPDATE trecho SET embedding = CAST(:v AS vector), embedding_modelo = :m
                        WHERE id = :id"""),
                [
                    {"v": _vetor_sql(v), "m": provider.identificador, "id": r.id}
                    for r, v in zip(linhas, vetores, strict=True)
                ],
            )
        total += len(linhas)
        log.info("embeddings: %d trechos", total)
