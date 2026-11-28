"""Motor de vigência (sem banco): datas das redações atual/anterior e revogações."""

import itertools
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from chatrt_ingest.parsers import Anotacao, Dispositivo, parse_planalto
from chatrt_ingest.vigencia.motor import Efeito, Plano, TrechoPlanejado, ancora_para_chave, planejar
from chatrt_ingest.vigencia.regras import Regra, RegrasNorma
from chatrt_ingest.vigencia.seletores import Seletor

FIXTURES = Path(__file__).parent / "fixtures"
LC227 = date(2026, 1, 14)


def _regras(extra: list[Regra] | None = None) -> RegrasNorma:
    padrao = Regra(
        "art544.inc6", [Seletor("*", "tudo")], "demais", inicio=date(2026, 1, 1), padrao=True
    )
    return RegrasNorma(
        "LC 214/2025", "art544", [*(extra or []), padrao], date(2025, 1, 16), date(2025, 1, 16)
    )


def _efeito(sigla: str, href: str | None) -> Efeito:
    if sigla == "LC 227/2026":
        return Efeito(LC227, False, "regra:art182.inc3")
    return Efeito(None, True, "desconhecida")


def _plano(regras: RegrasNorma | None = None) -> Plano:
    norma = parse_planalto((FIXTURES / "lc214_recorte.html").read_bytes())
    return planejar(norma, "LC 214/2025", regras or _regras(), _efeito)


def _de(plano: Plano, chave: str) -> list[TrechoPlanejado]:
    return sorted((t for t in plano.trechos if t.chave == chave), key=lambda t: t.vigencia_inicio)


def test_redacao_dada_gera_anterior_e_atual_sem_sobreposicao() -> None:
    anterior, atual = _de(_plano(), "art4.par4")
    assert (anterior.redacao, anterior.vigencia_inicio, anterior.vigencia_fim) == (
        "anterior",
        date(2026, 1, 1),
        LC227,
    )
    assert "§ 4º do art. 57" in anterior.texto
    assert (atual.redacao, atual.vigencia_inicio, atual.vigencia_fim) == ("atual", LC227, None)
    assert atual.alterado_por == "LC 227/2026"
    assert atual.metadados["fonte_vigencia"].startswith("alteracao:LC 227/2026")


def test_dispositivo_incluido_comeca_no_efeito_da_alteradora() -> None:
    (t,) = _de(_plano(), "art81-a")
    assert t.vigencia_inicio == LC227 and t.alterado_por == "LC 227/2026"


def test_dispositivo_original_segue_a_regra_da_propria_norma() -> None:
    (t,) = _de(_plano(), "art346")
    assert (t.vigencia_inicio, t.vigencia_fim) == (date(2026, 1, 1), None)
    assert t.metadados["fonte_vigencia"] == "regra:art544.inc6"
    assert t.metadados["vigencia_incerta"] is False
    assert t.metadados["vigencia_formal_inicio"] == "2025-01-16"


def test_revogado_vale_ate_o_efeito_da_revogacao() -> None:
    (t,) = _de(_plano(), "art33.par5")
    assert (t.redacao, t.vigencia_inicio, t.vigencia_fim) == ("anterior", date(2026, 1, 1), LC227)
    assert t.metadados["revogado_por"] == "LC 227/2026"


def test_filho_riscado_herda_o_fim_do_ancestral_reescrito() -> None:
    # incisos do § 4º antigo do art. 33: riscados, sem anotação própria; o § 4º foi reescrito
    # pela LC 227 sem incisos => os incisos antigos acabam junto com a redação antiga do § 4º
    (t,) = _de(_plano(), "art33.par4.inc1")
    assert (t.redacao, t.vigencia_inicio, t.vigencia_fim) == ("anterior", date(2026, 1, 1), LC227)
    assert t.metadados["fim_herdado_de"] == "art33.par4"


def _sem_efeito(sigla: str, href: str | None) -> Efeito:
    return Efeito(None, True, "desconhecida")


def test_revogado_sem_data_de_fim_fica_fora_da_busca_padrao() -> None:
    # decisão do especialista: grava com vigencia_incerta, fora da busca (explorador/histórico)
    norma = parse_planalto((FIXTURES / "lc214_recorte.html").read_bytes())
    plano = planejar(norma, "LC 214/2025", _regras(), _sem_efeito)
    (t,) = _de(plano, "art33.par5")
    assert t.busca_padrao is False
    assert t.vigencia_fim is None and t.metadados["fim_desconhecido"] is True
    assert t.metadados["vigencia_incerta"] is True
    assert any("art33.par5" in a and "fora da busca padrão" in a for a in plano.avisos)


