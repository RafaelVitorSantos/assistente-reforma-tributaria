"""Alíquota nova só vale depois que um analista aprova; a antiga fica como `substituida`."""

from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.aprovacoes.rotas import router
from app.config import get_settings
from app.db import criar_engine, criar_sessionmaker

# dados de teste: NT e valores fictícios, só para exercitar o fluxo de aprovação
PROPOSTA = {
    "tributo": "CBS",
    "vigencia_inicio": "2027-01-01",
    "vigencia_fim": "2028-01-01",
    "aliquota": "1.2345",
    "fonte_identificador": "NT 9999.999",
    "fonte_versao": "1.00",
    "fonte_dispositivo": "regra TESTE-10",
}


@pytest.fixture
def cliente(banco_migrado: Engine) -> Iterator[TestClient]:
    with banco_migrado.connect() as c:
        originais = c.execute(
            text("SELECT id, status, analista, decidido_em, nota FROM aliquota_tributo")
        ).all()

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
    with banco_migrado.begin() as c:
        ids = [o.id for o in originais]
        c.execute(text("UPDATE aliquota_tributo SET substituida_por = NULL"))
        c.execute(text("DELETE FROM aliquota_tributo WHERE NOT id = ANY(:i)"), {"i": ids})
        c.execute(text("UPDATE aliquota_tributo SET status = 'aguardando_aprovacao'"))
        for o in originais:
            c.execute(
                text("""UPDATE aliquota_tributo SET status = :s, analista = :a,
                    decidido_em = :d, nota = :n WHERE id = :i"""),
                {"s": o.status, "a": o.analista, "d": o.decidido_em, "n": o.nota, "i": o.id},
            )


def _decidir(c: TestClient, i: int, decisao: str = "aprovar") -> Any:
    return c.post(
        f"/aprovacoes/aliquota/{i}", json={"decisao": decisao, "analista": "Analista Teste"}
    )


@pytest.mark.integracao
def test_proposta_aguarda_aprovacao_e_depois_vale(cliente: TestClient) -> None:
    novo = cliente.post("/aliquotas", json=PROPOSTA)
    assert novo.status_code == 201 and novo.json()["status"] == "aguardando_aprovacao"
    nid = novo.json()["id"]
    pendentes = {a["id"] for a in cliente.get("/aprovacoes").json()["aliquotas"]}
    assert nid in pendentes
    r = _decidir(cliente, nid)
    assert r.status_code == 200 and r.json() == {
        "id": nid,
        "status": "aprovada",
        "substituidas": [],
    }
    assert _decidir(cliente, nid).status_code == 409  # já decidida
    tabela = {a["id"]: a for a in cliente.get("/aliquotas").json()}
    assert tabela[nid]["status"] == "aprovada" and tabela[nid]["analista"] == "Analista Teste"


@pytest.mark.integracao
def test_nova_versao_substitui_sem_apagar(cliente: TestClient) -> None:
    primeira = cliente.post("/aliquotas", json=PROPOSTA).json()["id"]
    _decidir(cliente, primeira)
    segunda = cliente.post("/aliquotas", json={**PROPOSTA, "aliquota": "2.5"}).json()["id"]
    r = _decidir(cliente, segunda).json()
    assert r["substituidas"] == [primeira]
    tabela = {a["id"]: a for a in cliente.get("/aliquotas").json()}
    assert tabela[primeira]["status"] == "substituida"
    assert tabela[primeira]["substituida_por"] == segunda


@pytest.mark.integracao
def test_cobertura_parcial_e_rejeicao(cliente: TestClient) -> None:
    # a CBS aprovada da carga cobre 2025-2026; uma proposta só para 2026 não a cobre inteira
    parcial = cliente.post(
        "/aliquotas",
        json={**PROPOSTA, "vigencia_inicio": "2026-01-01", "vigencia_fim": "2027-01-01"},
    ).json()["id"]
    r = _decidir(cliente, parcial)
    assert r.status_code == 409 and "cobre período" in r.json()["detail"]
    assert _decidir(cliente, parcial, "rejeitar").json()["status"] == "rejeitada"


@pytest.mark.integracao
def test_validacao_da_proposta_e_token(
    cliente: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert cliente.post("/aliquotas", json={**PROPOSTA, "aliquota": "101"}).status_code == 422
    sem_fonte = {k: v for k, v in PROPOSTA.items() if k != "fonte_dispositivo"}
    assert cliente.post("/aliquotas", json=sem_fonte).status_code == 422
    invertida = {**PROPOSTA, "vigencia_fim": "2026-01-01"}
    assert cliente.post("/aliquotas", json=invertida).status_code == 422
    assert (
        cliente.post("/aprovacoes/aliquota/1", json={"decisao": "aprovar", "analista": " "})
    ).status_code == 422
    monkeypatch.setenv("ADMIN_TOKEN", "segredo-de-teste")
    get_settings.cache_clear()
    try:
        assert cliente.post("/aliquotas", json=PROPOSTA).status_code == 401
        ok = cliente.post(
            "/aliquotas", json=PROPOSTA, headers={"x-admin-token": "segredo-de-teste"}
        )
        assert ok.status_code == 201
    finally:
        monkeypatch.delenv("ADMIN_TOKEN")
        get_settings.cache_clear()
