"""Gera embeddings dos trechos pendentes (sem vetor ou com vetor de outro modelo). Retomável.

Cache permanente (ADR 0016): chave = (identificador do modelo, SHA-256 do texto exato embutido).
Texto idêntico, inclusive norma, caminho, caput/ancestrais e marca de redação, reaproveita o vetor;
o resto é calculado uma vez por texto distinto. Reingestões não recalculam nada que já foi visto.
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass

from app.embeddings import EmbeddingProvider
from sqlalchemy import Connection, Engine, text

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


def hash_texto(texto_embutido: str) -> str:
    return hashlib.sha256(texto_embutido.encode("utf-8")).hexdigest()


def _vetor_sql(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.7g}" for x in v) + "]"


@dataclass
class ResultadoEmbutir:
    trechos: int = 0
    calculados: int = 0  # textos distintos enviados ao provedor
    reaproveitados: int = 0  # trechos resolvidos pelo cache sem chamar o provedor


# Mesmo critério da busca (app/busca/busca.py): NTs entram em todas as versões (a vigência de cada
# versão é a janela do texto); as demais normas, só na versão ativa.
_PENDENTES = text("""
    SELECT t.id, d.identificador, t.caminho_hierarquico, t.contexto, t.texto,
           t.metadados->>'redacao' AS redacao
    FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
    WHERE (d.tipo = 'nt' OR d.status = 'ativo')
      AND (t.embedding IS NULL OR t.embedding_modelo <> :m)
      AND t.id > :depois
    ORDER BY t.id LIMIT :n
""")


def _no_cache(conn: Connection, modelo: str, hashes: list[str]) -> set[str]:
    return set(
        conn.execute(
            text("""SELECT hash_texto FROM embedding_cache
                    WHERE modelo = :m AND hash_texto = ANY(CAST(:h AS text[]))"""),
            {"m": modelo, "h": hashes},
        ).scalars()
    )


def embutir_pendentes(
    engine: Engine, provider: EmbeddingProvider, lote: int = 256
) -> ResultadoEmbutir:
    """Resolve os pendentes em lotes de `lote` trechos; só o que falta no cache vai ao provedor."""
    modelo = provider.identificador
    res = ResultadoEmbutir()
    depois = 0
    while True:
        with engine.begin() as conn:
            linhas = conn.execute(_PENDENTES, {"m": modelo, "n": lote, "depois": depois}).all()
            if not linhas:
                return res
            depois = linhas[-1].id
            textos = {
                r.id: texto_para_embedding(
                    r.identificador, r.caminho_hierarquico, r.contexto, r.texto, r.redacao
                )
                for r in linhas
            }
            hashes = {i: hash_texto(t) for i, t in textos.items()}
            conhecidos = _no_cache(conn, modelo, list(set(hashes.values())))
            faltam: dict[str, str] = {}  # hash -> texto, um por texto distinto
            for i, h in hashes.items():
                if h not in conhecidos:
                    faltam.setdefault(h, textos[i])
            if faltam:
                vetores = provider.embutir_documentos(list(faltam.values()))
                conn.execute(
                    text("""INSERT INTO embedding_cache (modelo, hash_texto, embedding)
                            VALUES (:m, :h, CAST(:v AS vector)) ON CONFLICT DO NOTHING"""),
                    [
                        {"m": modelo, "h": h, "v": _vetor_sql(v)}
                        for h, v in zip(faltam, vetores, strict=True)
                    ],
                )
            conn.execute(
                text("""UPDATE trecho t SET embedding = c.embedding, embedding_modelo = c.modelo
                        FROM embedding_cache c
                        WHERE t.id = :id AND c.modelo = :m AND c.hash_texto = :h"""),
                [{"id": i, "m": modelo, "h": h} for i, h in hashes.items()],
            )
        res.trechos += len(linhas)
        res.calculados += len(faltam)
        res.reaproveitados += sum(1 for h in hashes.values() if h in conhecidos)
        log.info(
            "embeddings: %d trechos (%d textos calculados, %d trechos do cache)",
            res.trechos,
            res.calculados,
            res.reaproveitados,
        )


def semear_cache(engine: Engine, modelo: str, lote: int = 2000) -> int:
    """Copia para o cache os vetores já gravados em trechos (uso único, na adoção do cache).

    Devolve quantos trechos embutidos foram lidos.

    Válido porque texto_para_embedding não mudou desde a criação (git log de embutir.py): o vetor
    de um trecho embutido com `modelo` é o vetor do texto que ele gera hoje.
    """
    total = 0
    depois = 0
    while True:
        with engine.begin() as conn:
            linhas = conn.execute(
                text("""
                SELECT t.id, d.identificador, t.caminho_hierarquico, t.contexto, t.texto,
                       t.metadados->>'redacao' AS redacao
                FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
                WHERE t.embedding_modelo = :m AND t.id > :depois
                ORDER BY t.id LIMIT :n
                """),
                {"m": modelo, "n": lote, "depois": depois},
            ).all()
            if not linhas:
                return total
            depois = linhas[-1].id
            conn.execute(
                text("""INSERT INTO embedding_cache (modelo, hash_texto, embedding)
                        SELECT :m, :h, t.embedding FROM trecho t WHERE t.id = :id
                        ON CONFLICT DO NOTHING"""),
                [
                    {
                        "m": modelo,
                        "id": x.id,
                        "h": hash_texto(
                            texto_para_embedding(
                                x.identificador,
                                x.caminho_hierarquico,
                                x.contexto,
                                x.texto,
                                x.redacao,
                            )
                        ),
                    }
                    for x in linhas
                ],
            )
            total += len(linhas)