def test_clausula_alterada_sucessao_literal_so_para_quem_mudou_de_inciso() -> None:
    norma = parse_planalto((FIXTURES / "lc214_recorte.html").read_bytes())
    # simula a LC 227 reescrevendo o art. 544, III: antes só o art. 33; agora arts. 4º e 33
    inciso = Dispositivo(
        "art544.inc3",
        "art. 544 > inciso III",
        "inciso",
        9999,
        "inciso III",
        "III - a partir de 1º de janeiro de 2027, em relação aos arts. 4º e 33;",
        anotacoes=[Anotacao("redacao_dada", "(Redação dada…)", "LC 227/2026", "Lcp227.htm#art174")],
        redacoes_anteriores=["III - a partir de 1º de janeiro de 2027, em relação aos arts. 33;"],
    )
    norma = replace(norma, dispositivos=[*norma.dispositivos, inciso])
    regra = Regra(
        "art544.inc3",
        [Seletor("art4"), Seletor("art33")],
        "2027",
        inicio=date(2027, 1, 1),
        validado=True,
    )
    plano = planejar(norma, "LC 214/2025", _regras([regra]), _efeito)

    # art. 4º (incluído na lista): 01/01–14/01/2026 pela redação original + desde 2027 pela atual
    p1, p2 = _de(plano, "art4.par1")
    assert (p1.vigencia_inicio, p1.vigencia_fim) == (date(2026, 1, 1), LC227)
    assert (p2.vigencia_inicio, p2.vigencia_fim) == (date(2027, 1, 1), None)
    for t in (p1, p2):
        assert t.metadados["vigencia_incerta"] is True
        assert (
            t.metadados["vigencia_nota"] == "sucessão literal das normas; revisar com especialista"
        )
    assert (p1.metadados["periodo"], p2.metadados["periodo"]) == ("1/2", "2/2")

    # art. 33 (já estava na lista): data normal, sem incerteza
    t33 = _de(plano, "art33.par1")
    assert len(t33) == 1 and t33[0].vigencia_inicio == date(2027, 1, 1)
    assert t33[0].metadados["vigencia_incerta"] is False

    (outro,) = _de(plano, "art346")  # regra não afetada
    assert outro.metadados["vigencia_incerta"] is False
    assert any("sucessão literal" in a for a in plano.avisos)


def test_alteracao_antes_de_produzir_efeitos_nao_gera_trecho_anterior() -> None:
    regra_2027 = Regra("art544.inc3", [Seletor("art4")], "2027", inicio=date(2027, 1, 1))
    plano = _plano(_regras([regra_2027]))
    (atual,) = _de(plano, "art4.par4")  # a redação original nunca produziu efeitos
    assert atual.vigencia_inicio == date(2027, 1, 1)
    assert "§ 4º do art. 57" in atual.metadados["redacoes_sem_efeitos"][0]


def test_sem_regras_vigencia_provisoria_e_incerta() -> None:
    norma = parse_planalto((FIXTURES / "lc214_recorte.html").read_bytes())
    plano = planejar(norma, "LC 214/2025", None, _efeito)
    (t,) = _de(plano, "art346")
    assert t.vigencia_inicio == date(2025, 1, 16)  # publicação no DOU
    assert t.metadados["vigencia_incerta"] is True
    assert t.metadados["fonte_vigencia"] == "provisoria:publicacao"


def test_efeito_desconhecido_marca_incerta() -> None:
    norma = parse_planalto((FIXTURES / "lc214_recorte.html").read_bytes())
    plano = planejar(
        norma, "LC 214/2025", _regras(), lambda s, h: Efeito(None, True, "desconhecida")
    )
    atual = _de(plano, "art4.par4")[-1]
    assert atual.metadados["vigencia_incerta"] is True


def test_intervalos_nunca_se_sobrepoem_por_chave() -> None:
    por_chave: dict[str, list[TrechoPlanejado]] = {}
    for t in _plano().trechos:
        por_chave.setdefault(t.chave, []).append(t)
    for chave, ts in por_chave.items():
        ts.sort(key=lambda t: t.vigencia_inicio)
        for a, b in itertools.pairwise(ts):
            assert a.vigencia_fim is not None and a.vigencia_fim <= b.vigencia_inicio, chave


@pytest.mark.parametrize(
    ("href", "chave"),
    [("Lcp227.htm#art174", "art174"), ("#art4§4", "art4.par4"), ("Lcp227.htm", None), (None, None)],
)
def test_ancora_para_chave(href: str | None, chave: str | None) -> None:
    assert ancora_para_chave(href) == chave
