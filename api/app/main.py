import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import health
from app.admin.configuracao import router as configuracao_router
from app.admin.rotas import router as admin_router
from app.analise.rotas import router as xml_router
from app.aprovacoes.rotas import router as aprovacoes_router
from app.chat.orquestrador import ServicoChat, carregar_modos, carregar_system
from app.chat.rotas import router as chat_router
from app.config import get_settings
from app.db import criar_engine, criar_sessionmaker
from app.desenvolvimento.especificacoes import router as especificacoes_router
from app.embeddings import EmbeddingProvider, ErroEmbedding, criar_provider
from app.fontes.rotas import router as fontes_router
from app.llm import criar_llm
from app.logging_config import configurar_logging
from app.suporte.chamados import router as chamados_router
from app.suporte.solucoes import router as solucoes_router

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
        modos = carregar_modos(settings)
        embeddings = criar_provider(settings)
    except (OSError, ErroEmbedding) as exc:
        log.error("chat indisponível (/chat responde 503): %s", exc)
        app.state.chat = None
    else:
        app.state.chat = ServicoChat(
            app.state.sessionmaker,
            embeddings,
            settings,
            lambda: criar_llm(get_settings()),  # relido após a tela Configurações
            system,
            modos,
        )
    aquecimento = None
    if app.state.chat is not None and settings.chat_pre_carregar_embeddings:
        # O BGE-M3 (~2,2 GB) leva ~2 min para carregar em CPU. Sem isto, a 1ª pergunta paga a carga
        # dentro de buscar_legislacao. Roda numa thread: a API já responde /health enquanto carrega.
        aquecimento = asyncio.create_task(asyncio.to_thread(_aquecer, embeddings))
    try:
        yield
    finally:
        if aquecimento is not None and not aquecimento.done():
            aquecimento.cancel()
        await engine.dispose()


def _aquecer(embeddings: EmbeddingProvider) -> None:
    inicio = time.perf_counter()
    try:
        embeddings.embutir_consulta("aquecimento")
    except Exception:
        log.exception("falha ao pré-carregar o modelo de embeddings (carrega na 1ª busca)")
        return
    log.info("modelo de embeddings carregado em %.1f s", time.perf_counter() - inicio)


app = FastAPI(title="ChatRT — Assistente Fiscal", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(health.router)
app.include_router(chat_router)
app.include_router(xml_router)
app.include_router(admin_router)
app.include_router(configuracao_router)
app.include_router(fontes_router)
app.include_router(aprovacoes_router)
app.include_router(chamados_router)
app.include_router(especificacoes_router)
app.include_router(solucoes_router)
