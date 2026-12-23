"""Etapa 2 com o banco: explicar rejeição pelo cStat e calcular com as alíquotas aprovadas."""

import asyncio
import json
from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from sqlalchemy import Engine, text

from app.config import Settings
from app.db import criar_engine, criar_sessionmaker
from app.ferramentas import ContextoFerramentas, criar_ferramentas
from app.llm.base import executar_ferramenta
from app.suporte.rejeicao import classificar_codigo
from tests.test_busca import EmbeddingFalso

XPATH = "/NFe/infNFe/det/imposto/IBSCBS/gIBSCBS/gIBSUF/pIBSUF"


def test_classificar_codigo() -> None:
    assert classificar_codigo("1026") == ("1026", None)
    assert classificar_codigo("Rejeição 1026: Alíquota do IBS da UF inválida [nItem: 999]") == (
        "1026",
        None,
    )
    assert classificar_codigo("UB18-10") == (None, "UB18-10")
    assert classificar_codigo("N12a-34") == (None, "N12a-34")
    assert classificar_codigo("abc") == (None, None)


@pytest.fixture
def nt_com_regras(banco_migrado: Engine) -> Iterator[Engine]:
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))
        doc = c.execute(
            text("""INSERT INTO documento_fonte (tipo, identificador, escopo, versao, orgao,
                url_oficial, data_publicacao, hash_conteudo, status)
                VALUES ('nt', 'NT 2025.002', 'nfe', '1.61', 'ENCAT', 'https://exemplo.invalid/nt',
                '2026-12-09', :h, 'ativo') RETURNING id"""),
            {"h": "d4" * 32},
        ).scalar_one()
        regras = {}
        for codigo, cstat, msg in [
            ("UB18-10", "1026", "Rejeição: Alíquota do IBS da UF inválida"),
            ("UB35-10", "1041", "Rejeição: Valor do IBS da UF difere do calculado"),
            ("UB54-10", "1042", "Rejeição: Valor do IBS Municipal difere do calculado"),
            ("UB67-10", "1069", "Rejeição: Valor da CBS difere do calculado"),
        ]:
            tid = c.execute(
                text("""INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico,
                    tipo_trecho, ordem, texto, vigencia_inicio)
                    VALUES (:d, :k, :k, 'regra_validacao', 1, :t, '2026-12-09') RETURNING id"""),
                {"d": doc, "k": f"regra:{codigo}", "t": f"Regra {codigo} (texto de teste). {msg}"},
            ).scalar_one()
            rid = c.execute(
                text("""INSERT INTO regra_validacao (nt_id, trecho_id, codigo, campo_xpath,
                    descricao, efeito, rejeicao_codigo, vigencia_inicio, precisao)
                    VALUES (:d, :t, :c, :x, :m, 'rejeicao', :s, '2026-01-05', 'dia')
                    RETURNING id"""),
                {"d": doc, "t": tid, "c": codigo, "x": XPATH, "m": msg, "s": cstat},
            ).scalar_one()
            c.execute(
                text("""INSERT INTO regra_vigencia (regra_validacao_id, crt, modelo, situacao,
                    vigencia_inicio, precisao, fonte) VALUES
                    (:r, 3, 55, 'definida', '2026-01-05', 'dia', 'observacao'),
                    (:r, 1, 55, 'implementacao_futura', NULL, NULL, 'padrao')"""),
                {"r": rid},
            )
            regras[codigo] = tid
        c.execute(
            text("""INSERT INTO nt_campo (documento_id, id_campo, campo, descricao, tipo,
                ocorrencia, tamanho, xpath) VALUES (:d, 'UB18', 'pIBSUF', 'Alíquota do IBS da UF',
                'N', '1-1', '3v2-4', :x)"""),
            {"d": doc, "x": XPATH},
        )
    yield banco_migrado
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))


def _ferramenta(base: Engine, nome: str, entrada: dict[str, Any]) -> tuple[dict, bool, set[int]]:
    async def rodar() -> tuple[dict, bool, set[int]]:
        eng = criar_engine(base.url.render_as_string(hide_password=False))
        ctx = ContextoFerramentas(
            criar_sessionmaker(eng), EmbeddingFalso(), Settings(), date(2026, 12, 23)
        )
        f = {x.nome: x for x in criar_ferramentas(ctx)}[nome]
        try:
            texto_, erro = await executar_ferramenta(f, entrada)
        finally:
            await eng.dispose()
        return json.loads(texto_), erro, ctx.recuperados

    return asyncio.run(rodar())


