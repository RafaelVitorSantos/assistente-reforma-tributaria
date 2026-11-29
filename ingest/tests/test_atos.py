"""Atos Conjuntos RFB/CGIBS 4 e 7/2026: parser, compilação por dispositivo e camada legal."""

from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import Engine, text

from chatrt_ingest.atos.pipeline_atos import AC4, AC7, compilar, ingerir_atos, obrigatoriedade_em
from chatrt_ingest.parsers.ato_pdf import AtoParseado, parse_ato, texto_pdf

FIXTURES = Path(__file__).parent / "fixtures"
PDF4 = (FIXTURES / "ato_conjunto_rfb_cgibs_4_2026.pdf").read_bytes()
PDF7 = (FIXTURES / "ato_conjunto_rfb_cgibs_7_2026.pdf").read_bytes()


@pytest.fixture(scope="module")
def ac4() -> AtoParseado:
    return parse_ato(texto_pdf(PDF4))


@pytest.fixture(scope="module")
def ac7() -> AtoParseado:
    return parse_ato(texto_pdf(PDF7))


def test_estrutura_do_ato_4(ac4: AtoParseado) -> None:
    d = {x.chave: x for x in ac4.dispositivos}
    assert (ac4.orgao, ac4.numero) == ("RFB/CGIBS", "4")
    assert (
        d["art1.inc1"].texto == "I - Nota Fiscal Eletrônica - NF-e, modelo 55: 3 de agosto de 2026;"
    )
    assert d["art1.inc3.alh"].caminho == "art. 1º > inciso III > alínea h"
    assert d["art1.inc17.alb.item3"].texto.startswith("3. D-1121")
    # parágrafo com texto em várias linhas
    assert d["art1.par4"].texto.endswith("iniciar-se-á em 1º de dezembro de 2026.")
    assert [x for x in d if x.startswith("art") and x.count(".") == 0] == ["art1", "art2", "art3"]


def test_nova_redacao_do_ato_7_usa_chaves_do_ato_4(ac7: AtoParseado) -> None:
    nova = {x.chave: x for x in ac7.nova_redacao}
    # linhas só de pontos (caput do art. 1º, inciso III, alínea "d") não substituem nada
    assert "art1" not in nova and "art1.inc3" not in nova and "art1.inc3.ald" not in nova
    assert nova["art1.par1.inc2"].texto == (
        "II - 1º de março de 2027, em relação às demais hipóteses previstas no caput."
    )
    assert nova["art1.par1.inc1"].caminho == "art. 1º > § 1º > inciso I"
    # o bloco citado não vira dispositivo do próprio ato 7
    assert [x.chave for x in ac7.dispositivos] == ["art1", "art2", "art3"]


def test_compilacao_versiona_por_dispositivo(ac4: AtoParseado, ac7: AtoParseado) -> None:
    comp = {(t.d.chave, t.inicio): t for t in compilar(ac4, AC4, ac7, AC7)}
    antigo = comp[("art1.par1", AC4.publicacao)]
    assert antigo.fim == AC7.publicacao and "1º de janeiro de 2027" in antigo.d.texto
    assert comp[("art1.par1", AC7.publicacao)].fim is None
    assert comp[("art1.inc1", AC4.publicacao)].fim is None  # NF-e: não alterado
    assert comp[("art1.inc17.alb.item3", AC4.publicacao)].fim == AC7.publicacao  # revogado
    assert ("art1.inc17.alb.item3", AC7.publicacao) not in comp


@pytest.mark.integracao
def test_obrigatoriedade_muda_com_a_data_de_referencia(banco_limpo: Engine) -> None:
    conteudos = {AC4.sigla: PDF4, AC7.sigla: PDF7}
    r = ingerir_atos(banco_limpo, conteudos)
    # inc I e II; § 1º antigo e novo; §§ 2º e 4º; Simples (2 redações) x §§ 2º/4º x CRT 1, 2, 4
    assert r.obrigatoriedades == 2 + 6 + 6 + 1 + 1 + 2 * 2 * 3
    assert ingerir_atos(banco_limpo, conteudos).pulado  # idempotente
    with banco_limpo.connect() as c:
        # Simples (CRT 1), NF-e: 01/01/2027 pela redação original; 01/03/2027 depois do AC 7
        antes = obrigatoriedade_em(c, date(2026, 11, 1), 55, 1)
        depois = obrigatoriedade_em(c, date(2026, 11, 28), 55, 1)
        assert [x["obrigatoria_desde"] for x in antes] == [date(2027, 1, 1)]
        assert [x["obrigatoria_desde"] for x in depois] == [date(2027, 3, 1)]
        assert depois[0]["caminho_hierarquico"].endswith("§ 1º > inciso II")
        # MEI e CRT 2 seguem o Simples
        assert obrigatoriedade_em(c, date(2026, 11, 28), 65, 4)[0]["obrigatoria_desde"] == date(
            2027, 3, 1
        )
        # Regime Normal: 03/08/2026; monofásica (NF-e) 01/01/2027;
        # não contribuinte do ICMS: 01/12/2026
        assert obrigatoriedade_em(c, date(2026, 11, 28), 65, 3)[0]["obrigatoria_desde"] == date(
            2026, 8, 3
        )
        mono = obrigatoriedade_em(c, date(2026, 11, 28), 55, 3, "monofasica")
        assert mono[0]["obrigatoria_desde"] == date(2027, 1, 1)
        nci = obrigatoriedade_em(c, date(2026, 11, 28), 55, 3, "nao_contribuinte_icms")
        assert nci[0]["obrigatoria_desde"] == date(2026, 12, 1)
        # Simples + monofásica: até 12/11/2026 os dois dispositivos dão 01/01/2027 (definida);
        # depois do AC 7, § 1º, II (01/03/2027) x § 2º (01/01/2027): incerta, sem escolher
        antes_m = obrigatoriedade_em(c, date(2026, 11, 1), 55, 1, "monofasica")
        assert [(x["situacao"], x["obrigatoria_desde"]) for x in antes_m] == [
            ("definida", date(2027, 1, 1))
        ]
        depois_m = obrigatoriedade_em(c, date(2026, 11, 28), 55, 4, "monofasica")
        assert [(x["situacao"], x["obrigatoria_desde"]) for x in depois_m] == [("incerta", None)]
        cand = {x["inicio"]: x["dispositivo"] for x in depois_m[0]["metadados"]["candidatas"]}
        assert cand == {
            "2027-03-01": "Ato Conjunto RFB/CGIBS 7/2026, art. 1º, § 1º, II",
            "2027-01-01": "Ato Conjunto RFB/CGIBS 4/2026, art. 1º, § 2º",
        }
        assert depois_m[0]["metadados"]["mais_cedo"] == "2027-01-01"
        # Simples não contribuinte do ICMS: incerta nas duas redações (§ 4º dá 01/12/2026)
        for d in (date(2026, 11, 1), date(2026, 11, 28)):
            nci_s = obrigatoriedade_em(c, d, 55, 2, "nao_contribuinte_icms")
            assert nci_s[0]["situacao"] == "incerta"
            assert nci_s[0]["metadados"]["mais_cedo"] == "2026-12-01"
        # a nova redação aponta para a anterior e para o ato alterador
        r7 = c.execute(
            text("""SELECT t.versao_anterior_id IS NOT NULL AS tem_ant, d.identificador
            FROM trecho t JOIN documento_fonte d ON d.id = t.alterado_por_id
            WHERE t.chave_dispositivo = 'art1.par1' AND t.vigencia_inicio = DATE '2026-11-13'""")
        ).one()
        assert r7.tem_ant and r7.identificador == AC7.sigla
