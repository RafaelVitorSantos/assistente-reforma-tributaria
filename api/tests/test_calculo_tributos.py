"""Etapa 2: calculadora de IBS/CBS (Decimal, fórmulas da NT 2025.002, alíquotas da tabela)."""

from datetime import date
from decimal import Decimal

import pytest

from app.analise.regras import Aliquota
from app.calculo.tributos import EntradaCalculo, ErroCalculo, calcular

D = Decimal
# dados de teste no formato de aliquota_tributo (não são dados de contribuinte)
TABELA = [
    Aliquota("IBS_UF", "producao", date(2025, 1, 1), date(2027, 1, 1), D("0.1"), "NT v1.61"),
    Aliquota("IBS_MUN", "producao", date(2025, 1, 1), date(2027, 1, 1), D("0"), "NT v1.61"),
    Aliquota("CBS", "producao", date(2025, 1, 1), date(2027, 1, 1), D("0.9"), "NT v1.61"),
    Aliquota("IBS_UF", "producao", date(2027, 1, 1), date(2029, 1, 1), D("0.05"), "NT v1.61"),
    Aliquota("IBS_MUN", "producao", date(2027, 1, 1), date(2029, 1, 1), D("0.05"), "NT v1.61"),
    Aliquota("IBS_UF", "homologacao", date(2026, 1, 1), date(2027, 1, 1), D("0.05"), "NT v1.61"),
]


def test_caso_basico_de_2026_bate_com_o_xml_modelo() -> None:
    r = calcular(EntradaCalculo(D("1000.00"), date(2026, 11, 20)), TABELA)
    t = r["tributos"]
    assert (t["IBS_UF"]["valor"], t["IBS_MUN"]["valor"], t["CBS"]["valor"]) == (
        "1.00",
        "0.00",
        "9.00",
    )
    assert r["vIBS"]["valor"] == "1.00"
    assert r["regras"] == ["UB18-10", "UB35-10", "UB37-10", "UB54-10", "UB54a-10", "UB56-10",
                           "UB67-10"]  # fmt: skip
    assert "(UB67-10)" in t["CBS"]["passos"][-1]
    assert r["fonte_das_formulas"] == "NT 2025.002 v1.61"


def test_reducao_de_aliquota_compra_governamental_e_reducao_de_base() -> None:
    # exemplo da própria regra UB28-10: A = 10%, R = 40%, RG = 5% -> E = 10 × 0,6 × 0,95 = 5,7
    tabela = [Aliquota("CBS", "producao", date(2026, 1, 1), None, D("10"))]
    e = EntradaCalculo(
        D("200.00"),
        date(2026, 5, 1),
        reducao_aliquota={"CBS": D("40")},
        redutor_compra_governamental=D("5"),
        reducao_base_cbs=D("100.00"),
    )
    cbs = calcular(e, tabela)["tributos"]["CBS"]
    assert cbs["aliquota_aplicada"] == "5.7000"
    assert cbs["valor"] == "5.70"  # (200 − 100) × 5,7%
    assert "UB66-10" in cbs["passos"][1]


def test_diferimento_devolucao_e_credito_presumido() -> None:
    e = EntradaCalculo(
        D("1000.00"),
        date(2026, 3, 1),
        diferimento={"IBS_UF": D("0.40")},
        devolucao_tributos={"CBS": D("1.00")},
        credito_presumido_deduzido=D("0.10"),
    )
    r = calcular(e, TABELA)
    assert r["tributos"]["IBS_UF"]["valor"] == "0.60"
    assert r["tributos"]["CBS"]["valor"] == "8.00"
    assert r["vIBS"]["valor"] == "0.50"


def test_tributacao_regular_zera_a_aliquota() -> None:
    r = calcular(EntradaCalculo(D("1000"), date(2026, 3, 1), tributacao_regular=True), TABELA)
    assert {t["valor"] for t in r["tributos"].values()} == {"0.00"}
    assert "exceção 1" in r["tributos"]["CBS"]["passos"][0]


def test_sem_aliquota_aprovada_nao_calcula_nem_inventa() -> None:
    r = calcular(EntradaCalculo(D("1000"), date(2027, 3, 1)), TABELA)
    assert r["tributos"]["CBS"] == {
        "calculado": False,
        "motivo": "a tabela de alíquotas aprovadas não tem valor para essa data de emissão",
    }
    assert r["tributos"]["IBS_UF"]["valor"] == "0.50"  # 0,05% em 2027
    nada = calcular(EntradaCalculo(D("1000"), date(2030, 1, 1)), TABELA)
    assert not any(t["calculado"] for t in nada["tributos"].values()) and "vIBS" not in nada


def test_homologacao_informa_o_valor_aceito_a_mais() -> None:
    r = calcular(EntradaCalculo(D("1000"), date(2026, 3, 1), ambiente="homologacao"), TABELA)
    assert r["tributos"]["IBS_UF"]["valor"] == "1.00"  # o cálculo usa a de produção
    assert r["tributos"]["IBS_UF"]["homologacao_aceita_tambem"] == ["0.05"]


def test_arredondamento_meio_para_cima_em_decimal() -> None:
    # 0,9% de 0,50 = 0,0045 -> 0,00; de 0,55 = 0,00495 -> 0,00; de 0,56 = 0,00504 -> 0,01
    def cbs(base: str) -> str:
        return calcular(EntradaCalculo(D(base), date(2026, 1, 2)), TABELA)["tributos"]["CBS"][
            "valor"
        ]

    assert (cbs("0.50"), cbs("0.56"), cbs("50.00"), cbs("0.05")) == ("0.00", "0.01", "0.45", "0.00")
    # 1/3 de centavo não acumula erro binário: 333,33 × 0,9% = 2,99997 -> 3,00
    assert cbs("333.33") == "3.00"


def test_conflito_de_aliquotas_aprovadas_nao_escolhe() -> None:
    duplicada = [*TABELA, Aliquota("CBS", "producao", date(2026, 1, 1), None, D("1"))]
    r = calcular(EntradaCalculo(D("1000"), date(2026, 3, 1)), duplicada)
    assert r["tributos"]["CBS"]["calculado"] is False
    assert "mais de uma" in r["tributos"]["CBS"]["motivo"]


@pytest.mark.parametrize(
    "entrada",
    [
        EntradaCalculo(D("-1"), date(2026, 1, 1)),
        EntradaCalculo(D("1"), date(2026, 1, 1), ambiente="teste"),
        EntradaCalculo(D("1"), date(2026, 1, 1), reducao_aliquota={"ICMS": D("1")}),
        EntradaCalculo(D("1"), date(2026, 1, 1), reducao_aliquota={"CBS": D("101")}),
        EntradaCalculo(D("1"), date(2026, 1, 1), redutor_compra_governamental=D("-1")),
    ],
)
def test_entrada_invalida(entrada: EntradaCalculo) -> None:
    with pytest.raises(ErroCalculo):
        calcular(entrada, TABELA)
