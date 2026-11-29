"""Busca híbrida com filtro de vigência (PROMPT.md, regras de RAG; ADR 0014).

Três canais, combinados por Reciprocal Rank Fusion (k = 60, pesos iguais até haver eval completo):
1. texto completo (`tsv`, pt_unaccent): OR dos lexemas da pergunta + expansão por sinônimos;
2. exato: chaves de dispositivo reconhecidas na pergunta (`art346`, `regra:VC02-50`…) e o índice
   literal (`tsv_simples`) para códigos;
3. vetor (BGE-M3, cosseno), só com vetores do provedor ativo.

Filtro SEMPRE aplicado: trecho vigente na data de referência, `busca_padrao`, versão ativa do
documento (NTs: a janela do texto já escolhe a versão). Opcional: reranker (cross-encoder) sobre os
melhores candidatos, atrás de `BUSCA_RERANKER`.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.busca.consulta import ConsultaAnalisada, analisar
from app.embeddings.base import EmbeddingProvider

K_RRF = 60
TIPOS_DOCUMENTO = ("lei", "lc", "ec", "nt", "ato", "tabela")

# Filtro aplicado nos três canais (repetido literalmente em cada consulta): trecho vigente na data,
# busca_padrao, versão ativa (NT: a janela do texto escolhe a versão) e tipos de documento pedidos.
_SQL_TEXTO = """
    WITH lex AS (
        SELECT DISTINCT x FROM unnest(tsvector_to_array(
            to_tsvector('pt_unaccent', replace(:consulta, '/', ' ')))) x
    ), q AS (
        SELECT to_tsquery('pt_unaccent', coalesce(nullif(array_to_string(ARRAY(
            SELECT quote_literal(x) FROM lex), ' | '), ''), 'zzzz')) AS q,
            ARRAY(SELECT x FROM lex) AS termos
    )
    SELECT t.id FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id, q
    WHERE t.tsv @@ q.q
      AND t.busca_padrao
      AND t.vigencia @> CAST(:data AS date)
      AND (d.tipo = 'nt' OR d.status = 'ativo')
      AND d.tipo = ANY(CAST(:tipos AS text[]))
    -- 1º: quantos termos DISTINTOS da pergunta o trecho cobre (célula de tabela com 1 termo não
    -- ganha de dispositivo que cobre a pergunta); 2º: rank normalizado pelo tamanho
    ORDER BY cardinality(ARRAY(SELECT unnest(tsvector_to_array(t.tsv))
                               INTERSECT SELECT unnest(q.termos)))
             / (1 + ln(1 + length(t.texto) / CAST(:escala AS float))) DESC,
             ts_rank_cd(t.tsv, q.q, CAST(:norma AS integer)) DESC, t.id
    LIMIT :n
"""

_SQL_EXATO = """
    SELECT t.id FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
    WHERE (t.chave_dispositivo = ANY(CAST(:chaves AS text[]))
           OR (CAST(:termos AS text) <> ''
               AND t.tsv_simples @@ websearch_to_tsquery('pt_simples', :termos)))
      AND t.busca_padrao
      AND t.vigencia @> CAST(:data AS date)
      AND (d.tipo = 'nt' OR d.status = 'ativo')
      AND d.tipo = ANY(CAST(:tipos AS text[]))
    ORDER BY (t.chave_dispositivo = ANY(CAST(:chaves AS text[]))) DESC,
             ts_rank_cd(t.tsv_simples, websearch_to_tsquery('pt_simples', :termos)) DESC, t.id
    LIMIT :n
"""

_SQL_VETOR = """
    SELECT t.id FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
    WHERE t.embedding IS NOT NULL AND t.embedding_modelo = :modelo
      AND t.busca_padrao
      AND t.vigencia @> CAST(:data AS date)
      AND (d.tipo = 'nt' OR d.status = 'ativo')
      AND d.tipo = ANY(CAST(:tipos AS text[]))
    ORDER BY t.embedding <=> CAST(:vetor AS vector)
    LIMIT :n
