"""POST /chat (SSE) de ponta a ponta com um LLM falso que chama as ferramentas de verdade."""

import json
import uuid
from collections.abc import AsyncIterator, Callable, Iterator, Sequence
from contextlib import asynccontextmanager
from datetime import date
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.chat.orquestrador import ServicoChat
from app.chat.rotas import router
from app.config import Settings
from app.db import criar_engine, criar_sessionmaker
from app.llm import (
    ErroLLM,
    Evento,
    Ferramenta,
    FerramentaChamada,
    FerramentaResultado,
    Fim,
    Mensagem,
    TextoDelta,
)
from app.llm.base import executar_ferramenta
from tests.test_busca import EmbeddingFalso
from tests.test_ferramentas import base  # noqa: F401  (fixture: LC TESTE, AC TESTE, IT TESTE)

Roteiro = Callable[[dict[str, Ferramenta]], AsyncIterator[Evento]]


class LLMFalso:
    nome = "falso/teste"

    def __init__(self, roteiro: Roteiro) -> None:
        self.roteiro = roteiro
        self.chamadas: list[tuple[str, list[Mensagem]]] = []

    def responder(
        self, system: str, historico: Sequence[Mensagem], ferramentas: Sequence[Ferramenta]
    ) -> AsyncIterator[Evento]:
        self.chamadas.append((system, list(historico)))
        return self.roteiro({f.nome: f for f in ferramentas})


async def _buscar(f: dict[str, Ferramenta]) -> AsyncIterator[Evento | int]:
    yield FerramentaChamada("t1", "buscar_legislacao", {"consulta": "alíquota de teste da CBS"})
    texto, erro = await executar_ferramenta(
        f["buscar_legislacao"], {"consulta": "alíquota de teste da CBS"}
    )
    yield FerramentaResultado("t1", "buscar_legislacao", erro)
    yield int(json.loads(texto)["trechos"][0]["id"])


async def roteiro_basico(f: dict[str, Ferramenta]) -> AsyncIterator[Evento]:
    tid = 0
    async for ev in _buscar(f):
        if isinstance(ev, int):
            tid = ev
        else:
            yield ev
    yield TextoDelta("A CBS é cobrada a 0,9% em 2026 [[fon")
    yield TextoDelta(f"te:{tid}]] e outra coisa [[fonte:999999]].")
    yield Fim("falso-1", "end_turn", {"input_tokens": 10, "output_tokens": 5})


def _app(engine: Engine, llm: Callable[[], Any]) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        eng = criar_engine(engine.url.render_as_string(hide_password=False))
        sm = criar_sessionmaker(eng)
        app.state.sessionmaker = sm
        app.state.chat = ServicoChat(
            sm, EmbeddingFalso(), Settings(), llm, "Data: {{data_referencia}}."
        )
        yield
        await eng.dispose()

    app = FastAPI(lifespan=lifespan)
    app.include_router(router)
    return app


def _sse(corpo: str) -> list[tuple[str, Any]]:
    eventos = []
    for bloco in corpo.strip().split("\n\n"):
        linhas = [x for x in bloco.splitlines() if not x.startswith(":")]
        if not linhas:
            continue
        nome = linhas[0].removeprefix("event: ")
        eventos.append((nome, json.loads(linhas[1].removeprefix("data: "))))
    return eventos


@pytest.fixture
def cliente_basico(base: Engine) -> Iterator[tuple[TestClient, LLMFalso, Engine]]:  # noqa: F811
    llm = LLMFalso(roteiro_basico)
    with TestClient(_app(base, lambda: llm)) as c:
        yield c, llm, base
    with base.begin() as conn:
        conn.execute(text("TRUNCATE conversa RESTART IDENTITY CASCADE"))


