"""Etapa 1: versão, vigência, ambiente (homologação/produção) e link de cada NT."""

import asyncio
import json
from collections.abc import Iterator
from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.config import Settings
from app.db import criar_engine, criar_sessionmaker
from app.ferramentas import ContextoFerramentas, criar_ferramentas
from app.llm.base import executar_ferramenta
from app.normas.cronograma import DataCronograma, situacao_no_ambiente
from tests.test_busca import EmbeddingFalso

D = DataCronograma


# ------------------------------------------------------------------ regra da situação (unidade


def test_situacao_por_ambiente_dia_exato() -> None:
    datas = [D("01/07/2026", date(2026, 7, 1), "dia")]
    assert situacao_no_ambiente(datas, date(2026, 6, 30))["situacao"] == "prevista"
    assert situacao_no_ambiente(datas, date(2026, 7, 1)) == {
        "situacao": "em_vigor",
        "desde": "01/07/2026",
    }
    assert situacao_no_ambiente([], date(2026, 7, 1)) == {"situacao": "sem_data"}


def test_prazo_ate_e_datas_diferentes_ficam_incertas() -> None:
    ate = [D("26/10/2026", date(2026, 10, 26), "dia", ate=True)]
    assert situacao_no_ambiente(ate, date(2027, 1, 1))["situacao"] == "incerta"
    duas = [D("01/07/2026", date(2026, 7, 1), "dia"), D("03/08/2026", date(2026, 8, 3), "dia")]
    r = situacao_no_ambiente(duas, date(2026, 9, 1))
    assert r["situacao"] == "incerta" and r["datas_na_nt"] == ["01/07/2026", "03/08/2026"]
    ilegivel = [D("a definir", None, None)]
    assert situacao_no_ambiente(ilegivel, date(2026, 9, 1))["situacao"] == "incerta"


def test_precisao_de_mes_nao_vira_dia() -> None:
    mes = [D("01/2027", date(2027, 1, 1), "mes")]
    assert situacao_no_ambiente(mes, date(2026, 12, 31))["situacao"] == "prevista"
    assert situacao_no_ambiente(mes, date(2027, 1, 15))["situacao"] == "incerta"
    assert situacao_no_ambiente(mes, date(2027, 2, 1))["situacao"] == "em_vigor"
    dez = [D("12/2026", date(2026, 12, 1), "mes")]
    assert situacao_no_ambiente(dez, date(2027, 1, 1))["situacao"] == "em_vigor"


# ------------------------------------------------------------------ base (integração)

H = ("a1" * 32, "b2" * 32)


@pytest.fixture
def nt_duas_versoes(banco_migrado: Engine) -> Iterator[Engine]:
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))
        ids = []
        for (versao, pub, status), h in zip(
            [("1.00", "2026-05-25", "substituido"), ("1.10", "2026-08-04", "ativo")], H, strict=True
        ):
            doc = c.execute(
                text("""INSERT INTO documento_fonte (tipo, identificador, escopo, versao, orgao,
                    url_oficial, data_publicacao, hash_conteudo, status)
                    VALUES ('nt', 'NT 2099.001', 'nfe', :v, 'ENCAT', :u, :p, :h, :s)
                    RETURNING id"""),
                {
                    "v": versao,
                    "u": f"https://exemplo.invalid/nt-{versao}",
                    "p": pub,
                    "h": h,
                    "s": status,
                },
            ).scalar_one()
            trecho = c.execute(
                text("""INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico,
                    tipo_trecho, ordem, texto, vigencia_inicio)
                    VALUES (:d, 'cronograma', 'NT 2099.001 > cronograma', 'secao', -1,
                    'cronograma de teste', :p) RETURNING id"""),
                {"d": doc, "p": pub},
            ).scalar_one()
            ids.append((doc, trecho))
        # v1.00: alteração A em homologação 01/06/2026 e produção 15/06/2026
        # v1.10: a mesma alteração A + alteração B (homologação 01/09, produção 01/2027)
        linhas = [
            (ids[0], 1, "1.00", "Alteração A", "homologacao", "01/06/2026", "2026-06-01", "dia"),
            (ids[0], 1, "1.00", "Alteração A", "producao", "15/06/2026", "2026-06-15", "dia"),
            (ids[1], 1, "1.00", "Alteração A", "homologacao", "01/06/2026", "2026-06-01", "dia"),
            (ids[1], 1, "1.00", "Alteração A", "producao", "15/06/2026", "2026-06-15", "dia"),
            (ids[1], 2, "1.10", "Alteração B", "homologacao", "01/09/2026", "2026-09-01", "dia"),
            (ids[1], 2, "1.10", "Alteração B", "producao", "01/2027", "2027-01-01", "mes"),
        ]
        for (doc, trecho), ln, va, desc, amb, valor, ini, prec in linhas:
            c.execute(
                text("""INSERT INTO nt_cronograma (documento_id, linha, versao_alteracao,
                    descricao, regras, ambiente, valor_fonte, inicio, precisao, trecho_id)
                    VALUES (:d, :l, :va, :desc, ARRAY['X01-10'], :a, :val, :i, :p, :t)"""),
                {
                    "d": doc,
                    "l": ln,
                    "va": va,
                    "desc": desc,
                    "a": amb,
                    "val": valor,
                    "i": ini,
                    "p": prec,
                    "t": trecho,
                },
            )
    yield banco_migrado
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))


