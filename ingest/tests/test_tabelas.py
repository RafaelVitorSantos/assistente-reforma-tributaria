"""Tabelas do IT 2025.002 (CST, cClassTrib, cCredPres) a partir da SVRS, com checagem de data."""

from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import Engine, text

from chatrt_ingest.fontes.portal_nfe import ItemPortal
from chatrt_ingest.parsers.svrs import (
    classificacao_tributaria,
    credito_presumido,
    publicacao_mais_recente,
)
from chatrt_ingest.tabelas.pipeline_tabelas import ChecagemDeData, consultar, ingerir_tabelas

FIXTURES = Path(__file__).parent / "fixtures"
CLASSIFICACAO = (FIXTURES / "svrs_classificacao_recorte.html").read_text(encoding="utf-8")
CREDITO = (FIXTURES / "svrs_credito_presumido.html").read_text(encoding="utf-8")
PDF = (FIXTURES / "it2025002_v171_recorte.pdf").read_bytes()


def _item(pub: date) -> ItemPortal:
    return ItemPortal(
        "2025.002", "1.71", pub, "https://portal/it", True, "Informe Técnico 2025.002"
    )


def test_classificacao_tributaria_do_json_embutido() -> None:
    csts, classes = classificacao_tributaria(CLASSIFICACAO)
    assert [c.codigo for c in csts] == ["000", "010", "011"]
    c = next(x for x in classes if x.codigo == "000001")
    assert (c.cst, c.inicio) == ("000", date(2025, 5, 5))
    assert c.url_legislacao and c.url_legislacao.endswith("lcp214.htm#art4")
    assert publicacao_mais_recente(csts, classes) == date(2026, 6, 22)


def test_credito_presumido_vigencia_por_tributo() -> None:
    cp = {x.codigo: x for x in credito_presumido(CREDITO)}
    assert len(cp) == 13
    assert cp["1"].vigencias["IBS"] == (date(2027, 1, 1), None)
    assert cp["3"].vigencias["IBS"][0] == date(2029, 1, 1)  # IBS e CBS com datas diferentes
    assert cp["3"].vigencias["CBS"][0] == date(2027, 1, 1)
    assert cp["5"].aplicavel == {"IBS": False, "CBS": True}
    assert cp["8"].vigencias["IBS"] == (None, None)  # "Início Vigência: Não informado"
    assert cp["1"].indicadores["Apropria Evento"] is True


@pytest.mark.integracao
def test_ingestao_e_consulta(banco_limpo: Engine) -> None:
    r = ingerir_tabelas(banco_limpo, _item(date(2026, 6, 22)), PDF, CLASSIFICACAO, CREDITO)
    assert (r.cst, r.cclasstrib, r.ccredpres) == (3, 8, 13)
    assert ingerir_tabelas(
        banco_limpo, _item(date(2026, 6, 22)), PDF, CLASSIFICACAO, CREDITO
    ).pulado
    with banco_limpo.connect() as c:
        linha = consultar(c, "cClassTrib", "000001", date(2026, 11, 28))
        assert linha and linha[0]["descricao"].startswith("Situações tributadas integralmente")
        assert linha[0]["trecho_id"]
        # cCredPres 3: IBS só a partir de 2029, CBS a partir de 2027
        em_2027 = consultar(c, "ccredpres", "3", date(2027, 6, 1))
        assert [x["tributo"] for x in em_2027] == ["CBS"]
        # cCredPres 8 (IBS sem início informado): volta como incerta
        assert [x["situacao"] for x in consultar(c, "ccredpres", "8", date(2027, 6, 1))] == [
            "incerta"
        ]
        trecho = c.execute(
            text("""SELECT t.texto FROM trecho t WHERE t.chave_dispositivo = 'cclasstrib:000001'""")
        ).scalar_one()
        assert "CST 000" in trecho and "lcp214.htm#art4" in trecho


@pytest.mark.integracao
def test_checagem_de_data_para_a_ingestao(banco_limpo: Engine) -> None:
    with pytest.raises(ChecagemDeData):
        ingerir_tabelas(banco_limpo, _item(date(2026, 10, 30)), PDF, CLASSIFICACAO, CREDITO)
    with banco_limpo.connect() as c:
        log = c.execute(
            text("SELECT status, mensagem FROM ingestao_log ORDER BY id DESC LIMIT 1")
        ).one()
        assert log.status == "falha" and "checagem de data" in log.mensagem
        assert c.execute(text("SELECT count(*) FROM tabela_codigo")).scalar() == 0


def test_reingestao_arquiva_versao_citada_pelo_chat(banco_limpo: Engine) -> None:
    ingerir_tabelas(banco_limpo, _item(date(2026, 6, 22)), PDF, CLASSIFICACAO, CREDITO)
    with banco_limpo.begin() as c:
        trecho = c.execute(text("SELECT id FROM trecho LIMIT 1")).scalar_one()
        conversa = c.execute(text("INSERT INTO conversa DEFAULT VALUES RETURNING id")).scalar_one()
        msg = c.execute(
            text("""INSERT INTO mensagem (conversa_id, papel, conteudo, data_referencia)
                    VALUES (:c, 'assistant', 'x', '2026-12-04') RETURNING id"""),
            {"c": conversa},
        ).scalar_one()
        c.execute(
            text(
                "INSERT INTO citacao (mensagem_id, marcador, trecho_id, valida)"
                " VALUES (:m, 'fonte:1', :t, true)"
            ),
            {"m": msg, "t": trecho},
        )
    # conteúdo novo na mesma versão do IT: a versão citada é arquivada, não apagada
    r = ingerir_tabelas(
        banco_limpo, _item(date(2026, 6, 22)), PDF + b"%novo", CLASSIFICACAO, CREDITO
    )
    assert not r.pulado
    with banco_limpo.connect() as c:
        docs = c.execute(
            text(
                "SELECT versao, status FROM documento_fonte"
                " WHERE identificador = 'IT 2025.002' ORDER BY id"
            )
        ).all()
        assert docs[0].versao.startswith("1.71~") and docs[0].status == "substituido"
        assert (docs[1].versao, docs[1].status) == ("1.71", "ativo")
        assert (
            c.execute(
                text("SELECT count(*) FROM citacao WHERE trecho_id = :t"), {"t": trecho}
            ).scalar_one()
            == 1
        )
        # a busca só vê a versão ativa: nenhum código da versão arquivada
        assert (
            c.execute(
                text("""SELECT count(*) FROM tabela_codigo tc
                    JOIN documento_fonte d ON d.id = tc.documento_id
                    WHERE d.status = 'substituido'""")
            ).scalar_one()
            == 0
        )


def test_hash_ignora_ruido_do_html(banco_limpo: Engine) -> None:
    ingerir_tabelas(banco_limpo, _item(date(2026, 6, 22)), PDF, CLASSIFICACAO, CREDITO)
    ruido = CLASSIFICACAO.replace("</body>", "<!-- token 9f3a1c --></body>")
    assert ruido != CLASSIFICACAO
    assert ingerir_tabelas(banco_limpo, _item(date(2026, 6, 22)), PDF, ruido, CREDITO).pulado
