"""Curadoria automática (ADR 0026): duas leituras independentes + conferência no texto oficial."""

from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from datetime import date
from typing import Any

import pytest
from app.admin.rotas import router as rotas_admin
from app.db import criar_engine, criar_sessionmaker
from app.llm.base import Evento, Ferramenta, Fim, Mensagem, executar_ferramenta
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from test_avisos import PAGINA, _nt, _regra

from chatrt_ingest import coletor, curadoria
from chatrt_ingest.avisos.parser import parse_avisos
from chatrt_ingest.avisos.pipeline import (
    aplicar_avisos,
    aplicar_efeitos_automaticos,
    identificador,
    ingerir_avisos,
)
from chatrt_ingest.nt.pipeline_nt import FonteNT, _linha_vigencia
from chatrt_ingest.nt.vigencia_nt import Vig

AVISO = parse_avisos(PAGINA)[0]  # 3022: NT 2026.008 v1.01 "postergadas de 16-nov PARA 14-DEZ"
CITACAO_AVISO = "datas de implantação em produção postergadas de 16-nov PARA 14-DEZ"


def _efeito(**k: Any) -> dict[str, Any]:
    base = {
        "nt": "NT 2026.008",
        "versao": "1.01",
        "efeito": "adia",
        "de": "16/11/2026",
        "para": "14/12/2026",
        "citacao": CITACAO_AVISO,
    }
    return base | k


def _aviso(*efeitos: dict[str, Any]) -> dict[str, Any]:
    return {"afeta_nfe": bool(efeitos), "efeitos": list(efeitos)}


class LLMFalso:
    """Responde chamando a ferramenta com a próxima leitura da fila (como o modelo faria)."""

    def __init__(self, *leituras: dict[str, Any]) -> None:
        self.leituras = list(leituras)
        self.conversas: list[Sequence[Mensagem]] = []

    @property
    def nome(self) -> str:
        return "falso"

    async def responder(
        self, system: str, historico: Sequence[Mensagem], ferramentas: Sequence[Ferramenta]
    ) -> AsyncIterator[Evento]:
        self.conversas.append(historico)
        _, erro = await executar_ferramenta(ferramentas[0], self.leituras.pop(0))
        assert not erro, "a leitura do teste não passa no schema"
        yield Fim("falso", "end_turn")


# ---------------------------------------------------------------- conferência (sem banco)


def test_citacao_ignora_quebra_de_linha_hifenizacao_e_aspas() -> None:
    texto = "A regra “UB12-10” passa a valer\npara documen-\ntos emitidos a partir de 2027."
    assert curadoria.citacao_no_texto('regra "UB12-10" passa a valer para documentos', texto)
    assert not curadoria.citacao_no_texto("regra UB12-10 vale para todos os documentos", texto)
    assert not curadoria.citacao_no_texto("regra", texto)  # curta demais para provar algo


def test_aviso_com_leituras_iguais_e_fatos_no_texto_e_aceito() -> None:
    v = curadoria.conferir_aviso(_aviso(_efeito()), _aviso(_efeito()), AVISO.texto)
    assert (v.veredito, v.motivo) == ("aceita", None)
    assert v.aplicado["efeitos"] == [
        {
            "nt": "NT 2026.008",
            "versao": "1.01",
            "efeito": "adia",
            "de": "16/11/2026",
            "para": "14/12/2026",
        }
    ]


def test_aviso_vira_incerto_quando_as_leituras_divergem_ou_inventam() -> None:
    divergente = curadoria.conferir_aviso(
        _aviso(_efeito()), _aviso(_efeito(para="21/12/2026")), AVISO.texto
    )
    assert divergente.veredito == "incerta"
    assert "divergem nos efeitos" in (divergente.motivo or "")
    assert "21/12/2026 não aparece" in (divergente.motivo or "")
    # nenhuma data muda: a versão citada fica em atenção
    assert divergente.aplicado["efeitos"] == [
        {"nt": "NT 2026.008", "versao": "1.01", "efeito": "incerto", "de": None, "para": None}
    ]
    inventada = _efeito(nt="NT 2026.006", citacao="NT 2026.006 adiada para dezembro")
    v = curadoria.conferir_aviso(_aviso(inventada), _aviso(inventada), AVISO.texto)
    assert v.veredito == "incerta"
    assert "a NT não aparece no aviso" in (v.motivo or "")
    assert "a citação não está no aviso" in (v.motivo or "")


