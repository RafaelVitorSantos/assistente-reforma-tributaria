"""Etapa 3: modo Suporte (modo da conversa, encaminhamento, fontes, chamado, ConectorSistema)."""

import asyncio
import json
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager
from datetime import date
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.chat.citacoes import FiltroCitacoes
from app.chat.orquestrador import ServicoChat, avaliar_encaminhamento
from app.chat.rotas import router as chat_router
from app.chat.secoes import campos_em_negrito, extrair_secoes, sem_marcadores
from app.conector_sistema import IMPACTO_A_CONFIRMAR, obter_conector
from app.config import Settings
from app.db import criar_engine, criar_sessionmaker
from app.llm import Evento, Ferramenta, Fim, TextoDelta
from app.suporte.chamados import montar_chamado
from app.suporte.chamados import router as chamados_router
from tests.test_busca import EmbeddingFalso
from tests.test_chat import LLMFalso, _buscar, _sse
from tests.test_ferramentas import base  # noqa: F401

# ------------------------------------------------------------------ sinais no filtro (unidade)


def _filtrar(pedacos: list[str]) -> tuple[str, FiltroCitacoes]:
    f = FiltroCitacoes(lambda i: i == 7)
    saida = "".join(f.alimentar(p)[0] for p in pedacos) + f.finalizar()[0]
    return saida, f


def test_sinal_encaminhar_sai_do_texto_mesmo_partido() -> None:
    saida, f = _filtrar(["Causa X [[fonte:7]]. ", "[[encam", "inhar: regra incerta]] fim"])
    assert saida == "Causa X [[fonte:7]].  fim"
    assert f.encaminhar == ["regra incerta"] and not f.esclarecimento


def test_esclarecimento_e_sinal_sem_fechamento() -> None:
    saida, f = _filtrar(["Qual o CRT do emitente? [[esclarecimento]]"])
    assert saida == "Qual o CRT do emitente? " and f.esclarecimento
    saida, f = _filtrar(["Texto [[encaminhar: sem base"])
    assert saida == "Texto " and f.encaminhar == ["sem base"]
    _, f = _filtrar(["[[encaminhar]]"])
    assert f.encaminhar == ["o modelo pediu revisão de uma pessoa"]


def test_regra_deterministica_de_encaminhamento() -> None:
    assert avaliar_encaminhamento([], "A alíquota é 0,9%.", 0, False, False) == {
        "encaminhar": True,
        "motivos": ["resposta sem fonte citada"],
    }
    assert avaliar_encaminhamento([], "Qual o CRT?", 0, True, False)["encaminhar"] is False
    assert avaliar_encaminhamento([], "Com fonte.", 2, False, False)["encaminhar"] is False
    assert avaliar_encaminhamento(["incerta"], "Com fonte.", 2, False, False)["motivos"] == [
        "incerta"
    ]
    assert avaliar_encaminhamento([], "", 0, False, True)["encaminhar"] is False


# ------------------------------------------------------------------ seções (unidade)

RESPOSTA = """Resumo inicial.

## Causa
A alíquota do IBS da UF está diferente da exigida [[fonte:7]].

## Evidência
Campo pIBSUF com 0,05; esperado 0,1.

## Correção
1. Ajustar a alíquota.

## Fonte
Regra UB18-10 da NT 2025.002 v1.61 [[fonte:7]].

## Mensagem para o cliente
Prezado cliente, a nota foi rejeitada pela regra UB18-10 da NT 2025.002, versão 1.61 [[fonte:7]].

## Rascunho do chamado
**Título:** Sistema grava pIBSUF de 2027 em notas de 2026
**Resumo:** O XML sai com 0,05.
continua aqui.
**Evidência:** pIBSUF 0,05 x 0,1.
**Impacto no sistema:** tela X do módulo Y (inventado pelo modelo)
"""


def test_extrair_secoes_e_campos() -> None:
    sec = extrair_secoes(RESPOSTA)
    assert sec[""] == "Resumo inicial."
    assert set(sec) >= {"causa", "evidencia", "correcao", "fonte", "mensagem_para_o_cliente"}
    campos = campos_em_negrito(sec["rascunho_do_chamado"])
    assert campos["titulo"] == "Sistema grava pIBSUF de 2027 em notas de 2026"
    assert campos["resumo"] == "O XML sai com 0,05.\ncontinua aqui."
    assert sem_marcadores("a [[fonte:7]] b [[doc: 3]]") == "a b"
    # título dentro de bloco de código não abre seção
    assert "nao" not in extrair_secoes("```\n## nao\n```")


