"""Explorador de fontes, diff entre versões de NT e painel do trecho citado."""

from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from app.db import criar_engine, criar_sessionmaker
from app.fontes.rotas import router


def _doc(
    c: Connection, tipo: str, ident: str, versao: str, status: str, inicio: str, h: str
) -> int:
    return int(
        c.execute(
            text("""INSERT INTO documento_fonte (tipo, identificador, versao, orgao, url_oficial,
                hash_conteudo, status, data_publicacao, vigencia_inicio)
                VALUES (:t, :i, :v, 'X', 'https://x', :h, :s, :d, :d) RETURNING id"""),
            {"t": tipo, "i": ident, "v": versao, "h": h * 64, "s": status, "d": inicio},
        ).scalar_one()
    )


def _trecho(
    c: Connection, doc: int, chave: str, texto_: str, inicio: str, fim: str | None, ordem: int
) -> int:
    tipo = "regra_validacao" if chave.startswith("regra:") else "artigo"
    return int(
        c.execute(
            text("""INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico,
                tipo_trecho, ordem, texto, vigencia_inicio, vigencia_fim)
                VALUES (:d, :c, :c, :tp, :o, :t, :i, :f) RETURNING id"""),
            {"d": doc, "c": chave, "tp": tipo, "o": ordem, "t": texto_, "i": inicio, "f": fim},
        ).scalar_one()
    )


@pytest.fixture
def base(banco_migrado: Engine) -> Iterator[dict[str, int]]:
    ids: dict[str, int] = {}
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))
        antiga = _doc(c, "lc", "LC FONTE", "coleta-1", "substituido", "2025-01-01", "a")
        ativa = _doc(c, "lc", "LC FONTE", "coleta-2", "ativo", "2025-01-01", "b")
        _trecho(c, antiga, "art1", "Art. 1º Texto.", "2025-01-01", None, 1)
        ids["lei"] = _trecho(c, ativa, "art1", "Art. 1º Texto.", "2025-01-01", None, 1)
        v1 = _doc(c, "nt", "NT TESTE", "1.00", "substituido", "2026-01-01", "c")
        v2 = _doc(c, "nt", "NT TESTE", "1.10", "ativo", "2026-06-01", "d")
        ids |= {"v1": v1, "v2": v2}
        _trecho(c, v1, "regra:AA01-10", "Regra AA01-10 antiga", "2026-01-01", "2026-06-01", 1)
        _trecho(c, v1, "regra:AA02-10", "Regra AA02-10 removida", "2026-01-01", "2026-06-01", 2)
        _trecho(c, v1, "regra:AA03-10", "Regra AA03-10 igual", "2026-01-01", "2026-06-01", 3)
        _trecho(c, v1, "cronograma", "cronograma v1", "2026-01-01", "2026-06-01", -1)
        ids["regra"] = _trecho(c, v2, "regra:AA01-10", "Regra AA01-10 nova", "2026-06-01", None, 1)
        _trecho(c, v2, "regra:AA03-10", "Regra AA03-10 igual", "2026-06-01", None, 3)
        _trecho(c, v2, "regra:AA04-10", "Regra AA04-10 criada", "2026-06-01", None, 4)
        _trecho(c, v2, "cronograma", "cronograma v2", "2026-06-01", None, -1)
        rv = c.execute(
            text("""INSERT INTO regra_validacao (nt_id, trecho_id, codigo, descricao, metadados)
                    VALUES (:n, :t, 'AA01-10', 'x', '{"alertas": ["⚠️ adiamento"]}')
                    RETURNING id"""),
            {"n": v2, "t": ids["regra"]},
        ).scalar_one()
        c.execute(
            text("""INSERT INTO regra_vigencia (regra_validacao_id, crt, modelo, situacao,
                    vigencia_inicio, precisao, fonte)
                    VALUES (:r, 3, 55, 'definida', '2026-07-01', 'dia', 'teste'),
                           (:r, 1, 55, 'implementacao_futura', NULL, NULL, 'teste')"""),
            {"r": rv},
        )
    yield ids
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))


@pytest.fixture
def cliente(banco_migrado: Engine) -> Iterator[TestClient]:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> Any:
        eng = criar_engine(banco_migrado.url.render_as_string(hide_password=False))
        app.state.sessionmaker = criar_sessionmaker(eng)
        yield
        await eng.dispose()

    app = FastAPI(lifespan=lifespan)
    app.include_router(router)
    with TestClient(app) as c:
        yield c


@pytest.mark.integracao
def test_fontes_com_situacao_na_data(base: dict[str, int], cliente: TestClient) -> None:
    r = cliente.get("/fontes", params={"data": "2026-03-01"}).json()
    por_id = {f["identificador"]: f for f in r["fontes"]}
    assert sorted(por_id) == ["LC FONTE", "NT TESTE"]
    lei = [(v["versao"], v["situacao"]) for v in por_id["LC FONTE"]["versoes"]]
    assert lei == [("coleta-1", "substituida"), ("coleta-2", "vigente")]
    nt = [(v["versao"], v["situacao"]) for v in por_id["NT TESTE"]["versoes"]]
    assert nt == [("1.00", "vigente"), ("1.10", "futura")]
    depois = cliente.get("/fontes", params={"data": "2026-07-01"}).json()["fontes"]
    depois = next(f for f in depois if f["identificador"] == "NT TESTE")
    assert [v["situacao"] for v in depois["versoes"]] == ["encerrada", "vigente"]


