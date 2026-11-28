from collections.abc import Iterator

import pytest
from alembic.script import ScriptDirectory
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.config import get_settings
from tests.conftest import alembic_config


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    from app.main import app

    with TestClient(app) as c:
        yield c


def test_liveness_nao_depende_do_banco(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_ready_retorna_503_sem_banco(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.main as main

    monkeypatch.setattr(
        main.settings, "database_url", "postgresql+psycopg://x:x@127.0.0.1:1/inexistente"
    )
    with TestClient(main.app) as c:
        resp = c.get("/health/ready")
    assert resp.status_code == 503
    assert resp.json()["status"] == "indisponivel"


@pytest.mark.integracao
def test_ready_ok_com_banco_migrado(
    banco_migrado: Engine, banco_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.main as main

    monkeypatch.setattr(main.settings, "database_url", banco_url)
    with TestClient(main.app) as c:
        resp = c.get("/health/ready")
    body = resp.json()
    assert resp.status_code == 200, body
    head = ScriptDirectory.from_config(alembic_config(banco_url)).get_current_head()
    assert body["checks"]["migration"] == head
    assert body["checks"]["pgvector"] != "ausente"


def test_modelo_padrao_configuravel() -> None:
    assert get_settings().llm_model  # vem de LLM_MODEL; padrão claude-sonnet-5-5