def test_montar_chamado_usa_o_rascunho_e_ignora_o_impacto_do_modelo() -> None:
    c = montar_chamado(RESPOSTA, "conversa")
    assert c["titulo"] == "Sistema grava pIBSUF de 2027 em notas de 2026"
    assert c["provavel_bug"] is True
    assert "[[" not in c["mensagem_cliente"]
    assert "impacto" not in c  # o impacto é fixado pelo backend, nunca pelo texto do modelo
    sem_rascunho = montar_chamado("## Causa\nCadastro errado do cliente.", "conversa")
    assert sem_rascunho["provavel_bug"] is False
    assert sem_rascunho["titulo"] == "Cadastro errado do cliente."


# ------------------------------------------------------------------ ConectorSistema


def test_conector_responde_nao_disponivel() -> None:
    for nome in (None, "indisponivel", "qualquer-coisa"):
        c = obter_conector(nome)
        r = asyncio.run(c.consultar("como o sistema calcula o IBS?"))
        assert not c.disponivel() and r.disponivel is False and r.mensagem == "não disponível"
        assert IMPACTO_A_CONFIRMAR in (r.orientacao or "")


# ------------------------------------------------------------------ chat + chamado (integração)

Roteiro = Callable[[dict[str, Ferramenta]], AsyncIterator[Evento]]


def _app(engine: Engine, llm: Callable[[], Any]) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        eng = criar_engine(engine.url.render_as_string(hide_password=False))
        sm = criar_sessionmaker(eng)
        app.state.sessionmaker = sm
        app.state.chat = ServicoChat(
            sm,
            EmbeddingFalso(),
            Settings(),
            llm,
            "BASE {{data_referencia}}.",
            {"suporte": "MODO SUPORTE", "desenvolvimento": "MODO DEV"},
        )
        yield
        await eng.dispose()

    app = FastAPI(lifespan=lifespan)
    app.include_router(chat_router)
    app.include_router(chamados_router)
    return app


async def roteiro_suporte(f: dict[str, Ferramenta]) -> AsyncIterator[Evento]:
    tid = 0
    async for ev in _buscar(f):
        if isinstance(ev, int):
            tid = ev
        else:
            yield ev
    yield TextoDelta(RESPOSTA.replace("[[fonte:7]]", f"[[fonte:{tid}]]"))
    yield TextoDelta("[[encaminhar: confirmar com o analista]]")
    yield Fim("falso-1", "end_turn", {})


async def roteiro_sem_fonte(_f: dict[str, Ferramenta]) -> AsyncIterator[Evento]:
    yield TextoDelta("A alíquota é 0,9%, eu acho.")
    yield Fim("falso-1", "end_turn", {})


@pytest.fixture
def cliente(base: Engine) -> Iterator[tuple[TestClient, dict[str, LLMFalso], Engine]]:  # noqa: F811
    llms = {"atual": LLMFalso(roteiro_suporte)}
    with TestClient(_app(base, lambda: llms["atual"])) as c:
        yield c, llms, base
    with base.begin() as conn:
        conn.execute(text("TRUNCATE chamado, conversa RESTART IDENTITY CASCADE"))


def _enviar(c: TestClient, pergunta: str, **extra: Any) -> list[tuple[str, Any]]:
    r = c.post("/chat", json={"mensagem": pergunta, "data_referencia": "2026-11-28", **extra})
    assert r.status_code == 200, r.text
    return _sse(r.text)


