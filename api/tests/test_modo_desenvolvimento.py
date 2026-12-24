"""Etapa 4: modo Desenvolvimento (leiaute, comparação de versões de NT, especificação)."""

import asyncio
import json
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import date
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.aprovacoes.rotas import router as aprovacoes_router
from app.chat.orquestrador import ServicoChat
from app.chat.rotas import router as chat_router
from app.conector_sistema import IMPACTO_A_CONFIRMAR
from app.config import Settings
from app.db import criar_engine, criar_sessionmaker
from app.desenvolvimento.especificacoes import faltando, montar_especificacao
from app.desenvolvimento.especificacoes import router as especificacoes_router
from app.desenvolvimento.leiaute import (
    AVISO_REMOCAO,
    comparar_campos,
    comparar_versoes,
    consultar_leiaute,
    mudancas_no_texto,
)
from app.ferramentas import ContextoFerramentas, criar_ferramentas
from app.llm import Evento, Ferramenta, Fim, TextoDelta
from app.llm.base import executar_ferramenta
from tests.test_busca import EmbeddingFalso
from tests.test_chat import LLMFalso, _buscar, _sse
from tests.test_ferramentas import base  # noqa: F401

# ------------------------------------------------------------------ comparação (unidade)


def test_mudancas_no_texto_por_palavras() -> None:
    m = mudancas_no_texto(
        "Rejeitar se vBC difere de vProd.", "Rejeitar se vBC difere de vProd menos vDesc."
    )
    assert m == {"saiu": ["vProd."], "entrou": ["vProd menos vDesc."]}
    assert mudancas_no_texto("igual", "igual") == {"saiu": [], "entrou": []}


def _c(id_campo: str, doc: int, **attrs: str) -> dict[str, Any]:
    return {"id_campo": id_campo, "documento_id": doc, "campo": id_campo.lower(), **attrs}


def test_comparar_campos_ignora_espaco_e_nao_inventa_remocao() -> None:
    antes = {
        "X01": _c("X01", 1, tamanho="13v2", observacao="Valor do\ndiferimento"),
        "X02": _c("X02", 1, tamanho="1"),
    }
    depois = {
        "X01": _c("X01", 2, tamanho="15v2", observacao="Valor do diferimento"),
        "X03": _c("X03", 2, tamanho="2"),
    }
    r = comparar_campos(antes, depois)
    assert [(c["tipo"], c["id_campo"]) for c in r] == [("alterado", "X01"), ("criado", "X03")]
    assert r[0]["alteracoes"] == {"tamanho": {"antes": "13v2", "depois": "15v2"}}
    # X02 só não foi reimpresso: não aparece como removido
    assert all(c["id_campo"] != "X02" for c in r)


# ------------------------------------------------------------------ especificação (unidade)

ESPEC = """**Título:** Novo campo vDif no grupo do IBS

## Resumo da mudança
A NT 2099.002 v1.20 cria o campo X03 [[fonte:7]].

## Campos
| id | tag | tamanho |
|---|---|---|
| X03 | x03 | 2 |

## Regras de validação
Regra C: rejeitar se X03 ausente [[fonte:7]].

## Cálculos
Não se aplica.

## Exceções
Nenhuma exceção na fonte.

## Critérios de aceite
- Dado X03 ausente, quando transmitir, então rejeita.

## Casos de teste
| cenário | entrada | esperado |
|---|---|---|
| sem X03 | fictícia | rejeição |

## Impacto no sistema
Alterar a unit UFiscal.pas (inventado pelo modelo).

## Fonte
NT 2099.002 v1.20, regra C [[fonte:7]].
"""


def test_montar_especificacao_le_titulo_e_secoes() -> None:
    e = montar_especificacao(ESPEC, "conversa")
    assert e["titulo"] == "Novo campo vDif no grupo do IBS"
    assert set(e["secoes"]) == {
        "resumo_da_mudanca",
        "campos",
        "regras_de_validacao",
        "calculos",
        "excecoes",
        "criterios_de_aceite",
        "casos_de_teste",
        "fonte",
    }
    assert "impacto_no_sistema" not in e["secoes"]  # o impacto é do backend, não do modelo
    assert faltando(e["secoes"]) == []
    parcial = montar_especificacao("## Campos\nX03\n\n## Fonte\nNT", None)
    assert parcial["titulo"] == "Especificação sem título"
    assert faltando(parcial["secoes"]) == [
        "Regras de validação",
        "Cálculos",
        "Exceções",
        "Critérios de aceite",
        "Casos de teste",
    ]


