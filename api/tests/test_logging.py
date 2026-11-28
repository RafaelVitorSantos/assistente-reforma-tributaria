import logging

import pytest

from app.logging_config import FormatterMascarado, mascarar


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [
        ("emitente 12.345.678/0001-95 ok", "emitente [CNPJ] ok"),
        ("emitente 12345678000195 ok", "emitente [CNPJ] ok"),
        ("CNPJ alfanumérico 12.ABC.345/01DE-35", "CNPJ alfanumérico [CNPJ]"),
        ("<CNPJ>12ABC34501DE35</CNPJ>", "<CNPJ>[CNPJ]</CNPJ>"),
        ("cpf 123.456.789-09", "cpf [CPF]"),
        ("<CPF>12345678909</CPF>", "<CPF>[CPF]</CPF>"),
        ("chave 35250112345678000195550010000000011000000019", "chave [CHAVE]"),
    ],
)
def test_mascara_identificadores(entrada: str, esperado: str) -> None:
    assert mascarar(entrada) == esperado


@pytest.mark.parametrize(
    "texto",
    ["art. 138, § 2º", "NT 2025.002 versão 1.30", "cClassTrib 000001", "CST 410", "VC02-50"],
)
def test_nao_mascara_referencias_normativas(texto: str) -> None:
    assert mascarar(texto) == texto


def test_formatter_mascara_args_e_traceback() -> None:
    fmt = FormatterMascarado("%(message)s")
    try:
        raise ValueError("falha no destinatário 98765432100")
    except ValueError:
        import sys

        record = logging.LogRecord(
            "t", logging.ERROR, __file__, 1, "emitente %s", ("12345678000195",), sys.exc_info()
        )
    saida = fmt.format(record)
    assert "12345678000195" not in saida
    assert "98765432100" not in saida
    assert "[CNPJ]" in saida and "[CPF]" in saida