@pytest.mark.integracao
def test_diff_entre_versoes(base: dict[str, int], cliente: TestClient) -> None:
    d = cliente.get("/fontes/diff", params={"de": base["v1"], "para": base["v2"]}).json()
    assert d["contagem"] == {"criado": 1, "alterado": 1, "removido": 1}
    tipos = {x["chave"]: x["tipo"] for x in d["diferencas"]}
    assert tipos == {
        "regra:AA01-10": "alterado",
        "regra:AA02-10": "removido",
        "regra:AA04-10": "criado",
    }  # AA03-10 igual e o cronograma ficam fora
    alterada = next(x for x in d["diferencas"] if x["tipo"] == "alterado")
    assert (alterada["texto_anterior"], alterada["texto_novo"]) == (
        "Regra AA01-10 antiga",
        "Regra AA01-10 nova",
    )
    assert cliente.get("/fontes/diff", params={"de": base["v1"], "para": 999}).status_code == 404
    fontes = cliente.get("/fontes", params={"data": "2026-03-01"}).json()["fontes"]
    lei = next(f for f in fontes if f["identificador"] == "LC FONTE")
    outro = lei["versoes"][1]["documento_id"]
    assert cliente.get("/fontes/diff", params={"de": base["v1"], "para": outro}).status_code == 422


@pytest.mark.integracao
def test_painel_do_trecho(base: dict[str, int], cliente: TestClient) -> None:
    p = cliente.get(f"/trechos/{base['regra']}", params={"data": "2026-07-01"}).json()
    assert p["documento"]["identificador"] == "NT TESTE" and p["documento"]["versao"] == "1.10"
    assert p["vigente_na_data"] is True and p["texto"] == "Regra AA01-10 nova"
    assert [(h["versao"], h["atual"]) for h in p["historico"]] == [("1.00", False), ("1.10", True)]
    assert p["regra"]["codigo"] == "AA01-10" and p["regra"]["alertas"] == ["⚠️ adiamento"]
    assert {(s["crt"], s["situacao"]) for s in p["regra"]["situacoes"]} == {
        (3, "definida"),
        (1, "implementacao_futura"),
    }
    antes = cliente.get(f"/trechos/{base['regra']}", params={"data": "2026-03-01"}).json()
    assert antes["vigente_na_data"] is False
    lei = cliente.get(f"/trechos/{base['lei']}").json()
    assert [h["versao"] for h in lei["historico"]] == ["coleta-2"]  # só a versão ativa da lei
    assert "regra" not in lei
    assert cliente.get("/trechos/999999").status_code == 404


@pytest.mark.integracao
def test_documento_citado(base: dict[str, int], cliente: TestClient) -> None:
    d = cliente.get(f"/documentos/{base['v2']}").json()
    assert (d["identificador"], d["versao"], d["data_publicacao"]) == (
        "NT TESTE",
        "1.10",
        "2026-06-01",
    )
    assert [(v["versao"], v["atual"]) for v in d["versoes"]] == [("1.00", False), ("1.10", True)]
    assert cliente.get("/documentos/999999").status_code == 404


def test_ordem_mais_recente_primeiro() -> None:
    from datetime import date

    from app.fontes.rotas import ordenar_fontes

    def f(ident: str, *datas: date | None) -> dict[str, object]:
        return {"identificador": ident, "versoes": [{"data_publicacao": d} for d in datas]}

    fontes = [
        f("EC 132/2023", date(2023, 12, 21)),
        f("Aviso Portal DF-e 466", date(2019, 12, 10)),
        f("NT 2026.005", date(2026, 10, 30), date(2026, 12, 2)),  # versão mais nova conta
        f("Aviso Portal DF-e 3022", date(2026, 11, 12)),
        f("LC 235/2026"),  # sem data: no fim
        f("LC 214/2025", date(2025, 1, 16)),
    ]
    ordem = [x["identificador"] for x in ordenar_fontes(fontes)]  # type: ignore[arg-type]
    assert ordem == [
        "NT 2026.005",
        "Aviso Portal DF-e 3022",
        "LC 214/2025",
        "EC 132/2023",
        "Aviso Portal DF-e 466",
        "LC 235/2026",
    ]
    # empate de data: número maior primeiro (10 antes de 9)
    mesmo = [
        f("Aviso 9", date(2026, 1, 1)),
        f("NT 2026.005", date(2026, 1, 1)),
        f("Aviso 10", date(2026, 1, 1)),
    ]
    assert [x["identificador"] for x in ordenar_fontes(mesmo)] == [
        "NT 2026.005",
        "Aviso 10",
        "Aviso 9",
    ]  # type: ignore[arg-type]