def test_suspensao_concordante_fica_em_atencao() -> None:
    susp = _efeito(efeito="suspende", para=None)
    v = curadoria.conferir_aviso(_aviso(susp), _aviso(susp), AVISO.texto)
    assert v.veredito == "aceita"
    assert v.aplicado["efeitos"][0]["efeito"] == "incerto"  # a base não representa suspensão


TEXTO_NT = (
    "Nota Técnica 2026.011. Objetivo: alterar o grupo de IBS e CBS da NF-e e da NFC-e. "
    "Aplica-se exclusivamente aos contribuintes optantes pelo Simples Nacional (CRT 1). "
    "Histórico de alterações: v1.00 - Alteração das datas de implantação em produção."
)


def _nt_leitura(**k: Any) -> dict[str, Any]:
    base = {
        "escopo_reforma": True,
        "escopo_citacao": "alterar o grupo de IBS e CBS da NF-e e da NFC-e",
        "crts": [1],
        "crts_citacao": "exclusivamente aos contribuintes optantes pelo Simples Nacional",
        "datas_no_historico": True,
        "datas_citacao": "Alteração das datas de implantação em produção",
    }
    return base | k


def test_nt_aceita_fora_do_escopo_e_incerta() -> None:
    v = curadoria.conferir_nt(_nt_leitura(), _nt_leitura(), TEXTO_NT)
    assert v.veredito == "aceita"
    assert v.aplicado == {"escopo": "nfe", "crts": [1], "historico": True, "incerta": False}

    fora = _nt_leitura(escopo_reforma=False)
    assert curadoria.conferir_nt(fora, fora, TEXTO_NT).veredito == "fora_do_escopo"

    divergente = curadoria.conferir_nt(_nt_leitura(), _nt_leitura(crts=[1, 2]), TEXTO_NT)
    assert divergente.veredito == "incerta"
    # incerta: todos os regimes, com as regras em atenção
    assert divergente.aplicado["crts"] == [1, 2, 3, 4] and divergente.aplicado["incerta"]

    sem_texto = _nt_leitura(crts_citacao="somente para o regime normal")
    v = curadoria.conferir_nt(sem_texto, sem_texto, TEXTO_NT)
    assert v.veredito == "incerta" and "crts_citacao não está no texto" in (v.motivo or "")


def test_todos_os_crts_dispensam_citacao_de_regime() -> None:
    todos = _nt_leitura(crts=[1, 2, 3, 4], crts_citacao="")
    assert curadoria.conferir_nt(todos, todos, TEXTO_NT).veredito == "aceita"


def test_nt_incerta_grava_regras_em_atencao() -> None:
    vig = Vig("definida", "2027-01-05", "dia", "cronograma v1.00", None)
    certa = _linha_vigencia(FonteNT("2026.011", "nfe"), 1, 3, 55, vig, 9)
    assert (certa["s"], certa["vi"]) == ("definida", "2027-01-05")
    incerta = _linha_vigencia(FonteNT("2026.011", "nfe", incerta=True), 1, 3, 55, vig, 9)
    assert (incerta["s"], incerta["vi"], incerta["p"]) == ("incerta", None, None)
    assert "data lida: 2027-01-05" in incerta["n"]
    nao_aplicavel = _linha_vigencia(
        FonteNT("2026.011", "nfe", incerta=True), 1, 4, 55, Vig("nao_aplicavel"), 9
    )
    assert nao_aplicavel["s"] == "nao_aplicavel"


def test_duas_leituras_sao_conversas_separadas() -> None:
    llm = LLMFalso(_aviso(_efeito()), _aviso(_efeito(para="21/12/2026")))
    l1, l2 = curadoria.duas_leituras(llm, "curadoria_aviso.md", "aviso", curadoria.SCHEMA_AVISO)
    assert l1["efeitos"][0]["para"] == "14/12/2026" and l2["efeitos"][0]["para"] == "21/12/2026"
    # a segunda conversa não recebe nada da primeira
    assert [len(c) for c in llm.conversas] == [1, 1]
    assert llm.conversas[0] == llm.conversas[1]