@pytest.mark.integracao
def test_turno_de_suporte_com_fontes_encaminhamento_e_chamado(cliente: Any) -> None:
    c, llms, eng = cliente
    eventos = _enviar(c, "Rejeição 1026 na nota")
    inicio = next(d for n, d in eventos if n == "inicio")
    fim = next(d for n, d in eventos if n == "fim")
    assert inicio["modo"] == "suporte"
    system, _ = llms["atual"].chamadas[0]
    assert system.startswith("BASE 28/11/2026") and system.endswith("MODO SUPORTE")
    assert fim["encaminhamento"] == {"encaminhar": True, "motivos": ["confirmar com o analista"]}
    (fonte,) = fim["fontes"]
    assert (fonte["tipo"], fonte["norma"], fonte["secao"]) == ("trecho", "LC TESTE", "art346")
    texto = "".join(d["texto"] for n, d in eventos if n == "texto")
    assert "[[encaminhar" not in texto
    mid = fim["mensagem_id"]

    conversa = c.get(f"/conversas/{inicio['conversa_id']}").json()
    assert conversa["modo"] == "suporte"
    assert conversa["mensagens"][1]["encaminhamento"]["encaminhar"] is True
    secoes = c.get(f"/mensagens/{mid}/secoes").json()
    assert secoes["tem_rascunho_de_chamado"] and "[[" not in secoes["mensagem_cliente"]

    novo = c.post("/chamados", json={"mensagem_id": mid})
    assert novo.status_code == 201, novo.text
    ch = novo.json()
    assert ch["status"] == "rascunho" and ch["provavel_bug"] is True
    assert ch["titulo"] == "Sistema grava pIBSUF de 2027 em notas de 2026"
    assert ch["impacto_sistema"] == IMPACTO_A_CONFIRMAR  # não o "tela X" inventado
    assert [f["norma"] for f in ch["fontes"]] == ["LC TESTE"]
    # idempotente: a mesma resposta não gera dois chamados
    de_novo = c.post("/chamados", json={"mensagem_id": mid}).json()
    assert de_novo["id"] == ch["id"] and de_novo["ja_existia"] is True
    # pergunta do usuário não vira chamado
    assert c.post("/chamados", json={"mensagem_id": mid - 1}).status_code == 422
    assert [x["numero"] for x in c.get("/chamados").json()] == [ch["numero"]]

    # ciclo de vida
    url = f"/chamados/{ch['id']}"
    assert c.patch(url, json={"status": "resolvido"}).status_code == 409
    editado = c.patch(url, json={"status": "aberto", "titulo": "Título revisado"}).json()
    assert (editado["status"], editado["titulo"]) == ("aberto", "Título revisado")
    assert editado["causa"] == ch["causa"]  # o que não veio na edição fica
    assert c.patch(url, json={}).status_code == 422
    assert c.get("/chamados", params={"status": "aberto"}).json()[0]["id"] == ch["id"]
    assert c.get("/chamados", params={"status": "x"}).status_code == 422
    with eng.connect() as conn:
        uso = conn.execute(text("SELECT uso FROM mensagem WHERE id = :m"), {"m": mid}).scalar()
    assert uso["modo"] == "suporte" and uso["encaminhamento"]["encaminhar"] is True


@pytest.mark.integracao
def test_resposta_sem_fonte_e_encaminhada(cliente: Any) -> None:
    c, llms, _ = cliente
    llms["atual"] = LLMFalso(roteiro_sem_fonte)
    fim = next(d for n, d in _enviar(c, "qual a alíquota?") if n == "fim")
    assert fim["encaminhamento"]["motivos"] == ["resposta sem fonte citada"]
    assert fim["fontes"] == []


@pytest.mark.integracao
def test_modo_desenvolvimento_fica_na_conversa_e_nao_gera_chamado(cliente: Any) -> None:
    c, llms, _ = cliente
    eventos = _enviar(c, "o que mudou na NT?", modo="desenvolvimento")
    inicio = next(d for n, d in eventos if n == "inicio")
    assert inicio["modo"] == "desenvolvimento"
    assert llms["atual"].chamadas[0][0].endswith("MODO DEV")
    # na mesma conversa, pedir "suporte" não troca o modo gravado
    eventos2 = _enviar(c, "e agora?", conversa_id=inicio["conversa_id"], modo="suporte")
    assert next(d for n, d in eventos2 if n == "inicio")["modo"] == "desenvolvimento"
    assert c.get("/conversas").json()[0]["modo"] == "desenvolvimento"
    mid = next(d for n, d in eventos if n == "fim")["mensagem_id"]
    r = c.post("/chamados", json={"mensagem_id": mid})
    assert r.status_code == 422 and "modo Suporte" in r.json()["detail"]
    assert c.post("/chamados", json={"mensagem_id": 999999}).status_code == 404


@pytest.mark.integracao
def test_ferramenta_consultar_sistema(base: Engine) -> None:  # noqa: F811
    from app.ferramentas import ContextoFerramentas, criar_ferramentas
    from app.llm.base import executar_ferramenta

    async def rodar() -> dict[str, Any]:
        eng = criar_engine(base.url.render_as_string(hide_password=False))
        ctx = ContextoFerramentas(
            criar_sessionmaker(eng), EmbeddingFalso(), Settings(), date(2026, 12, 1)
        )
        f = {x.nome: x for x in criar_ferramentas(ctx)}["consultar_sistema"]
        try:
            texto_, erro = await executar_ferramenta(f, {"pergunta": "o cliente usa qual CST?"})
        finally:
            await eng.dispose()
        assert not erro
        return json.loads(texto_)

    r = asyncio.run(rodar())
    assert r["disponivel"] is False and r["mensagem"] == "não disponível"
