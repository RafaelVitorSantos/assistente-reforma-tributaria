"""Busca híbrida: análise da consulta, RRF e a busca no banco com filtro de vigência."""

import asyncio
import hashlib
from collections.abc import Iterator, Sequence
from datetime import date

import pytest
from sqlalchemy import Engine, text

from app.busca.busca import buscar, rrf
from app.busca.consulta import analisar
from app.db import criar_engine, criar_sessionmaker


def test_chaves_exatas_da_pergunta() -> None:
    c = analisar("O que dizem o art. 346 e o artigo 81-A? E a regra VC02-50, o CST 410 e o 000001?")
    assert {"art346", "art81-a", "regra:VC02-50", "cst:410", "cclasstrib:000001"} <= set(c.chaves)
    assert "regra:2026-11" not in c.chaves


def test_expansao_por_sinonimos() -> None:
    c = analisar("Como funciona o split payment?")
    assert "pagamento cindido" in c.expansoes
    assert "split payment" not in c.expansoes  # o termo presente não é repetido


def test_fim_da_transicao_expande_para_o_texto_da_norma() -> None:
    # a lei diz "extintos a partir de 2033"; o usuário diz "cobrança plena" ou "deixam de existir"
    for pergunta in (
        "Quando o IBS e a CBS começam a ser cobrados de forma plena?",
        "Em que ano termina a transição para o IBS e a CBS?",
        "Em que ano o ICMS e o ISS deixam de existir?",
    ):
        assert "2033" in analisar(pergunta).expansoes, pergunta
        assert "ficam extintos a partir de 2033" in analisar(pergunta).expansoes, pergunta


def test_2033_sozinho_nao_dispara_expansao() -> None:
    c = analisar("Qual o percentual do IBS em 2033?")
    assert "ficam extintos a partir de 2033" not in c.expansoes
    assert "fim da transição" not in c.expansoes


def test_rrf_soma_os_canais() -> None:
    fundidos = rrf({"texto": [1, 2, 3], "vetor": [3, 1], "exato": []})
    assert [i for i, _s, _c in fundidos][:2] == [1, 3]  # aparecem nos dois canais
    assert fundidos[0][2] == {"texto": 1, "vetor": 2}


class EmbeddingFalso:
    """Vetor determinístico por palavra: suficiente para o canal vetorial ter ordem estável."""

    identificador = "falso/teste@1024"
    dimensao = 1024

    def _v(self, t: str) -> list[float]:
        v = [0.0] * 1024
        for p in t.lower().split():
            v[int(hashlib.md5(p.encode()).hexdigest(), 16) % 1024] += 1.0  # noqa: S324
        n = sum(x * x for x in v) ** 0.5 or 1.0
        return [x / n for x in v]

    def embutir_documentos(self, textos: Sequence[str]) -> list[list[float]]:
        return [self._v(t) for t in textos]

    def embutir_consulta(self, texto: str) -> list[float]:
        return self._v(texto)


HASH = "c" * 64


@pytest.fixture
def base_busca(banco_migrado: Engine) -> Iterator[Engine]:
    emb = EmbeddingFalso()
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))
        doc = c.execute(
            text("""INSERT INTO documento_fonte (tipo, identificador, versao, orgao, url_oficial,
                hash_conteudo) VALUES ('lc', 'LC TESTE BUSCA', 'v1', 'PR', 'https://x', :h)
                RETURNING id"""),
            {"h": HASH},
        ).scalar_one()
        for chave, cam, texto_, ini, fim in [
            (
                "art346",
                "art. 346",
                "Art. 346. Em 2026 a CBS será cobrada à alíquota de 0,9%.",
                "2026-01-01",
                None,
            ),
            (
                "art343",
                "art. 343",
                "Art. 343. Em 2026 o IBS será cobrado à alíquota de 0,1%.",
                "2026-01-01",
                None,
            ),
            (
                "art31",
                "art. 31",
                "Art. 31. Split payment: segregação na liquidação financeira.",
                "2026-01-01",
                None,
            ),
            (
                "art999",
                "art. 999",
                "Art. 999. Alíquota da CBS revogada.",
                "2025-01-01",
                "2025-12-31",
            ),
        ]:
            c.execute(
                text("""INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico,
                    tipo_trecho, ordem, texto, vigencia_inicio, vigencia_fim, embedding,
                    embedding_modelo) VALUES (:d, :c, :cam, 'artigo', 1, :t, :vi, :vf,
                    CAST(:e AS vector), :m)"""),
                {
                    "d": doc,
                    "c": chave,
                    "cam": cam,
                    "t": texto_,
                    "vi": ini,
                    "vf": fim,
                    "e": str(emb._v(texto_)),
                    "m": emb.identificador,
                },
            )
    yield banco_migrado
    with banco_migrado.begin() as c:  # não deixa dados para os outros testes
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))


@pytest.mark.integracao
def test_busca_filtra_vigencia_e_acha_o_dispositivo(base_busca: Engine) -> None:
    async def rodar() -> list[str]:
        eng = criar_engine(str(base_busca.url.render_as_string(hide_password=False)))
        mk = criar_sessionmaker(eng)
        try:
            async with mk() as s:
                r = await buscar(
                    s, EmbeddingFalso(), "alíquota de teste da CBS em 2026", date(2026, 11, 28), k=3
                )
                return [t.chave for t in r.trechos]
        finally:
            await eng.dispose()

    chaves = asyncio.run(rodar())
    assert chaves[0] == "art346"
    assert "art999" not in chaves  # fora da vigência na data de referência


@pytest.mark.integracao
def test_canal_exato_pela_chave(base_busca: Engine) -> None:
    async def rodar() -> tuple[str, dict[str, int]]:
        eng = criar_engine(str(base_busca.url.render_as_string(hide_password=False)))
        mk = criar_sessionmaker(eng)
        try:
            async with mk() as s:
                r = await buscar(s, EmbeddingFalso(), "o que diz o art. 31?", date(2026, 11, 28))
                return r.trechos[0].chave, r.trechos[0].canais
        finally:
            await eng.dispose()

    chave, canais = asyncio.run(rodar())
    assert chave == "art31" and canais.get("exato") == 1


def test_hierarquia_rebaixa_o_decreto_sem_excluir_nada() -> None:
    from app.busca.busca import PENALIDADE_HIERARQUIA, _rebaixar

    tipos = {1: "decreto", 2: "decreto", 3: "lc", 4: "lc", 5: "nt"}
    ids = [1, 2, 3, 4, 5]
    assert PENALIDADE_HIERARQUIA["decreto"] >= 3
    # com penalidade maior que a lista, o decreto vai para o fim, na mesma ordem relativa
    assert _rebaixar(ids, tipos) == [3, 4, 5, 1, 2]
    # sem decreto na lista, nada muda
    assert _rebaixar([3, 4, 5], tipos) == [3, 4, 5]
    # ninguém some
    assert sorted(_rebaixar(ids, tipos)) == ids