# ------------------------------------------------------------------ leiaute na base (integração)

H = ("c1" * 32, "c2" * 32, "c3" * 32)
VERSOES = [
    ("1.00", "2026-03-01", "substituido"),
    ("1.10", "2026-06-01", "substituido"),
    ("1.20", "2026-09-01", "ativo"),
]
# o que cada versão reimprime do leiaute (como nas NTs reais: só os grupos que ela muda)
CAMPOS = {
    "1.00": [
        ("X01", "x01", "13v2", "Valor do\ndiferimento", "/NFe/infNFe/total/g/x01", "G01"),
        ("X02", "x02", "1", None, "/NFe/infNFe/total/g/x02", "G01"),
    ],
    "1.10": [("X01", "x01", "13v2", "Valor do diferimento", "/NFe/infNFe/total/g/x01", "G01")],
    "1.20": [
        ("X01", "x01", "15v2", "Valor do diferimento", "/NFe/infNFe/total/g/x01", "G01"),
        ("X03", "x03", "2", None, "/NFe/infNFe/total/g/x03", "G01"),
    ],
}
# regras (texto completo em cada versão)
REGRAS = {
    "1.00": {"A": "Rejeitar se x01 difere de vProd.", "B": "Rejeitar se x02 vazio."},
    "1.10": {"A": "Rejeitar se x01 difere de vProd.", "B": "Rejeitar se x02 vazio."},
    "1.20": {"A": "Rejeitar se x01 difere de vProd menos vDesc.", "C": "Rejeitar se x03 ausente."},
}


@pytest.fixture
def nt_tres_versoes(banco_migrado: Engine) -> Iterator[dict[str, int]]:
    docs: dict[str, int] = {}
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))
        for (versao, pub, status), h in zip(VERSOES, H, strict=True):
            d = c.execute(
                text("""INSERT INTO documento_fonte (tipo, identificador, escopo, versao, orgao,
                    url_oficial, data_publicacao, hash_conteudo, status)
                    VALUES ('nt', 'NT 2099.002', 'nfe', :v, 'ENCAT', :u, :p, :h, :s)
                    RETURNING id"""),
                {
                    "v": versao,
                    "u": f"https://exemplo.invalid/{versao}",
                    "p": pub,
                    "h": h,
                    "s": status,
                },
            ).scalar_one()
            docs[versao] = d
            for ordem, (cod, texto_) in enumerate(REGRAS[versao].items()):
                c.execute(
                    text("""INSERT INTO trecho (documento_id, chave_dispositivo,
                        caminho_hierarquico, tipo_trecho, ordem, texto, vigencia_inicio)
                        VALUES (:d, :k, :cam, 'regra_validacao', :o, :t, :p)"""),
                    {
                        "d": d,
                        "k": f"regra:{cod}",
                        "cam": f"NT 2099.002 > regra {cod}",
                        "o": ordem,
                        "t": texto_,
                        "p": pub,
                    },
                )
            c.execute(
                text("""INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico,
                    tipo_trecho, ordem, texto, vigencia_inicio)
                    VALUES (:d, 'cronograma', 'cronograma', 'secao', -1, :t, :p)"""),
                {"d": d, "t": f"cronograma {versao}", "p": pub},
            )
            for n, (idc, campo, tam, obs, xp, pai) in enumerate(CAMPOS[versao]):
                c.execute(
                    text("""INSERT INTO nt_campo (documento_id, id_campo, numero, campo,
                        elemento, pai, tipo, ocorrencia, tamanho, observacao, pagina, xpath)
                        VALUES (:d, :i, :n, :c, 'E', :pai, 'N', '1-1', :t, :o, 10, :x)"""),
                    {
                        "d": d,
                        "i": idc,
                        "n": f"9.{n}",
                        "c": campo,
                        "pai": pai,
                        "t": tam,
                        "o": obs,
                        "x": xp,
                    },
                )
    yield docs
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))


