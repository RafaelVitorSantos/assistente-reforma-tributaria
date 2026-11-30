import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

# Testes nunca carregam o BGE-M3 real (~2,2 GB) na subida do app (app.main lê isto ao importar).
os.environ.setdefault("CHAT_PRE_CARREGAR_EMBEDDINGS", "false")

API_DIR = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://chatrt:chatrt@localhost:5433/chatrt_test"
)


def alembic_config(url: str) -> Config:
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    cfg.attributes["configure_logger"] = False
    return cfg


def _recriar_banco(url: str) -> None:
    alvo = make_url(url)
    admin = create_engine(
        alvo.set(database="postgres"),
        isolation_level="AUTOCOMMIT",
        connect_args={"connect_timeout": 3},  # falha rápido se o banco estiver fora
    )
    try:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{alvo.database}" WITH (FORCE)'))
            conn.execute(text(f'CREATE DATABASE "{alvo.database}"'))
    finally:
        admin.dispose()


@pytest.fixture(scope="session")
def banco_url() -> str:
    try:
        _recriar_banco(TEST_DATABASE_URL)
    except OperationalError as exc:
        if os.environ.get("REQUIRE_DB") == "1":
            raise
        pytest.skip(f"PostgreSQL indisponível para testes de integração: {exc.orig}")
    return TEST_DATABASE_URL


@pytest.fixture(scope="session")
def banco_migrado(banco_url: str) -> Iterator[Engine]:
    command.upgrade(alembic_config(banco_url), "head")
    engine = create_engine(banco_url)
    yield engine
    engine.dispose()