@pytest.mark.integracao
def test_turno_valida_citacoes_e_persiste(cliente_basico: Any) -> None:
    c, llm, engine = cliente_basico
    r = c.post(
        "/chat", json={"mensagem": "Qual a alíquota da CBS?", "data_referencia": "2026-11-28"}
    )
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    eventos = _sse(r.text)
    nomes = [n for n, _ in eventos]
    assert nomes[0] == "inicio" and nomes[-1] == "fim"
    assert nomes.index("citacao") < nomes.index("texto", nomes.index("citacao"))
    texto = "".join(d["texto"] for n, d in eventos if n == "texto")
    chip = next(d for n, d in eventos if n == "citacao")
    assert texto == f"A CBS é cobrada a 0,9% em 2026 [[fonte:{chip['id']}]] e outra coisa ."
    assert chip["norma"] == "LC TESTE" and chip["dispositivo"] == "art346"
    assert ("citacao_removida", {"marcador": "fonte:999999"}) in eventos
    chamada = next(d for n, d in eventos if n == "ferramenta" and d["estado"] == "chamada")
    assert chamada["entrada"] == {"consulta": "alíquota de teste da CBS"}
    fim = eventos[-1][1]
    assert fim["citacoes_validas"] == 1 and fim["citacoes_invalidas"] == 1
    assert fim["uso"]["input_tokens"] == 10 and fim["uso"]["ferramentas"] == 1
    # system prompt com a data de referência
    assert llm.chamadas[0][0] == "Data: 28/11/2026 (2026-11-28)."

    with engine.connect() as conn:
        msgs = conn.execute(
            text("SELECT papel, conteudo, modelo, uso FROM mensagem ORDER BY id")
        ).all()
        assert [m.papel for m in msgs] == ["user", "assistant"]
        assert msgs[1].conteudo == texto and msgs[1].modelo == "falso-1"
        assert msgs[1].uso["citacoes_invalidas"] == 1
        cit = conn.execute(
            text("SELECT marcador, trecho_id, valida FROM citacao ORDER BY id")
        ).all()
        assert [(x.marcador, x.trecho_id, x.valida) for x in cit] == [
            (f"fonte:{chip['id']}", chip["id"], True),
            ("fonte:999999", None, False),
        ]
        rec = conn.execute(text("SELECT trecho_id FROM recuperacao ORDER BY posicao")).scalars()
        assert chip["id"] in list(rec)


@pytest.mark.integracao
def test_listar_renomear_e_apagar_conversas(cliente_basico: Any) -> None:
    c, _llm, engine = cliente_basico
    ids = [
        _sse(c.post("/chat", json={"mensagem": f"Pergunta {i}"}).text)[0][1]["conversa_id"]
        for i in (1, 2)
    ]
    lista = c.get("/conversas").json()
    assert [x["id"] for x in lista] == [ids[1], ids[0]]  # a mais recente primeiro
    assert lista[0]["titulo"] == "Pergunta 2" and lista[0]["mensagens"] == 2

    r = c.patch(f"/conversas/{ids[0]}", json={"titulo": "  Alíquota   da CBS "})
    assert r.status_code == 200 and r.json()["titulo"] == "Alíquota da CBS"
    assert c.get(f"/conversas/{ids[0]}").json()["titulo"] == "Alíquota da CBS"
    assert c.patch(f"/conversas/{ids[0]}", json={"titulo": "   "}).status_code == 422
    assert c.patch(f"/conversas/{uuid.uuid4()}", json={"titulo": "x"}).status_code == 404

    assert c.delete(f"/conversas/{ids[0]}").status_code == 204
    assert c.delete(f"/conversas/{ids[0]}").status_code == 404
    assert c.get(f"/conversas/{ids[0]}").status_code == 404
    assert [x["id"] for x in c.get("/conversas").json()] == [ids[1]]
    with engine.connect() as conn:  # mensagens e citações saem junto (CASCADE)
        n = conn.execute(
            text("SELECT count(*) FROM mensagem WHERE conversa_id = :c"), {"c": ids[0]}
        ).scalar_one()
    assert n == 0