@pytest.mark.integracao
def test_explicar_rejeicao_pelo_cstat(nt_com_regras: Engine) -> None:
    r, erro, recuperados = _ferramenta(
        nt_com_regras, "explicar_rejeicao", {"codigo": "Rejeição 1026: Alíquota inválida"}
    )
    assert not erro
    (regra,) = r["regras"]
    assert (regra["codigo"], regra["cstat"], regra["nt"], regra["versao"]) == (
        "UB18-10",
        "1026",
        "NT 2025.002",
        "1.61",
    )
    assert regra["campo_do_leiaute"]["campo"] == "pIBSUF"
    assert regra["campo_do_leiaute"]["tamanho"] == "3v2-4"
    sit = {(s["crt"], s["modelo"]): s["situacao"] for s in regra["situacao_por_modelo_e_crt"]}
    assert sit == {(3, 55): "definida", (1, 55): "implementacao_futura"}
    assert regra["trecho_id"] in recuperados


@pytest.mark.integracao
def test_explicar_rejeicao_pela_regra_e_cstat_desconhecido(nt_com_regras: Engine) -> None:
    r, _, _ = _ferramenta(nt_com_regras, "explicar_rejeicao", {"codigo": "ub67-10"})
    assert [x["codigo"] for x in r["regras"]] == ["UB67-10"]
    nada, _, recuperados = _ferramenta(nt_com_regras, "explicar_rejeicao", {"codigo": "225"})
    assert nada["regras"] == [] and "encaminhe a uma pessoa" in nada["aviso"]
    assert recuperados == set()


@pytest.mark.integracao
def test_calcular_tributos_com_a_tabela_da_migration(nt_com_regras: Engine) -> None:
    r, erro, recuperados = _ferramenta(
        nt_com_regras,
        "calcular_tributos",
        {"base_calculo": "1000.00", "data_emissao": "2026-11-20"},
    )
    assert not erro, r
    t = r["tributos"]
    assert (t["IBS_UF"]["valor"], t["IBS_MUN"]["valor"], t["CBS"]["valor"]) == (
        "1.00",
        "0.00",
        "9.00",
    )
    citaveis = {x["codigo"]: x["id"] for x in r["regras_citaveis"]}
    assert {"UB18-10", "UB35-10", "UB67-10"} <= set(citaveis)
    assert set(citaveis.values()) <= recuperados
    # a linha de homologação da carga inicial aguarda aprovação: não vale
    hom, _, _ = _ferramenta(
        nt_com_regras,
        "calcular_tributos",
        {"base_calculo": "1000.00", "data_emissao": "2026-11-20", "ambiente": "homologacao"},
    )
    assert "homologacao_aceita_tambem" not in hom["tributos"]["IBS_UF"]


@pytest.mark.integracao
def test_calcular_tributos_entrada_invalida(nt_com_regras: Engine) -> None:
    r, erro, _ = _ferramenta(
        nt_com_regras, "calcular_tributos", {"base_calculo": "1000,00", "data_emissao": "2026-1-1"}
    )
    assert erro and r["erro"] == "entrada inválida"
    r, _, _ = _ferramenta(
        nt_com_regras,
        "calcular_tributos",
        {
            "base_calculo": "10.00",
            "data_emissao": "2026-01-01",
            "reducao_aliquota": {"CBS": "101"},
        },
    )
    assert "entrada inválida para o cálculo" in r["erro"]


@pytest.mark.integracao
def test_tabela_de_aliquotas_da_migration(banco_migrado: Engine) -> None:
    with banco_migrado.connect() as c:
        linhas = c.execute(
            text("""SELECT tributo, ambiente, status, aliquota::text, fonte_dispositivo
            FROM aliquota_tributo ORDER BY id""")
        ).all()
    aprovadas = [x for x in linhas if x.status == "aprovada"]
    assert len(aprovadas) == 5 and all(x.ambiente == "producao" for x in aprovadas)
    assert {x.status for x in linhas if x.ambiente == "homologacao"} == {"aguardando_aprovacao"}
    assert all(x.fonte_dispositivo.startswith("regra UB") for x in linhas)
