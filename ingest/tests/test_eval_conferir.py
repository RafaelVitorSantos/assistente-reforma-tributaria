"""Resolvedor das fontes do eval (formato em eval/README.md)."""

import pytest
from app.busca.dispositivo import chave_da_fonte


@pytest.mark.parametrize(
    ("dispositivo", "chave"),
    [
        ("art. 346", "art346"),
        ("art. 544 III", "art544.inc3"),
        ("art. 1º § 1º II", "art1.par1.inc2"),
        ("art. 3º § 2º I a", "art3.par2.inc1.ala"),
        ("art. 81-A § 1º", "art81-a.par1"),
        ("art. 2º parágrafo único", "art2.parunico"),
        ("art. 2º (ADCT art. 126) I b", "art2.cit.art126.inc1.alb"),
        ("regra UB12-10", "regra:UB12-10"),
        ("(mod 55) regra UB12-10", "regra:UB12-10"),
        ("seção 4.2", "secao:4.2"),
        ("Anexo XIV", "anexo14"),
        ("cronograma", "cronograma"),
        ("cClassTrib 000001", "cclasstrib:000001"),
        ("CST 410", "cst:410"),
    ],
)
def test_chave_da_fonte(dispositivo: str, chave: str) -> None:
    assert chave_da_fonte(dispositivo) == chave