@pytest.mark.integracao
def test_segundo_turno_usa_historico_e_exige_nova_recuperacao(base: Engine) -> None:  # noqa: F811
    ids: list[int] = []

    async def primeiro(f: dict[str, Ferramenta]) -> AsyncIterator[Evento]:
        async for ev in _buscar(f):
            if isinstance(ev, int):
                ids.append(ev)
            else:
                yield ev
        yield TextoDelta(f"Resposta [[fonte:{ids[0]}]].")
        yield Fim("falso-1", "end_turn")

    async def segundo(_f: dict[str, Ferramenta]) -> AsyncIterator[Evento]:
        # cita o ID da resposta anterior sem recuperar de novo nesta interação
        yield TextoDelta(f"Como dito, [[fonte:{ids[0]}]].")
        yield Fim("falso-1", "end_turn")

    roteiros = iter([primeiro, segundo])
    llm = LLMFalso(lambda f: next(roteiros)(f))
    try:
        with TestClient(_app(base, lambda: llm)) as c:
            e1 = _sse(c.post("/chat", json={"mensagem": "Pergunta 1"}).text)
            conversa = e1[0][1]["conversa_id"]
            e2 = _sse(c.post("/chat", json={"mensagem": "E então?", "conversa_id": conversa}).text)
            assert e2[0][1]["conversa_id"] == conversa
            assert e2[-1][1]["citacoes_invalidas"] == 1
            historico = llm.chamadas[1][1]
            assert [m.papel for m in historico] == ["user", "assistant", "user"]
            assert historico[1].conteudo == f"Resposta [[fonte:{ids[0]}]]."
            r = c.get(f"/conversas/{conversa}").json()
            assert [m["papel"] for m in r["mensagens"]] == ["user", "assistant"] * 2
            assert r["mensagens"][1]["citacoes"][0]["id"] == ids[0]
            assert r["mensagens"][3]["citacoes"] == []  # a inválida não aparece como chip
            assert (
                c.post(
                    "/chat", json={"mensagem": "x", "conversa_id": str(uuid.uuid4())}
                ).status_code
                == 404
            )
            assert c.get(f"/conversas/{uuid.uuid4()}").status_code == 404
    finally:
        with base.begin() as conn:
            conn.execute(text("TRUNCATE conversa RESTART IDENTITY CASCADE"))


@pytest.mark.integracao
def test_erro_do_llm_vira_evento_e_fica_registrado(base: Engine) -> None:  # noqa: F811
    async def quebra(_f: dict[str, Ferramenta]) -> AsyncIterator[Evento]:
        yield TextoDelta("Começo")
        raise ErroLLM("falha simulada")

    try:
        with TestClient(_app(base, lambda: LLMFalso(quebra))) as c:
            eventos = _sse(c.post("/chat", json={"mensagem": "x"}).text)
            assert (
                "erro",
                {"mensagem": "Não foi possível concluir a resposta. Tente de novo."},
            ) in eventos
            assert eventos[-1][0] == "fim" and eventos[-1][1]["uso"]["erro"] == "ErroLLM"
        with base.connect() as conn:
            assert (
                conn.execute(
                    text("SELECT conteudo FROM mensagem WHERE papel = 'assistant'")
                ).scalar_one()
                == "Começo"
            )
    finally:
        with base.begin() as conn:
            conn.execute(text("TRUNCATE conversa RESTART IDENTITY CASCADE"))


def test_sem_credencial_do_llm_responde_503_e_entrada_invalida_422(base: Engine) -> None:  # noqa: F811
    def sem_token() -> Any:
        raise ErroLLM("LLM_PROVIDER=agent_sdk exige CLAUDE_CODE_OAUTH_TOKEN no .env")

    with TestClient(_app(base, sem_token)) as c:
        r = c.post("/chat", json={"mensagem": "x"})
        assert r.status_code == 503 and "CLAUDE_CODE_OAUTH_TOKEN" in r.json()["detail"]
        assert c.post("/chat", json={"mensagem": "   "}).status_code == 422
        assert (
            c.post("/chat", json={"mensagem": "x", "data_referencia": "1999-01-01"}).status_code
            == 422
        )


