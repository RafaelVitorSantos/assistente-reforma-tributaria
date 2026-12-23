"""Tela Configurações: credencial do Claude e hora da coleta gravadas no .env, sem PowerShell."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.admin import configuracao
from app.config import CHAVES_EDITAVEIS, Settings, get_settings, gravar_env, ler_env
from app.llm import ErroLLM

TOKEN = "sk-ant-oat01-" + "x" * 30 + "abcd"
CHAVE = "sk-ant-api03-" + "y" * 30 + "wxyz"


class ChatFalso:
    trocas = 0

    def trocar_llm(self) -> None:
        self.trocas += 1


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    arquivo = tmp_path / ".env"
    arquivo.write_text("APP_ENV=prod\nPG_SENHA=segredo\nCOLETOR_HORA=4\n", encoding="utf-8")
    for chave in (*CHAVES_EDITAVEIS, "ADMIN_TOKEN"):
        # setenv antes do delenv: o monkeypatch registra o valor original e o restaura no fim,
        # mesmo que a rota tenha mexido no os.environ
        monkeypatch.setenv(chave, "")
        monkeypatch.delenv(chave)
    monkeypatch.setenv("CHATRT_ENV_FILE", str(arquivo))
    get_settings.cache_clear()
    yield arquivo
    get_settings.cache_clear()


@pytest.fixture
def testes(monkeypatch: pytest.MonkeyPatch) -> list[Settings]:
    feitos: list[Settings] = []

    async def testar(settings: Settings) -> None:
        feitos.append(settings)
        segredo = settings.anthropic_api_key or settings.claude_code_oauth_token
        if segredo and "recusada" in segredo.get_secret_value():
            raise ErroLLM("401 invalid x-api-key")

    monkeypatch.setattr(configuracao, "testar_llm", testar)
    return feitos


@pytest.fixture
def cliente() -> Iterator[TestClient]:
    app = FastAPI()
    app.state.chat = ChatFalso()
    app.include_router(configuracao.router)
    with TestClient(app) as c:
        yield c


def test_gravar_env_troca_e_acrescenta_mantendo_o_resto(tmp_path: Path) -> None:
    arquivo = tmp_path / ".env"
    arquivo.write_text("# comentário\nA=1\nB=2\n", encoding="utf-8")
    gravar_env(arquivo, {"B": "3", "C": "4"})
    assert arquivo.read_text(encoding="utf-8").splitlines() == ["# comentário", "A=1", "B=3", "C=4"]
    assert ler_env(arquivo) == {"A": "1", "B": "3", "C": "4"}


def test_chave_vazia_no_env_nao_e_credencial(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "")
    assert Settings().claude_code_oauth_token is None


def test_sem_credencial_mostra_o_estado(env: Path, cliente: TestClient) -> None:
    corpo = cliente.get("/admin/configuracao").json()
    assert corpo["editavel"] is True
    assert corpo["modo"] is None and corpo["credencial_final"] is None
    assert corpo["coletor_hora"] == 4


def test_salva_token_testado_e_nunca_devolve_o_segredo(
    env: Path, cliente: TestClient, testes: list[Settings]
) -> None:
    r = cliente.post("/admin/configuracao/credencial", json={"modo": "assinatura", "valor": TOKEN})
    assert r.status_code == 200, r.text
    assert r.json()["modo"] == "assinatura" and r.json()["credencial_final"] == "abcd"
    assert TOKEN not in r.text
    assert testes[0].llm_provider == "agent_sdk"
    valores = ler_env(env)
    assert valores["CLAUDE_CODE_OAUTH_TOKEN"] == TOKEN and valores["ANTHROPIC_API_KEY"] == ""
    assert valores["LLM_PROVIDER"] == "agent_sdk" and valores["PG_SENHA"] == "segredo"
    assert cliente.app.state.chat.trocas == 1  # type: ignore[attr-defined]
    # trocar para a chave da API apaga o token
    r = cliente.post("/admin/configuracao/credencial", json={"modo": "api", "valor": CHAVE})
    assert r.json()["modo"] == "api" and r.json()["credencial_final"] == "wxyz"
    assert ler_env(env)["CLAUDE_CODE_OAUTH_TOKEN"] == ""
    assert get_settings().claude_code_oauth_token is None


def test_credencial_recusada_nao_e_gravada(
    env: Path, cliente: TestClient, testes: list[Settings]
) -> None:
    r = cliente.post(
        "/admin/configuracao/credencial", json={"modo": "api", "valor": CHAVE + "recusada"}
    )
    assert r.status_code == 422 and "401" in r.json()["detail"]
    assert "ANTHROPIC_API_KEY" not in ler_env(env)


@pytest.mark.parametrize(
    ("modo", "valor", "trecho"),
    [
        ("assinatura", "nao-e-token-" + "z" * 20, "sk-ant-"),
        ("api", TOKEN, "sk-ant-api"),
        ("assinatura", CHAVE, "chave da API"),
    ],
)
def test_valida_o_formato_antes_de_testar(
    env: Path, cliente: TestClient, testes: list[Settings], modo: str, valor: str, trecho: str
) -> None:
    r = cliente.post("/admin/configuracao/credencial", json={"modo": modo, "valor": valor})
    assert r.status_code == 422 and trecho in r.json()["detail"]
    assert testes == []


def test_hora_da_coleta(env: Path, cliente: TestClient) -> None:
    r = cliente.post("/admin/configuracao/coleta", json={"hora": 22})
    assert r.status_code == 200 and r.json()["coletor_hora"] == 22
    assert ler_env(env)["COLETOR_HORA"] == "22"
    assert cliente.post("/admin/configuracao/coleta", json={"hora": 24}).status_code == 422


def test_sem_instalacao_do_windows_e_so_leitura(
    monkeypatch: pytest.MonkeyPatch, cliente: TestClient, testes: list[Settings]
) -> None:
    monkeypatch.delenv("CHATRT_ENV_FILE", raising=False)
    get_settings.cache_clear()
    assert cliente.get("/admin/configuracao").json()["editavel"] is False
    r = cliente.post("/admin/configuracao/credencial", json={"modo": "assinatura", "valor": TOKEN})
    assert r.status_code == 409
    assert cliente.post("/admin/configuracao/coleta", json={"hora": 5}).status_code == 409


def test_com_admin_token_exige_o_cabecalho(
    env: Path, cliente: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ADMIN_TOKEN", "t0k3n")
    get_settings.cache_clear()
    assert cliente.post("/admin/configuracao/coleta", json={"hora": 5}).status_code == 401
    r = cliente.post(
        "/admin/configuracao/coleta", json={"hora": 5}, headers={"x-admin-token": "t0k3n"}
    )
    assert r.status_code == 200


def test_testar_sem_credencial(env: Path, cliente: TestClient) -> None:
    assert cliente.post("/admin/configuracao/testar").status_code == 409
