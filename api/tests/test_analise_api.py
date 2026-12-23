"""POST /xml/analisar, severidade pela situação da regra e a ferramenta analisar_xml."""

import asyncio
import json
from collections.abc import Iterator
from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.analise.rotas import router
from app.analise.servico import _classificar
from app.config import Settings
from app.db import criar_engine, criar_sessionmaker
from app.ferramentas import ContextoFerramentas, criar_ferramentas
from app.llm.base import executar_ferramenta
from tests.test_busca import EmbeddingFalso

MODELO = (Path(__file__).parent / "fixtures" / "nfe_modelo.xml").read_bytes()
COM_ERRO = MODELO.replace(b"<pCBS>0.9000</pCBS>", b"<pCBS>1.0000</pCBS>")


def test_gravidade_pela_situacao_da_regra() -> None:
    d = date(2026, 11, 30)
    assert _classificar("definida", date(2026, 10, 5), None, d) == "erro"
    assert _classificar("definida", date(2026, 12, 14), None, d) == "info"  # ainda não vale
    assert _classificar("definida", date(2026, 10, 5), date(2026, 11, 16), d) is None  # encerrada
    assert _classificar("implementacao_futura", None, None, d) == "info"
    assert _classificar("incerta", None, None, d) == "aviso"
    assert _classificar(None, None, None, d) == "aviso"  # sem linha de vigência
    assert _classificar("nao_aplicavel", None, None, d) is None
    assert _classificar("sem_efeitos", None, None, d) is None


@pytest.fixture
def base(banco_migrado: Engine) -> Iterator[Engine]:
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte, analise_xml RESTART IDENTITY CASCADE"))
        tab = c.execute(
            text("""INSERT INTO documento_fonte (tipo, identificador, versao, orgao, url_oficial,
                hash_conteudo, data_publicacao, vigencia_inicio) VALUES ('tabela', 'IT TESTE', '1',
                'X', 'https://x', :h, '2026-01-01', '2026-01-01') RETURNING id"""),
            {"h": "a" * 64},
        ).scalar_one()
        for tabela, codigo in [("cst", "000"), ("cclasstrib", "000001")]:
            c.execute(
                text("""INSERT INTO tabela_codigo (documento_id, tabela, codigo, descricao,
                    vigencia_inicio) VALUES (:d, :t, :c, 'x', '2025-01-01')"""),
                {"d": tab, "t": tabela, "c": codigo},
            )
        nt = c.execute(
            text("""INSERT INTO documento_fonte (tipo, identificador, versao, orgao, url_oficial,
                hash_conteudo, data_publicacao, vigencia_inicio, escopo) VALUES ('nt', 'NT TESTE',
                '1.00', 'X', 'https://x', :h, '2026-10-01', '2026-10-05', 'nfe') RETURNING id"""),
            {"h": "b" * 64},
        ).scalar_one()
        trecho = c.execute(
            text("""INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico,
                tipo_trecho, ordem, texto, vigencia_inicio) VALUES (:d, 'regra:UB56-10',
                'NT TESTE > regra UB56-10', 'regra_validacao', 1, 'Regra UB56-10 — pCBS 0,9%',
                '2026-10-05') RETURNING id"""),
            {"d": nt},
        ).scalar_one()
        regra = c.execute(
            text("""INSERT INTO regra_validacao (nt_id, trecho_id, codigo, descricao)
                VALUES (:n, :t, 'UB56-10', 'x') RETURNING id"""),
            {"n": nt, "t": trecho},
        ).scalar_one()
        c.execute(
            text("""INSERT INTO regra_vigencia (regra_validacao_id, crt, modelo, situacao,
                vigencia_inicio, precisao, fonte)
                VALUES (:r, 3, 55, 'definida', '2026-10-05', 'dia', 'teste')"""),
            {"r": regra},
        )
    yield banco_migrado
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte, analise_xml RESTART IDENTITY CASCADE"))


@pytest.fixture
def cliente(base: Engine) -> Iterator[TestClient]:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> Any:
        eng = criar_engine(base.url.render_as_string(hide_password=False))
        app.state.sessionmaker = criar_sessionmaker(eng)
        yield
        await eng.dispose()

    app = FastAPI(lifespan=lifespan)
    app.include_router(router)
    with TestClient(app) as c:
        yield c


def _enviar(c: TestClient, xml: bytes, data: str = "2026-11-30") -> Any:
    return c.post(
        "/xml/analisar",
        files={"arquivo": ("nfe.xml", xml, "application/xml")},
        data={"data_referencia": data},
    )


@pytest.mark.integracao
def test_xml_limpo_e_xml_com_erro(cliente: TestClient) -> None:
    ok = _enviar(cliente, MODELO).json()
    assert ok["achados"] == [] and ok["xsd"]["valido"] and ok["xsd"]["sem_assinatura"]
    assert ok["documento"]["emitente"] == "12.345.***/****-**"
    assert "12345678000195" not in json.dumps(ok)  # CNPJ nem na chave de acesso

    r = _enviar(cliente, COM_ERRO).json()
    (a,) = [x for x in r["achados"] if x["codigo"] == "UB56-10"]
    assert (a["severidade"], a["icone"], a["item"]) == ("erro", "🔴", 1)
    assert (a["encontrado"], a["esperado"]) == ("1.0000", "0.9")
    assert a["situacao_da_regra"]["situacao"] == "definida" and a["regra_trecho_id"]
    # a mesma regra, em data anterior à produção (05/10/2026): só informa
    antes = _enviar(cliente, COM_ERRO, "2026-09-01").json()
    assert next(x for x in antes["achados"] if x["codigo"] == "UB56-10")["severidade"] == "info"
    sem_vigencia = _enviar(cliente, COM_ERRO.replace(b"<CRT>3</CRT>", b"<CRT>4</CRT>")).json()
    # CRT 4 sem linha de vigência: o achado fica como aviso (🟡), não como rejeição
    assert (
        next(x for x in sem_vigencia["achados"] if x["codigo"] == "UB56-10")["severidade"]
        == "aviso"
    )