def _rodar(engine: Engine, f: Any) -> Any:
    async def tarefa() -> Any:
        eng = criar_engine(engine.url.render_as_string(hide_password=False))
        try:
            async with criar_sessionmaker(eng)() as s:
                return await f(s)
        finally:
            await eng.dispose()

    return asyncio.run(tarefa())


@pytest.mark.integracao
def test_comparar_versoes_regras_e_campos(
    banco_migrado: Engine, nt_tres_versoes: dict[str, int]
) -> None:
    r = _rodar(banco_migrado, lambda s: comparar_versoes(s, "NT 2099.002", "1.00", "1.20"))
    assert r["versoes_no_intervalo"] == ["1.10", "1.20"]
    assert r["contagem"] == {
        "dispositivos": {"criado": 1, "alterado": 1, "removido": 1},
        "campos": {"criado": 1, "alterado": 1},
    }
    por_tipo = {d["tipo"]: d for d in r["dispositivos"]}
    assert por_tipo["alterado"]["mudancas"] == {
        "saiu": ["vProd."],
        "entrou": ["vProd menos vDesc."],
    }
    assert por_tipo["criado"]["dispositivo"].endswith("regra C")
    assert por_tipo["removido"]["texto_anterior"] == "Rejeitar se x02 vazio."
    assert all("cronograma" not in d["dispositivo"] for d in r["dispositivos"])
    x01 = next(c for c in r["campos"] if c["id_campo"] == "X01")
    assert x01["alteracoes"] == {"tamanho": {"antes": "13v2", "depois": "15v2"}}
    assert x01["documento_id"] == nt_tres_versoes["1.20"]
    assert r["aviso_leiaute"] == AVISO_REMOCAO

    # 1.00 -> 1.10: o X01 reimpresso só com quebra de linha diferente não é mudança
    r2 = _rodar(banco_migrado, lambda s: comparar_versoes(s, "NT 2099.002", "1.00", "1.10"))
    assert r2["contagem"]["campos"] == {"criado": 0, "alterado": 0}
    assert r2["dispositivos"] == []

    erros = [
        _rodar(banco_migrado, lambda s: comparar_versoes(s, "NT 2099.002", "1.20", "1.00")),
        _rodar(banco_migrado, lambda s: comparar_versoes(s, "NT 2099.002", "1.00", "9.99")),
        _rodar(banco_migrado, lambda s: comparar_versoes(s, "NT 1999.001", "1.00", "1.10")),
    ]
    assert "anterior" in erros[0]["erro"]
    assert "9.99" in erros[1]["erro"] and erros[1]["versoes"] == ["1.00", "1.10", "1.20"]
    assert "não está na base" in erros[2]["erro"]


@pytest.mark.integracao
def test_consultar_leiaute_usa_a_ultima_definicao_ate_a_versao(
    banco_migrado: Engine, nt_tres_versoes: dict[str, int]
) -> None:
    def q(termo: str, versao: str | None = None, d: date = date(2026, 12, 1)) -> Any:
        return _rodar(
            banco_migrado, lambda s: consultar_leiaute(s, "NT 2099.002", termo, d, versao)
        )

    na_110 = q("X01", "1.10")
    (campo,) = na_110["campos"]
    assert (campo["tamanho"], campo["versao_da_definicao"]) == ("13v2", "1.10")
    assert campo["documento_id"] == nt_tres_versoes["1.10"]
    # pela data: em 01/07/2026 valia a 1.10; em 01/12/2026, a 1.20
    assert q("x01", d=date(2026, 7, 1))["versao_consultada"]["versao"] == "1.10"
    assert q("x01")["campos"][0]["tamanho"] == "15v2"
    # X02 continua no leiaute da 1.20 (definido na 1.00, nunca reimpresso)
    assert q("g/x02")["campos"][0]["versao_da_definicao"] == "1.00"
    assert {c["id_campo"] for c in q("G01")["campos"]} == {"X01", "X02", "X03"}
    assert q("X03", "1.10")["total"] == 0 and "aviso" in q("X03", "1.10")
    assert "não está na base" in q("X01", "7.00")["erro"]
    assert "publicada" in q("X01", d=date(2026, 1, 1))["erro"]


