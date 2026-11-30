import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import OperationalError

API_DIR = Path(__file__).resolve().parents[2] / "api"
FIXTURES = Path(__file__).parent / "fixtures"
# Banco próprio (não o dos testes da API), para as duas suítes não se atropelarem.
_URL_BASE = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://chatrt:chatrt@localhost:5433/chatrt_test"
)
TEST_DATABASE_URL = (
    make_url(_URL_BASE).set(database="chatrt_test_ingest").render_as_string(hide_password=False)
)


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    alvo = make_url(TEST_DATABASE_URL)
    admin = create_engine(
        alvo.set(database="postgres"),
        isolation_level="AUTOCOMMIT",
        connect_args={"connect_timeout": 3},
    )
    try:
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{alvo.database}" WITH (FORCE)'))
            conn.execute(text(f'CREATE DATABASE "{alvo.database}"'))
    except OperationalError as exc:
        if os.environ.get("REQUIRE_DB") == "1":
            raise
        pytest.skip(f"PostgreSQL indisponível: {exc.orig}")
    finally:
        admin.dispose()
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")
    eng = create_engine(TEST_DATABASE_URL)
    yield eng
    eng.dispose()


@pytest.fixture
def banco_limpo(engine: Engine) -> Engine:
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE citacao, recuperacao, mensagem, conversa, regra_validacao, "
                "trecho, ingestao_log, documento_fonte, embedding_cache RESTART IDENTITY CASCADE"
            )
        )
    return engine