@pytest.mark.integracao
def test_erros_de_entrada(cliente: TestClient) -> None:
    for xml, trecho in [(b"", "vazio"), (b"<x/>", "não é uma NF-e"), (b"lixo", "mal formado")]:
        r = _enviar(cliente, xml)
        assert r.status_code == 422 and trecho in r.json()["detail"]
    assert cliente.get("/xml/analises/00000000-0000-0000-0000-000000000000").status_code == 404


@pytest.mark.integracao
def test_analise_gravada_sem_o_xml_e_a_ferramenta(base: Engine, cliente: TestClient) -> None:
    r = _enviar(cliente, COM_ERRO).json()
    assert cliente.get(f"/xml/analises/{r['id']}").json()["achados"] == r["achados"]
    with base.connect() as c:
        bruto = c.execute(text("SELECT resultado::text FROM analise_xml")).scalar_one()
    assert "12345678000195" not in bruto and "<infNFe" not in bruto  # só o resultado

    async def chamar(entrada: dict[str, Any]) -> tuple[dict[str, Any], ContextoFerramentas]:
        eng = criar_engine(base.url.render_as_string(hide_password=False))
        try:
            ctx = ContextoFerramentas(
                criar_sessionmaker(eng), EmbeddingFalso(), Settings(), date(2026, 11, 30)
            )
            f = {x.nome: x for x in criar_ferramentas(ctx)}["analisar_xml"]
            texto, erro = await executar_ferramenta(f, entrada)
            return {"erro": erro, **json.loads(texto)}, ctx
        finally:
            await eng.dispose()

    saida, ctx = asyncio.run(chamar({"arquivo_id": r["id"]}))
    assert not saida["erro"] and saida["contagem"]["erro"] == 1
    trecho = next(a["regra_trecho_id"] for a in saida["achados"] if a["codigo"] == "UB56-10")
    assert trecho in ctx.recuperados  # a regra violada é citável
    invalida, _ = asyncio.run(chamar({"arquivo_id": "x" * 36}))
    assert "inválido" in invalida["erro"]
    inexistente, _ = asyncio.run(chamar({"arquivo_id": "00000000-0000-0000-0000-000000000000"}))
    assert "não encontrada" in inexistente["erro"]


@pytest.mark.integracao
def test_resultado_diz_de_quando_sao_os_dados(base: Engine, cliente: TestClient) -> None:
    with base.begin() as c:
        c.execute(text("TRUNCATE ingestao_log RESTART IDENTITY"))
    nunca = _enviar(cliente, MODELO).json()["atualizacao"]
    assert nunca["pacote_xsd"] == "PL_010h_v1.03"
    assert nunca["pacote_xsd_publicado_em"] == "2026-11-13"
    assert (nunca["ultima_coleta"], nunca["coleta_atrasada"]) == (None, True)

    with base.begin() as c:
        passos = [("nts", 30, ["NT 2026.011"]), ("tabelas", 5, []), ("avisos", 5, [])]
        for passo, horas, curadoria in passos:
            c.execute(
                text("""INSERT INTO ingestao_log (origem, fonte, iniciado_em, finalizado_em, status,
                        detalhes) VALUES ('agendada', :f, now() - make_interval(hours => :h),
                        now() - make_interval(hours => :h), 'sem_novidade', CAST(:d AS jsonb))"""),
                {
                    "f": f"coletor:{passo}",
                    "h": horas,
                    "d": json.dumps({"curadoria_pendente": curadoria}),
                },
            )
    em_dia = _enviar(cliente, MODELO).json()["atualizacao"]
    assert em_dia["coleta_atrasada"] is False
    assert em_dia["curadoria_pendente"] == 1
    assert em_dia["ultima_coleta"] is not None

    with base.begin() as c:  # NTs falhando há 3 dias: a última bem-sucedida ficou velha
        c.execute(
            text("""UPDATE ingestao_log SET finalizado_em = now() - interval '3 days',
                    iniciado_em = now() - interval '3 days' WHERE fonte = 'coletor:nts'""")
        )
        c.execute(
            text("""INSERT INTO ingestao_log (origem, fonte, finalizado_em, status)
                    VALUES ('agendada', 'coletor:nts', now(), 'falha')""")
        )
    atrasada = _enviar(cliente, MODELO).json()["atualizacao"]
    assert atrasada["coleta_atrasada"] is True
    assert atrasada["curadoria_pendente"] == 0  # o ciclo mais recente das NTs não trouxe curadoria

    with base.begin() as c:
        c.execute(text("TRUNCATE ingestao_log RESTART IDENTITY"))


@pytest.mark.integracao
def test_documento_de_2027_registra_cbs_nao_conferida(cliente: TestClient) -> None:
    em_2027 = MODELO.replace(b"2026-11-20T10:00:00-03:00", b"2027-02-10T10:00:00-03:00").replace(
        b"<pCBS>0.9000</pCBS>", b"<pCBS>8.8000</pCBS>"
    )
    r = _enviar(cliente, em_2027, data="2027-02-10").json()
    assert not [a for a in r["achados"] if a["codigo"] == "UB56-10"]
    assert "UB56-10" in r["limites"][0]