@pytest.mark.integracao
def test_ferramentas_registram_o_que_pode_ser_citado(
    banco_migrado: Engine, nt_tres_versoes: dict[str, int]
) -> None:
    async def rodar() -> tuple[dict[str, Any], dict[str, Any], ContextoFerramentas]:
        eng = criar_engine(banco_migrado.url.render_as_string(hide_password=False))
        ctx = ContextoFerramentas(
            criar_sessionmaker(eng), EmbeddingFalso(), Settings(), date(2026, 12, 1)
        )
        f = {x.nome: x for x in criar_ferramentas(ctx)}
        try:
            t1, e1 = await executar_ferramenta(
                f["comparar_versoes_nt"],
                {"identificador": "NT 2099.002", "de": "1.00", "para": "1.20"},
            )
            t2, e2 = await executar_ferramenta(
                f["consultar_leiaute"], {"identificador": "NT 2099.002", "termo": "X03"}
            )
            _, e3 = await executar_ferramenta(
                f["comparar_versoes_nt"],
                {"identificador": "NT 2099.002", "de": "x", "para": "1.20"},
            )
        finally:
            await eng.dispose()
        assert not e1 and not e2 and e3  # versão fora do padrão é recusada pelo schema
        return json.loads(t1), json.loads(t2), ctx

    comp, leiaute, ctx = asyncio.run(rodar())
    ids_trechos = {
        i for d in comp["dispositivos"] for i in (d["trecho_id_anterior"], d["trecho_id_novo"]) if i
    }
    assert ids_trechos and ids_trechos <= ctx.recuperados
    assert set(nt_tres_versoes.values()) >= ctx.documentos >= {nt_tres_versoes["1.20"]}
    assert "como_citar" in comp and leiaute["campos"][0]["id_campo"] == "X03"


# ------------------------------------------------------------------ especificação (integração)


def _app(engine: Engine, fabrica_llm: Any) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        eng = criar_engine(engine.url.render_as_string(hide_password=False))
        sm = criar_sessionmaker(eng)
        app.state.sessionmaker = sm
        app.state.chat = ServicoChat(
            sm,
            EmbeddingFalso(),
            Settings(),
            fabrica_llm,
            "BASE {{data_referencia}}.",
            {"suporte": "MODO SUPORTE", "desenvolvimento": "MODO DEV"},
        )
        yield
        await eng.dispose()

    app = FastAPI(lifespan=lifespan)
    for r in (chat_router, especificacoes_router, aprovacoes_router):
        app.include_router(r)
    return app


def _roteiro(texto_: str, citar: bool = True) -> Any:
    async def roteiro(f: dict[str, Ferramenta]) -> AsyncIterator[Evento]:
        tid = 0
        async for ev in _buscar(f):
            if isinstance(ev, int):
                tid = ev
            else:
                yield ev
        yield TextoDelta(texto_.replace("[[fonte:7]]", f"[[fonte:{tid}]]" if citar else ""))
        yield Fim("falso-1", "end_turn", {})

    return roteiro


@pytest.fixture
def cliente_dev(base: Engine) -> Iterator[tuple[TestClient, dict[str, Any]]]:  # noqa: F811
    llm: dict[str, Any] = {"atual": LLMFalso(_roteiro(ESPEC))}
    with TestClient(_app(base, lambda: llm["atual"])) as c:
        yield c, llm
    with base.begin() as conn:
        conn.execute(text("TRUNCATE especificacao, chamado, conversa RESTART IDENTITY CASCADE"))


def _resposta(c: TestClient, modo: str = "desenvolvimento") -> int:
    r = c.post(
        "/chat",
        json={"mensagem": "especifique", "data_referencia": "2026-11-28", "modo": modo},
    )
    assert r.status_code == 200, r.text
    return int(next(d for n, d in _sse(r.text) if n == "fim")["mensagem_id"])