def _consultar(base: Engine, entrada: dict[str, object]) -> tuple[dict, set[int], set[int]]:
    async def rodar() -> tuple[dict, set[int], set[int]]:
        eng = criar_engine(base.url.render_as_string(hide_password=False))
        ctx = ContextoFerramentas(
            criar_sessionmaker(eng), EmbeddingFalso(), Settings(), date(2026, 9, 15)
        )
        f = {x.nome: x for x in criar_ferramentas(ctx)}["consultar_nt"]
        try:
            texto_, erro = await executar_ferramenta(f, entrada)
        finally:
            await eng.dispose()
        assert not erro, texto_
        return json.loads(texto_), ctx.recuperados, ctx.documentos

    return asyncio.run(rodar())


@pytest.mark.integracao
def test_versao_na_data_e_situacao_por_ambiente(nt_duas_versoes: Engine) -> None:
    r, recuperados, documentos = _consultar(nt_duas_versoes, {"identificador": "NT 2099.001"})
    assert r["versao_considerada"]["versao"] == "1.10"
    assert r["versao_considerada"]["url_oficial"] == "https://exemplo.invalid/nt-1.10"
    # a versão antiga continua na base, com o próprio link
    assert [(v["versao"], v["status"]) for v in r["versoes"]] == [
        ("1.00", "substituido"),
        ("1.10", "ativo"),
    ]
    a, b = r["cronograma"]
    assert a["situacao_na_data"] == "em_producao"
    assert b["situacao_na_data"] == "em_homologacao"
    assert b["producao"] == {"situacao": "prevista", "a_partir_de": "01/2027"}
    # o trecho do cronograma e os documentos ficam citáveis
    assert set(r["cronograma_trecho_ids"]) <= recuperados and r["cronograma_trecho_ids"]
    assert {v["documento_id"] for v in r["versoes"]} <= documentos


@pytest.mark.integracao
def test_data_antiga_usa_a_versao_publicada_ate_ela(nt_duas_versoes: Engine) -> None:
    r, _, _ = _consultar(
        nt_duas_versoes, {"identificador": "NT 2099.001", "data_referencia": "2026-06-10"}
    )
    assert r["versao_considerada"]["versao"] == "1.00"
    assert r["versao_mais_recente"]["versao"] == "1.10"
    (a,) = r["cronograma"]
    assert a["situacao_na_data"] == "em_homologacao"
    antes, _, _ = _consultar(
        nt_duas_versoes, {"identificador": "NT 2099.001", "data_referencia": "2026-01-01"}
    )
    assert "nenhuma versão" in antes["aviso"]


@pytest.mark.integracao
def test_versao_pedida_e_nt_inexistente(nt_duas_versoes: Engine) -> None:
    r, _, _ = _consultar(nt_duas_versoes, {"identificador": "NT 2099.001", "versao": "1.00"})
    assert r["versao_considerada"]["motivo"] == "versão pedida"
    nao, _, _ = _consultar(nt_duas_versoes, {"identificador": "NT 2099.999"})
    assert "erro" in nao


@pytest.mark.integracao
def test_rota_http(nt_duas_versoes: Engine) -> None:
    from contextlib import asynccontextmanager

    from app.fontes.rotas import router

    @asynccontextmanager
    async def lifespan(app: FastAPI):  # type: ignore[no-untyped-def]
        eng = criar_engine(nt_duas_versoes.url.render_as_string(hide_password=False))
        app.state.sessionmaker = criar_sessionmaker(eng)
        yield
        await eng.dispose()

    app = FastAPI(lifespan=lifespan)
    app.include_router(router)
    with TestClient(app) as c:
        ok = c.get("/fontes/nt", params={"identificador": "NT 2099.001", "data": "2026-09-15"})
        assert ok.status_code == 200 and ok.json()["versao_considerada"]["versao"] == "1.10"
        assert c.get("/fontes/nt", params={"identificador": "NT 1.1"}).status_code == 404


@pytest.mark.integracao
def test_migration_preenche_a_partir_do_json(banco_migrado: Engine) -> None:
    """O preenchimento da 0016 lê o mesmo JSON que a ingestão grava."""
    import importlib.util
    from pathlib import Path

    arq = Path(__file__).parents[1] / "migrations/versions/0016_nt_cronograma_por_ambiente.py"
    spec = importlib.util.spec_from_file_location("m0016", arq)
    assert spec and spec.loader
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    crono = [
        {
            "versao": "1.00",
            "descricao": "Criação do grupo",
            "regras": ["Z01-10"],
            "excecoes": [],
            "teste": [
                {"valor": "01/06/2026", "inicio": "2026-06-01", "precisao": "dia", "ate": False}
            ],
            "producao": [
                {"valor": "26/10/2026", "inicio": "2026-10-26", "precisao": "dia", "ate": True}
            ],
            "pagina": 3,
        }
    ]
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))
        c.execute(
            text("""INSERT INTO documento_fonte (tipo, identificador, escopo, versao, orgao,
                url_oficial, hash_conteudo, metadados)
                VALUES ('nt', 'NT 2099.002', 'nfe', '1.00', 'ENCAT', 'https://x', :h,
                CAST(:m AS jsonb))"""),
            {"h": "c3" * 32, "m": json.dumps({"cronograma": crono})},
        )
        c.execute(text(m.PREENCHER))
        linhas = c.execute(
            text("SELECT ambiente, valor_fonte, ate, regras FROM nt_cronograma ORDER BY ambiente")
        ).all()
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))
    assert [(x.ambiente, x.valor_fonte, x.ate, x.regras) for x in linhas] == [
        ("homologacao", "01/06/2026", False, ["Z01-10"]),
        ("producao", "26/10/2026", True, ["Z01-10"]),
    ]