@pytest.mark.integracao
def test_regenerar_substitui_o_ultimo_turno(cliente_basico: Any) -> None:
    c, llm, engine = cliente_basico

    def mensagens(cid: str) -> list[tuple[str, str]]:
        with engine.connect() as conn:
            return [
                (r.papel, r.conteudo)
                for r in conn.execute(
                    text("SELECT papel, conteudo FROM mensagem WHERE conversa_id = :c ORDER BY id"),
                    {"c": cid},
                )
            ]

    def enviar(texto: str, cid: str | None = None, regenerar: bool = False) -> str:
        corpo: dict[str, Any] = {"mensagem": texto, "regenerar": regenerar}
        if cid:
            corpo["conversa_id"] = cid
        r = c.post("/chat", json=corpo)
        assert r.status_code == 200
        return str(dict(_sse(r.text))["inicio"]["conversa_id"])

    cid = enviar("qual a alíquota de teste da CBS?")
    enviar("e a do IBS?", cid)
    antes = mensagens(cid)
    assert [p for p, _ in antes] == ["user", "assistant", "user", "assistant"]

    # regenerar a última pergunta: continua com 4 mensagens e a pergunta não se repete
    enviar("e a do IBS?", cid, regenerar=True)
    depois = mensagens(cid)
    assert [p for p, _ in depois] == ["user", "assistant", "user", "assistant"]
    assert [t for p, t in depois if p == "user"] == [
        "qual a alíquota de teste da CBS?",
        "e a do IBS?",
    ]
    # o LLM viu só uma vez a pergunta regenerada
    historico = llm.chamadas[-1][1]
    assert [m.conteudo for m in historico if m.papel == "user"].count("e a do IBS?") == 1

    # texto diferente da última pergunta: a flag não apaga nada, vira turno novo
    enviar("outra pergunta", cid, regenerar=True)
    assert len(mensagens(cid)) == 6


@pytest.mark.integracao
def test_limite_de_turnos_simultaneos(cliente_basico: Any) -> None:
    c, _llm, _ = cliente_basico
    servico = c.app.state.chat
    assert servico.turnos_ativos == 0
    servico.turnos_ativos = servico.max_simultaneos  # lotado
    r = c.post("/chat", json={"mensagem": "qual a alíquota de teste da CBS?"})
    assert r.status_code == 429 and r.headers["Retry-After"] == "10"
    servico.turnos_ativos = 0
    r = c.post("/chat", json={"mensagem": "qual a alíquota de teste da CBS?"})
    assert r.status_code == 200
    assert servico.turnos_ativos == 0  # o turno concluído solta a vaga


