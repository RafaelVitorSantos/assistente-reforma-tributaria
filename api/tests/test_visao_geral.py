"""Visão geral de norma (ementa e estrutura primeiro), data da norma e versão interna oculta."""

import asyncio
import json
from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from sqlalchemy import Engine, text

from app.busca.busca import buscar
from app.busca.consulta import analisar
from app.busca.dispositivo import chave_da_fonte
from app.config import Settings
from app.db import criar_engine, criar_sessionmaker
from app.ferramentas import ContextoFerramentas, criar_ferramentas
from app.llm.base import executar_ferramenta
from tests.test_busca import EmbeddingFalso


def test_analise_de_visao_geral() -> None:
    casos = {
        "Me explique sobre a LC 227": (["LC 227/%"], True),
        "Quais os principais temas da LC 227/2026?": (["LC 227/%"], True),
        "Do que trata a Lei Complementar 214?": (["LC 214/%"], True),
        "Resumo do Ato Conjunto RFB/CGIBS 4/2026": (["Ato Conjunto RFB/CGIBS 4/%"], True),
        "O que é o split payment na LC 214?": (["LC 214/%"], False),  # tem assunto
        "O que diz o art. 346 da LC 214/2025?": (["LC 214/%"], False),  # dispositivo
        "Qual a alíquota de teste da CBS?": ([], False),
    }
    for pergunta, (normas, visao) in casos.items():
        c = analisar(pergunta)
        assert (c.normas, c.visao_geral) == (normas, visao), pergunta
    assert chave_da_fonte("ementa") == "ementa" and chave_da_fonte("Aviso") == "aviso"


@pytest.fixture
def base(banco_migrado: Engine) -> Iterator[Engine]:
    emb = EmbeddingFalso()
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))
        for ident, versao, dn, pub, h, trechos in [
            (
                "LC 227/2026",
                "planalto-2026-11-30",
                "2026-01-13",
                "2026-01-14",
                "a",
                [
                    ("ementa", "ementa", "Institui o Comitê Gestor do IBS (CGIBS) e o ITCMD."),
                    ("estrutura", "estrutura", "Estrutura da LC 227/2026: TÍTULO I – DO CGIBS"),
                    ("artigo", "art1", "Art. 1º Fica instituído o CGIBS."),
                ],
            ),
            (
                "LC 214/2025",
                "planalto-2026-11-30",
                "2025-01-16",
                "2025-01-16",
                "b",
                [
                    ("ementa", "ementa", "Institui o IBS, a CBS e o IS."),
                    ("artigo", "art31", "Art. 31. O split payment segrega o IBS e a CBS."),
                ],
            ),
        ]:
            doc = c.execute(
                text("""INSERT INTO documento_fonte (tipo, identificador, versao, orgao,
                    url_oficial, hash_conteudo, data_norma, data_publicacao, vigencia_inicio)
                    VALUES ('lc', :i, :v, 'PR', 'https://x', :h, :dn, :p, :p) RETURNING id"""),
                {"i": ident, "v": versao, "h": h * 64, "dn": dn, "p": pub},
            ).scalar_one()
            for ordem, (tipo, chave, texto_) in enumerate(trechos):
                c.execute(
                    text("""INSERT INTO trecho (documento_id, chave_dispositivo,
                        caminho_hierarquico, tipo_trecho, ordem, texto, vigencia_inicio,
                        embedding, embedding_modelo)
                        VALUES (:d, :c, :c, :t, :o, :x, '2025-01-01', CAST(:e AS vector), :m)"""),
                    {
                        "d": doc,
                        "c": chave,
                        "t": tipo,
                        "o": ordem - 2,
                        "x": texto_,
                        "e": str(emb._v(texto_)),
                        "m": emb.identificador,
                    },
                )
    yield banco_migrado
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))


def _rodar(base: Engine, f: Any) -> Any:
    async def rodar() -> Any:
        eng = criar_engine(base.url.render_as_string(hide_password=False))
        try:
            return await f(criar_sessionmaker(eng))
        finally:
            await eng.dispose()

    return asyncio.run(rodar())


@pytest.mark.integracao
def test_busca_poe_ementa_e_estrutura_primeiro_so_na_visao_geral(base: Engine) -> None:
    async def f(sm: Any) -> tuple[list[str], list[str]]:
        async with sm() as s:
            a = await buscar(s, EmbeddingFalso(), "Me explique sobre a LC 227", date(2026, 11, 30))
            b = await buscar(
                s, EmbeddingFalso(), "O que é o split payment na LC 214?", date(2026, 11, 30)
            )
        return (
            [f"{t.norma} {t.chave}" for t in a.trechos[:2]],
            [t.chave for t in b.trechos[:1]],
        )

    topo_a, topo_b = _rodar(base, f)
    assert topo_a == ["LC 227/2026 ementa", "LC 227/2026 estrutura"]
    assert topo_b != ["ementa"]


@pytest.mark.integracao
def test_ferramenta_devolve_data_da_norma_e_esconde_versao_de_coleta(base: Engine) -> None:
    async def f(sm: Any) -> dict[str, Any]:
        ctx = ContextoFerramentas(sm, EmbeddingFalso(), Settings(), date(2026, 11, 30))
        busca = {x.nome: x for x in criar_ferramentas(ctx)}["buscar_legislacao"]
        saida, erro = await executar_ferramenta(busca, {"consulta": "Me explique sobre a LC 227"})
        assert not erro
        return dict(json.loads(saida))

    r = _rodar(base, f)
    norma = r["normas"]["LC 227/2026"]
    assert isinstance(norma.pop("documento_id"), int)  # citável como [[doc:ID]]
    assert norma == {
        "data_da_norma": "2026-01-13",
        "publicacao": "2026-01-14",
        "vigencia_desde": "2026-01-14",
    }
    assert all("versao" not in t for t in r["trechos"])  # "planalto-…" não vai para o modelo
    assert "planalto-" not in json.dumps(r)