def test_nt_nova_sem_credencial_fica_pendente(monkeypatch: pytest.MonkeyPatch) -> None:
    class Portal:
        def baixar_pdf(self, url: str) -> bytes:
            return b"%PDF"

    class Item:
        numero, versao, url = "2026.011", "1.00", "https://x"

    def sem_credencial(*a: Any, **k: Any) -> Any:
        raise curadoria.ErroLLM("sem credencial do Claude")

    monkeypatch.setattr(curadoria, "desfeita", lambda *a: False)
    monkeypatch.setattr(curadoria, "curar_nt", sem_credencial)
    pendente = coletor._curar_nt(None, Portal(), [Item()], "2026.011")  # type: ignore[arg-type]
    assert pendente and "curadoria automática indisponível: ErroLLM" in pendente

    monkeypatch.setattr(curadoria, "desfeita", lambda *a: True)
    assert "desfeita na tela" in (coletor._curar_nt(None, Portal(), [Item()], "2026.011") or "")  # type: ignore[arg-type]


# ---------------------------------------------------------------- com banco


@pytest.fixture
def base(banco_limpo: Engine) -> Engine:
    with banco_limpo.begin() as c:
        c.execute(text("TRUNCATE curadoria_automatica RESTART IDENTITY"))
        nt8 = _nt(c, "NT 2026.008", "1.01", "ativo", "a")
        _regra(
            c,
            nt8,
            "AA01-10",
            [
                (
                    3,
                    "definida",
                    "2026-11-16",
                    "histórico de versões v1.01, linha 'x'",
                    "nota original",
                )
            ],
        )
    return banco_limpo


def _linha(engine: Engine) -> Any:
    with engine.connect() as c:
        return c.execute(
            text("""SELECT situacao, vigencia_inicio, precisao, fonte, nota, aviso_efeito_id,
                    antes_do_aviso FROM regra_vigencia WHERE crt = 3""")
        ).one()


def _desfazer(engine: Engine, curadoria_id: int) -> Any:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> Any:
        eng = criar_engine(engine.url.render_as_string(hide_password=False))
        app.state.sessionmaker = criar_sessionmaker(eng)
        yield
        await eng.dispose()

    app = FastAPI(lifespan=lifespan)
    app.include_router(rotas_admin)
    with TestClient(app) as cliente:
        return cliente.post(f"/admin/curadoria/{curadoria_id}/desfazer")