"""

_SQL_DETALHES = """
    SELECT t.id, t.chave_dispositivo, t.caminho_hierarquico, t.tipo_trecho, t.texto, t.contexto,
           t.vigencia_inicio, t.vigencia_fim, t.metadados AS meta_trecho,
           d.identificador, d.tipo AS tipo_documento, d.versao, d.url_oficial, d.titulo
    FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
    WHERE t.id = ANY(CAST(:ids AS bigint[]))
"""

_SQL_REGRAS = """
    SELECT r.trecho_id, r.codigo, r.metadados, rv.crt, rv.modelo, rv.situacao, rv.vigencia_inicio,
           rv.vigencia_fim, rv.precisao, rv.fonte, rv.nota
    FROM regra_validacao r JOIN regra_vigencia rv ON rv.regra_validacao_id = r.id
    WHERE r.trecho_id = ANY(CAST(:ids AS bigint[]))
    ORDER BY r.trecho_id, rv.modelo, rv.crt
"""


@dataclass
class TrechoRecuperado:
    id: int
    norma: str
    tipo_documento: str
    versao: str
    caminho: str
    tipo_trecho: str
    chave: str
    texto: str
    contexto: str | None
    vigencia_inicio: date
    vigencia_fim: date | None
    url_oficial: str
    score: float
    canais: dict[str, int] = field(default_factory=dict)  # canal -> posição (1 = primeiro)
    regra: dict[str, Any] | None = None  # regra de NT: situação por CRT x modelo, alertas


@dataclass
class ResultadoBusca:
    consulta: ConsultaAnalisada
    data_referencia: date
    trechos: list[TrechoRecuperado]
    tempos_ms: dict[str, float] = field(default_factory=dict)


def rrf(
    rankings: dict[str, Sequence[int]], k: int = K_RRF
) -> list[tuple[int, float, dict[str, int]]]:
    """Reciprocal Rank Fusion: soma de 1/(k + posição) em cada canal."""
    pontos: dict[int, float] = {}
    canais: dict[int, dict[str, int]] = {}
    for canal, ids in rankings.items():
        for pos, i in enumerate(ids, start=1):
            pontos[i] = pontos.get(i, 0.0) + 1.0 / (k + pos)
            canais.setdefault(i, {})[canal] = pos
    return sorted(((i, s, canais[i]) for i, s in pontos.items()), key=lambda x: (-x[1], x[0]))


class Reranker:
    """Cross-encoder (BAAI/bge-reranker-v2-m3) carregado sob demanda."""

    def __init__(self, modelo: str) -> None:
        self._nome = modelo
        self._m: Any = None

    def pontuar(self, consulta: str, textos: Sequence[str]) -> list[float]:
        if self._m is None:
            from sentence_transformers import CrossEncoder

            self._m = CrossEncoder(self._nome, max_length=512)
        pares = [(consulta, t) for t in textos]
        # um lote só (todos os candidatos) e entrada truncada em 512 tokens (max_length)
        notas = self._m.predict(pares, batch_size=max(1, len(pares)), show_progress_bar=False)
        return [float(x) for x in notas]


async def buscar(
    sessao: AsyncSession,
    embeddings: EmbeddingProvider,
    pergunta: str,
    data_referencia: date,
    *,
    tipos: Sequence[str] | None = None,
    k: int = 12,
    candidatos: int = 50,
    reranker: Reranker | None = None,
    reranker_candidatos: int = 30,
    norma_texto: int = 34,
    escala_tamanho: float = 800,
) -> ResultadoBusca:
    tempos: dict[str, float] = {}
    t0 = time.perf_counter()
    consulta = analisar(pergunta)
    base = {
        "data": data_referencia,
        "tipos": list(tipos or TIPOS_DOCUMENTO),
        "n": candidatos,
    }
    t = time.perf_counter()
    vetor = await asyncio.to_thread(embeddings.embutir_consulta, pergunta)
    tempos["embedding"] = (time.perf_counter() - t) * 1000

    t = time.perf_counter()
    texto_ids = [
        r[0]
        for r in await sessao.execute(
            text(_SQL_TEXTO),
            {
                **base,
                "consulta": consulta.texto_expandido,
                "norma": norma_texto,
                "escala": escala_tamanho,
            },
        )
    ]
    exato_ids: list[int] = []
    if consulta.chaves or consulta.termos_exatos:
        exato_ids = [
            r[0]
            for r in await sessao.execute(
                text(_SQL_EXATO),
                {**base, "chaves": consulta.chaves, "termos": " OR ".join(consulta.termos_exatos)},
            )
        ]
    await sessao.execute(text("SET LOCAL hnsw.ef_search = 200"))
    await sessao.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
    vetor_ids = [
        r[0]
        for r in await sessao.execute(
            text(_SQL_VETOR),
            {**base, "modelo": embeddings.identificador, "vetor": str(vetor)},
        )
    ]
    tempos["sql"] = (time.perf_counter() - t) * 1000

    fundidos = rrf({"texto": texto_ids, "exato": exato_ids, "vetor": vetor_ids})
    limite = max(k, reranker_candidatos if reranker else k)
    escolhidos = fundidos[:limite]
    detalhes = await _detalhes(sessao, [i for i, _s, _c in escolhidos])
    trechos = [_montar(detalhes[i], s, c) for i, s, c in escolhidos if i in detalhes]
    if reranker is not None and trechos:
        t = time.perf_counter()
        notas = await asyncio.to_thread(
            reranker.pontuar, pergunta, [f"{x.caminho}\n{x.texto[:2000]}" for x in trechos]
        )
        for x, nota in zip(trechos, notas, strict=True):
            x.score = nota
        trechos.sort(key=lambda x: -x.score)
        tempos["reranker"] = (time.perf_counter() - t) * 1000
    trechos = trechos[:k]
    await _anexar_regras(sessao, trechos)
    tempos["total"] = (time.perf_counter() - t0) * 1000
    return ResultadoBusca(consulta, data_referencia, trechos, tempos)


async def _detalhes(sessao: AsyncSession, ids: list[int]) -> dict[int, dict[str, Any]]:
    if not ids:
        return {}
    linhas = await sessao.execute(text(_SQL_DETALHES), {"ids": ids})
    return {r.id: dict(r._mapping) for r in linhas}


def _montar(r: dict[str, Any], score: float, canais: dict[str, int]) -> TrechoRecuperado:
    return TrechoRecuperado(
        id=r["id"],
        norma=r["identificador"],
        tipo_documento=r["tipo_documento"],
        versao=r["versao"],
        caminho=r["caminho_hierarquico"],
        tipo_trecho=r["tipo_trecho"],
        chave=r["chave_dispositivo"],
        texto=r["texto"],
        contexto=r["contexto"],
        vigencia_inicio=r["vigencia_inicio"],
        vigencia_fim=r["vigencia_fim"],
        url_oficial=r["url_oficial"],
        score=score,
        canais=canais,
    )


async def _anexar_regras(sessao: AsyncSession, trechos: list[TrechoRecuperado]) -> None:
    """Regra de NT: situação por CRT x modelo (ADR 0006/0010), alertas e precedência (ADR 0012)."""
    ids = [x.id for x in trechos if x.tipo_trecho == "regra_validacao"]
    if not ids:
        return
    por_trecho: dict[int, dict[str, Any]] = {}
    for r in await sessao.execute(text(_SQL_REGRAS), {"ids": ids}):
        info = por_trecho.setdefault(
            r.trecho_id,
            {
                "codigo": r.codigo,
                "situacoes": [],
                "alertas": (r.metadados or {}).get("alertas", []),
                "precedencia": (r.metadados or {}).get("precedencia"),
                "removida_por": (r.metadados or {}).get("removida_por"),
                "modelos_fonte": (r.metadados or {}).get("modelos_fonte"),
            },
        )
        info["situacoes"].append(
            {
                "crt": r.crt,
                "modelo": r.modelo,
                "situacao": r.situacao,
                "inicio": r.vigencia_inicio,
                "fim": r.vigencia_fim,
                "precisao": r.precisao,
                "fonte": r.fonte,
                "nota": r.nota,
            }
        )
    for x in trechos:
        x.regra = por_trecho.get(x.id)
