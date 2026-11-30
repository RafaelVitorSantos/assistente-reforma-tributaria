import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import health
from app.chat.orquestrador import ServicoChat, carregar_system
from app.chat.rotas import router as chat_router
from app.config import get_settings
from app.db import criar_engine, criar_sessionmaker
from app.embeddings import ErroEmbedding, criar_provider
from app.llm import criar_llm
from app.logging_config import configurar_logging

log = logging.getLogger(__name__)

settings = get_settings()
configurar_logging(settings.log_level)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    engine = criar_engine(settings.database_url)
    app.state.engine = engine
    app.state.sessionmaker = criar_sessionmaker(engine)
    try:
        system = carregar_system(settings)
        embeddings = criar_provider(settings)
    except (OSError, ErroEmbedding) as exc:
        log.error("chat indisponível (/chat responde 503): %s", exc)
        app.state.chat = None
    else:
        # embeddings e LLM são preguiçosos: o modelo BGE-M3 carrega na 1ª busca, o LLM no 1º chat
        app.state.chat = ServicoChat(
            app.state.sessionmaker,
            embeddings,
            settings,
            lambda: criar_llm(settings),
            system,
        )
    try:
        yield
    finally:
        await engine.dispose()


app = FastAPI(title="ChatRT — Assistente Fiscal", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(health.router)
app.include_router(chat_router)