def test_ping_enquanto_o_modelo_demora(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio

    from app.chat import rotas
    from app.chat.orquestrador import Texto

    monkeypatch.setattr(rotas, "INTERVALO_PING", 0.01)

    async def lento() -> AsyncIterator[Any]:
        await asyncio.sleep(0.05)
        yield Texto("oi")

    async def coletar() -> list[str]:
        return [x async for x in rotas._com_ping(lento())]

    saida = asyncio.run(coletar())
    assert saida[0] == ": ping\n\n" and saida[-1] == 'event: texto\ndata: {"texto": "oi"}\n\n'


@pytest.mark.integracao
def test_desconexao_persiste_resposta_parcial(base: Engine) -> None:  # noqa: F811
    import asyncio

    async def longo(_f: dict[str, Ferramenta]) -> AsyncIterator[Evento]:
        yield TextoDelta("parte 1 ")
        await asyncio.sleep(10)
        yield TextoDelta("nunca chega")

    async def rodar() -> None:
        eng = criar_engine(base.url.render_as_string(hide_password=False))
        try:
            servico = ServicoChat(
                criar_sessionmaker(eng), EmbeddingFalso(), Settings(), lambda: LLMFalso(longo), ""
            )
            cid, mid, ant = await servico.abrir("pergunta", date(2026, 11, 28), None)
            gen = servico.responder(cid, mid, ant, "pergunta", date(2026, 11, 28))
            assert type(await anext(gen)).__name__ == "Inicio"
            assert type(await anext(gen)).__name__ == "Texto"
            await gen.aclose()  # o cliente foi embora
        finally:
            await eng.dispose()

    try:
        asyncio.run(rodar())
        with base.connect() as conn:
            m = conn.execute(
                text("SELECT conteudo, uso FROM mensagem WHERE papel = 'assistant'")
            ).one()
            assert m.conteudo == "parte 1 " and m.uso["interrompida"] is True
    finally:
        with base.begin() as conn:
            conn.execute(text("TRUNCATE conversa RESTART IDENTITY CASCADE"))


@pytest.mark.integracao
def test_citacao_de_documento_no_turno(base: Engine) -> None:  # noqa: F811
    async def roteiro(f: dict[str, Ferramenta]) -> AsyncIterator[Evento]:
        texto, _erro = await executar_ferramenta(
            f["buscar_legislacao"], {"consulta": "alíquota de teste da CBS"}
        )
        doc = json.loads(texto)["trechos"][0]["documento_id"]
        yield TextoDelta(f"A LC TESTE é a fonte [[doc:{doc}]] e não [[doc:999999]].")
        yield Fim("falso-1", "end_turn")

    try:
        with TestClient(_app(base, lambda: LLMFalso(roteiro))) as c:
            eventos = _sse(c.post("/chat", json={"mensagem": "x"}).text)
            chip = next(d for n, d in eventos if n == "citacao")
            assert chip["tipo_citacao"] == "documento" and chip["norma"] == "LC TESTE"
            texto = "".join(d["texto"] for n, d in eventos if n == "texto")
            assert texto == f"A LC TESTE é a fonte [[doc:{chip['id']}]] e não ."
            assert eventos[-1][1]["citacoes_invalidas"] == 1
            conversa = eventos[0][1]["conversa_id"]
            cits = c.get(f"/conversas/{conversa}").json()["mensagens"][1]["citacoes"]
            assert [(x["tipo_citacao"], x["id"]) for x in cits] == [("documento", chip["id"])]
        with base.connect() as conn:
            linhas = conn.execute(
                text("SELECT marcador, trecho_id, documento_id, valida FROM citacao ORDER BY id")
            ).all()
            assert [(x.marcador, x.trecho_id, x.documento_id, x.valida) for x in linhas] == [
                (f"doc:{chip['id']}", None, chip["id"], True),
                ("doc:999999", None, None, False),
            ]
    finally:
        with base.begin() as conn:
            conn.execute(text("TRUNCATE conversa RESTART IDENTITY CASCADE"))


@pytest.mark.integracao
def test_texto_depois_da_busca_comeca_novo_paragrafo(base: Engine) -> None:  # noqa: F811
    async def roteiro(f: dict[str, Ferramenta]) -> AsyncIterator[Evento]:
        yield TextoDelta("Vou tentar de novo.")
        yield FerramentaChamada("t1", "buscar_legislacao", {"consulta": "alíquota"})
        _, erro = await executar_ferramenta(f["buscar_legislacao"], {"consulta": "alíquota"})
        yield FerramentaResultado("t1", "buscar_legislacao", erro)
        yield TextoDelta("A CBS é de 0,9%.")
        yield Fim("falso-1", "end_turn")

    try:
        with TestClient(_app(base, lambda: LLMFalso(roteiro))) as c:
            eventos = _sse(c.post("/chat", json={"mensagem": "x"}).text)
            texto = "".join(d["texto"] for n, d in eventos if n == "texto")
            assert texto == "Vou tentar de novo.\n\nA CBS é de 0,9%."
    finally:
        with base.begin() as conn:
            conn.execute(text("TRUNCATE conversa RESTART IDENTITY CASCADE"))


def test_mensagem_de_limite_de_uso() -> None:
    from app.chat.orquestrador import _mensagem_de_erro

    msg = _mensagem_de_erro(
        ErroLLM(
            "Agent SDK terminou com erro (success): You've hit your weekly limit · resets 7am (UTC)"
        )
    )
    assert "limite de uso" in msg and "7am (UTC)" in msg
    assert (
        _mensagem_de_erro(RuntimeError("x"))
        == "Não foi possível concluir a resposta. Tente de novo."
    )
