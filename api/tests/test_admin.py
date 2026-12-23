"""Tela admin da ingestão: log, curadoria, agenda e pedido manual (com token opcional)."""

from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.admin.rotas import router
from app.config import get_settings
from app.db import criar_engine, criar_sessionmaker


@pytest.fixture
def cliente(banco_migrado: Engine) -> Iterator[TestClient]:
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE ingestao_log, coleta_pedido RESTART IDENTITY CASCADE"))
        c.execute(
            text("""INSERT INTO ingestao_log (origem, fonte, status, finalizado_em, detalhes) VALUES
                ('agendada', 'coletor:nts', 'sucesso', now(),
                 '{"documentos_novos": 2, "curadoria_pendente": ["NT 2026.099 sem configuração"],
                   "saida": "ok"}'),
                ('manual', 'planalto:lc214', 'sem_novidade', now(), '{}')""")
        )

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
        c.execute(text("TRUNCATE ingestao_log, coleta_pedido RESTART IDENTITY CASCADE"))


@pytest.mark.integracao
def test_log_curadoria_e_agenda(cliente: TestClient) -> None:
    r = cliente.get("/admin/ingestao").json()
    assert [x["fonte"] for x in r["log"]] == ["planalto:lc214", "coletor:nts"]
    assert r["log"][1]["documentos_novos"] == "2" and r["log"][1]["saida"] == "ok"
    assert r["curadoria_pendente"][0]["passo"] == "nts"
    assert r["curadoria_pendente"][0]["itens"] == ["NT 2026.099 sem configuração"]
    assert r["agenda"]["hora_brasilia"] == 4 and r["pedido"] is None


@pytest.mark.integracao
def test_pedido_manual_um_por_vez(cliente: TestClient) -> None:
    primeiro = cliente.post("/admin/coleta")
    assert primeiro.status_code == 202 and primeiro.json()["status"] == "pendente"
    assert cliente.post("/admin/coleta").status_code == 409  # já há um aberto
    assert cliente.get("/admin/ingestao").json()["pedido"]["status"] == "pendente"


@pytest.mark.integracao
def test_coleta_em_andamento(cliente: TestClient, banco_migrado: Engine) -> None:
    assert cliente.get("/admin/ingestao").json()["coleta_em_andamento"] is False
    with banco_migrado.begin() as c:
        c.execute(
            text("INSERT INTO ingestao_log (origem, fonte) VALUES ('agendada', 'coletor:nts')")
        )
    assert cliente.get("/admin/ingestao").json()["coleta_em_andamento"] is True
    with banco_migrado.begin() as c:  # linha sem fim de um coletor que morreu ontem: não conta
        c.execute(text("UPDATE ingestao_log SET iniciado_em = now() - interval '1 day'"))
    assert cliente.get("/admin/ingestao").json()["coleta_em_andamento"] is False


@pytest.mark.integracao
def test_token_de_administracao(cliente: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ADMIN_TOKEN", "segredo-de-teste")
    get_settings.cache_clear()
    try:
        assert cliente.post("/admin/coleta").status_code == 401
        assert cliente.post("/admin/coleta", headers={"x-admin-token": "errado"}).status_code == 401
        assert (
            cliente.post("/admin/coleta", headers={"x-admin-token": "segredo-de-teste"}).status_code
            == 202
        )
        assert cliente.get("/admin/ingestao").status_code == 200  # leitura não exige token
    finally:
        monkeypatch.delenv("ADMIN_TOKEN")
        get_settings.cache_clear()