@pytest.mark.integracao
def test_aviso_aceito_move_a_data_e_desfazer_restaura(base: Engine) -> None:
    r = ingerir_avisos(base, parse_avisos(PAGINA), efeitos={})
    assert [a.id for a in r.avisos_pendentes] == ["3022"]

    llm = LLMFalso(_aviso(_efeito()), _aviso(_efeito()))
    v = curadoria.curar_aviso(base, "3022", AVISO.data, AVISO.texto, llm=llm)  # type: ignore[arg-type]
    assert v.veredito == "aceita"
    assert aplicar_efeitos_automaticos(base, AVISO, v.aplicado["efeitos"]) == 1
    assert aplicar_avisos(base).linhas_regra == 1
    movida = _linha(base)
    assert (movida.situacao, movida.vigencia_inicio) == ("definida", date(2026, 12, 14))
    assert movida.antes_do_aviso["vigencia_inicio"] == "2026-11-16"

    # resolvido: a próxima ingestão não pede curadoria, e a sincronização do YAML não apaga o efeito
    de_novo = ingerir_avisos(base, parse_avisos(PAGINA), efeitos={})
    assert de_novo.pendentes_curadoria == [] and de_novo.avisos_pendentes == []
    with base.connect() as c:
        assert c.execute(text("SELECT origem FROM aviso_efeito")).scalar_one() == "automatica"
        assert (
            "adiada de 16/11/2026 para 14/12/2026"
            in c.execute(
                text("""SELECT t.contexto FROM trecho t
                        JOIN documento_fonte d ON d.id = t.documento_id
                        WHERE t.chave_dispositivo = 'aviso' AND d.identificador = :i"""),
                {"i": identificador("3022")},
            ).scalar_one()
        )

    item = curadoria.ativa(base, "aviso", "3022")
    assert item is not None
    resposta = _desfazer(base, item["id"])
    assert resposta.status_code == 200 and resposta.json()["alteradas"] == 1
    restaurada = _linha(base)
    assert (restaurada.situacao, restaurada.vigencia_inicio, restaurada.nota) == (
        "definida",
        date(2026, 11, 16),
        "nota original",
    )
    assert restaurada.aviso_efeito_id is None and restaurada.antes_do_aviso is None
    with base.connect() as c:
        assert c.execute(text("SELECT count(*) FROM aviso_efeito")).scalar_one() == 0
        doc = c.execute(
            text("SELECT vigencia_inicio FROM documento_fonte WHERE identificador = 'NT 2026.008'")
        ).scalar_one()
        assert doc == date(2026, 11, 16)
    # desfeito: volta para a curadoria manual e não é reaplicado sozinho
    assert curadoria.desfeita(base, "aviso", "3022")
    assert ingerir_avisos(base, parse_avisos(PAGINA), efeitos={}).pendentes_curadoria
    assert _desfazer(base, item["id"]).status_code == 404


@pytest.mark.integracao
def test_aviso_incerto_deixa_a_regra_em_atencao_e_o_yaml_prevalece(base: Engine) -> None:
    ingerir_avisos(base, parse_avisos(PAGINA), efeitos={})
    llm = LLMFalso(_aviso(_efeito()), _aviso(_efeito(para="21/12/2026")))
    v = curadoria.curar_aviso(base, "3022", AVISO.data, AVISO.texto, llm=llm)  # type: ignore[arg-type]
    assert v.veredito == "incerta"
    aplicar_efeitos_automaticos(base, AVISO, v.aplicado["efeitos"])
    aplicar_avisos(base)
    atencao = _linha(base)
    assert (atencao.situacao, atencao.vigencia_inicio) == ("incerta", None)
    assert "data anterior 16/11/2026" in atencao.nota

    # o mantenedor cura no YAML: o efeito manual substitui o automático
    from chatrt_ingest.avisos.pipeline import Efeito

    yaml = {"3022": [Efeito("NT 2026.008", "1.01", "adia", date(2026, 11, 16), date(2026, 12, 14))]}
    ingerir_avisos(base, parse_avisos(PAGINA), efeitos=yaml)
    with base.connect() as c:
        assert c.execute(text("SELECT efeito, origem FROM aviso_efeito")).one() == ("adia", "yaml")


@pytest.mark.integracao
def test_nt_curada_entra_nas_fontes_e_desfazer_revoga(base: Engine) -> None:
    from chatrt_ingest.__main__ import FONTES_NT, todas_fontes_nt

    v = curadoria.conferir_nt(_nt_leitura(), _nt_leitura(crts=[1, 2]), TEXTO_NT)
    v.aplicado["secoes"] = False
    item = curadoria.registrar(base, "nt", "2026.011", _nt_leitura(), _nt_leitura(crts=[1, 2]), v)
    fontes = todas_fontes_nt(base)
    assert list(fontes)[: len(FONTES_NT)] == list(FONTES_NT)  # as manuais vêm antes
    assert fontes["2026.011"] == FonteNT(
        "2026.011", "nfe", frozenset({1, 2, 3, 4}), historico=True, incerta=True
    )
    with base.begin() as c:
        _nt(c, "NT 2026.011", "1.00", "ativo", "c")
    assert _desfazer(base, item).json()["alteradas"] == 1
    with base.connect() as c:
        assert (
            c.execute(
                text("SELECT status FROM documento_fonte WHERE identificador = 'NT 2026.011'")
            ).scalar_one()
            == "revogado"
        )
    assert "2026.011" not in todas_fontes_nt(base)
