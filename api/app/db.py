"""Conexão com o PostgreSQL.

`DATABASE_URL` pode vir com qualquer driver (`postgresql://`, `+psycopg`, `+asyncpg`);
o driver é escolhido aqui conforme o uso:
- API (async): asyncpg — funciona também no event loop padrão do Windows (Proactor),
  onde o psycopg async não funciona.
- Alembic / scripts (sync): psycopg 3.
"""

from collections.abc import AsyncIterator

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def url_async(database_url: str) -> str:
    return (
        make_url(database_url)
        .set(drivername="postgresql+asyncpg")
        .render_as_string(hide_password=False)
    )


def url_sync(database_url: str) -> str:
    return (
        make_url(database_url)
        .set(drivername="postgresql+psycopg")
        .render_as_string(hide_password=False)
    )


def criar_engine(database_url: str) -> AsyncEngine:
    return create_async_engine(
        url_async(database_url), pool_pre_ping=True, pool_size=5, max_overflow=5
    )


def criar_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def sessao(maker: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    async with maker() as s:
        yield s
