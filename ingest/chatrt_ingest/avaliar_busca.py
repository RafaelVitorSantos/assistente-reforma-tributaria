"""Eval de RECUPERAÇÃO (sem LLM): a fonte esperada aparece entre os k primeiros trechos?

Para cada pergunta do eval que não é de abstenção: resolve as `fontes_esperadas` em trechos vigentes
na data de referência (mesmo resolvedor do `conferir-eval`), roda a busca híbrida e mede
acerto@1/3/5/10 (alguma fonte esperada entre os k primeiros), MRR e latência. Grava
`docs/relatorios/eval-recuperacao.md`. Com `--reranker`, mede também com o cross-encoder.
"""

from __future__ import annotations

import asyncio
import statistics
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from app.busca.busca import Reranker, buscar
from app.config import get_settings
from app.db import criar_engine, criar_sessionmaker, url_sync
from app.embeddings import criar_provider
from sqlalchemy import create_engine

from chatrt_ingest.eval_conferir import resolver

KS = (1, 3, 5, 10)


@dataclass
class ResultadoPergunta:
    id: str
    pergunta: str
    posicao: int | None  # 1ª posição de um trecho esperado (None = fora do top-k)
    latencia_ms: float
    top: list[str] = field(default_factory=list)


async def _rodar(
    perguntas: list[dict[str, Any]], com_reranker: bool, k: int
) -> list[ResultadoPergunta]:
    s = get_settings()
    eng_sync = create_engine(url_sync(s.database_url))
    eng = criar_engine(s.database_url)
    mk = criar_sessionmaker(eng)
    emb = criar_provider(s)
    rr = Reranker(s.busca_reranker_modelo) if com_reranker else None
    saida: list[ResultadoPergunta] = []
    try:
        async with mk() as ses:  # aquece o modelo de embeddings (e o reranker) fora da medição
            await buscar(ses, emb, "aquecimento", date(2026, 11, 28), k=3, reranker=rr)
        for p in perguntas:
            esperados: set[int] = set()
            for f in p["fontes_esperadas"]:
                esperados |= set(resolver(eng_sync, f, p["data_referencia"]).trechos)
            async with mk() as ses:
                r = await buscar(
                    ses,
                    emb,
                    p["pergunta"],
                    p["data_referencia"],
                    k=k,
                    candidatos=s.busca_candidatos,
                    reranker=rr,
                    reranker_candidatos=s.busca_reranker_candidatos,
                    norma_texto=s.busca_norma_texto,
                    escala_tamanho=s.busca_escala_tamanho,
                )
            pos = next((i for i, t in enumerate(r.trechos, 1) if t.id in esperados), None)
            saida.append(
                ResultadoPergunta(
                    p["id"],
                    p["pergunta"].strip(),
                    pos,
                    r.tempos_ms["total"],
                    [f"{t.norma} {t.caminho.split(' > ', 1)[-1]}"[:70] for t in r.trechos[:3]],
                )
            )
    finally:
        await eng.dispose()
        eng_sync.dispose()
    return saida


def _metricas(rs: list[ResultadoPergunta]) -> dict[str, float]:
    n = len(rs) or 1
    m = {f"acerto@{k}": sum(1 for r in rs if r.posicao and r.posicao <= k) / n for k in KS}
    m["MRR"] = sum(1 / r.posicao for r in rs if r.posicao) / n
    lat = sorted(r.latencia_ms for r in rs)
    m["latência p50 (ms)"] = statistics.median(lat) if lat else 0
    m["latência p95 (ms)"] = lat[int(0.95 * (len(lat) - 1))] if lat else 0
    return m


def avaliar(arquivo: Path, com_reranker: bool = False, k: int = 10) -> str:
    dados = yaml.safe_load(arquivo.read_text(encoding="utf-8"))
    perguntas = [p for p in dados["perguntas"] if not p["deve_abster"] and p["fontes_esperadas"]]
    linhas = [
        "# Eval de recuperação (sem LLM)",
        "",
        "Gerado por `python -m chatrt_ingest avaliar-busca`. Acerto@k: algum trecho de alguma",
        "fonte esperada (resolvida na data de referência) entre os k primeiros. Latência em CPU,",
        f"por consulta, depois do aquecimento do modelo. {len(perguntas)} perguntas (sem as de",
        "abstenção).",
        "",
    ]
    variantes = [("sem reranker", False)] + ([("com reranker", True)] if com_reranker else [])
    resultados = {nome: asyncio.run(_rodar(perguntas, rr, k)) for nome, rr in variantes}
    nomes = list(resultados)
    linhas += ["| métrica | " + " | ".join(nomes) + " |", "|---|" + "---:|" * len(nomes)]
    metricas = {nome: _metricas(rs) for nome, rs in resultados.items()}
    for chave in metricas[nomes[0]]:
        valores = []
        for nome in nomes:
            v = metricas[nome][chave]
            valores.append(f"{v:.0f}" if "ms" in chave else f"{v:.2f}")
        linhas.append(f"| {chave} | " + " | ".join(valores) + " |")
    for nome, rs in resultados.items():
        linhas += [
            "",
            f"## Por pergunta ({nome})",
            "",
            "| id | posição | ms | 3 primeiros |",
            "|---|---:|---:|---|",
        ]
        linhas += [
            f"| {r.id} | {r.posicao or '—'} | {r.latencia_ms:.0f} | {'; '.join(r.top)} |"
            for r in rs
        ]
    return "\n".join(linhas) + "\n"