@pytest.mark.integracao
def test_especificacao_do_registro_a_aprovacao(cliente_dev: Any) -> None:
    c, _ = cliente_dev
    mid = _resposta(c)
    r = c.post("/especificacoes", json={"mensagem_id": mid})
    assert r.status_code == 201, r.text
    e = r.json()
    assert (e["status"], e["titulo"], e["faltando"]) == (
        "rascunho",
        "Novo campo vDif no grupo do IBS",
        [],
    )
    assert e["impacto_sistema"] == IMPACTO_A_CONFIRMAR  # não a "unit" inventada
    assert [f["norma"] for f in e["fontes"]] == ["LC TESTE"]
    assert c.post("/especificacoes", json={"mensagem_id": mid}).json()["ja_existia"] is True
    assert c.post("/especificacoes", json={"mensagem_id": mid - 1}).status_code == 422

    url = f"/especificacoes/{e['id']}"
    editada = c.patch(url, json={"secoes": {"calculos": "Sem cálculo novo."}}).json()
    assert editada["secoes"]["calculos"] == "Sem cálculo novo."
    assert editada["secoes"]["campos"] == e["secoes"]["campos"]  # o resto fica
    assert c.patch(url, json={"secoes": {"impacto_no_sistema": "x"}}).status_code == 422
    assert c.patch(url, json={}).status_code == 422
    assert c.patch(url, json={"status": "aprovada"}).status_code == 422  # só o analista aprova

    enviada = c.patch(url, json={"status": "aguardando_aprovacao"}).json()
    assert enviada["status"] == "aguardando_aprovacao"
    assert c.patch(url, json={"titulo": "outro"}).status_code == 409
    pendentes = c.get("/aprovacoes").json()["especificacoes"]
    assert [p["id"] for p in pendentes] == [e["id"]]

    decisao = {"decisao": "aprovar", "analista": "Analista Fictício"}
    ok = c.post(f"/aprovacoes/especificacao/{e['id']}", json=decisao)
    assert ok.status_code == 200 and ok.json()["status"] == "aprovada"
    aprovada = c.get(url).json()
    assert aprovada["analista"] == "Analista Fictício" and aprovada["decidido_em"]
    assert c.post(f"/aprovacoes/especificacao/{e['id']}", json=decisao).status_code == 409
    assert c.patch(url, json={"status": "rascunho"}).status_code == 409  # aprovada não volta
    assert c.get("/aprovacoes").json()["especificacoes"] == []
    assert c.get("/especificacoes", params={"status": "aprovada"}).json()[0]["id"] == e["id"]
    assert c.get("/especificacoes", params={"status": "x"}).status_code == 422


@pytest.mark.integracao
def test_especificacao_incompleta_ou_sem_fonte_nao_vai_para_aprovacao(cliente_dev: Any) -> None:
    c, llm = cliente_dev
    llm["atual"].roteiro = _roteiro("## Campos\nX03 [[fonte:7]]\n\n## Fonte\nNT [[fonte:7]]")
    e = c.post("/especificacoes", json={"mensagem_id": _resposta(c)}).json()
    url = f"/especificacoes/{e['id']}"
    r = c.patch(url, json={"status": "aguardando_aprovacao"})
    assert r.status_code == 422 and "Casos de teste" in r.json()["detail"]

    llm["atual"].roteiro = _roteiro(ESPEC, citar=False)
    sem_fonte = c.post("/especificacoes", json={"mensagem_id": _resposta(c)}).json()
    assert sem_fonte["fontes"] == [] and sem_fonte["faltando"] == []
    r = c.patch(f"/especificacoes/{sem_fonte['id']}", json={"status": "aguardando_aprovacao"})
    assert r.status_code == 422 and "sem fonte" in r.json()["detail"]

    # rejeitada volta a rascunho para correção, sem perder a nota do analista
    llm["atual"].roteiro = _roteiro(ESPEC)
    e3 = c.post("/especificacoes", json={"mensagem_id": _resposta(c)}).json()
    url3 = f"/especificacoes/{e3['id']}"
    c.patch(url3, json={"status": "aguardando_aprovacao"})
    c.post(
        f"/aprovacoes/especificacao/{e3['id']}",
        json={"decisao": "rejeitar", "analista": "Analista Fictício", "nota": "faltou exceção"},
    )
    assert c.get(url3).json()["status"] == "rejeitada"
    volta = c.patch(url3, json={"status": "rascunho"}).json()
    assert (volta["status"], volta["analista"], volta["nota_decisao"]) == (
        "rascunho",
        None,
        "faltou exceção",
    )

    # resposta do modo Suporte não vira especificação
    llm["atual"].roteiro = _roteiro(ESPEC)
    r = c.post("/especificacoes", json={"mensagem_id": _resposta(c, "suporte")})
    assert r.status_code == 422 and "Desenvolvimento" in r.json()["detail"]
