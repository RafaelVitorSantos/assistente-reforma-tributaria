"""Logging com mascaramento de identificadores fiscais.

O mascaramento é aplicado na string *já formatada* (mensagem + traceback), então
nenhum caminho de log escapa: f-strings, `%`-args, exceções, access log do uvicorn.
"""

import logging
import logging.config
import re

# Chave de acesso (44 posições; alfanumérica a partir do CNPJ alfanumérico).
# Contém o CNPJ do emitente, por isso também é mascarada.
_CHAVE = re.compile(r"\b[0-9A-Z]{44}\b")
# CNPJ numérico ou alfanumérico (IN RFB 2.229/2024): 12 posições alfanuméricas + 2 DVs numéricos.
_CNPJ = re.compile(r"\b[0-9A-Z]{2}\.?[0-9A-Z]{3}\.?[0-9A-Z]{3}/?[0-9A-Z]{4}-?\d{2}\b")
_CPF = re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")


def mascarar(texto: str) -> str:
    texto = _CHAVE.sub("[CHAVE]", texto)
    texto = _CNPJ.sub("[CNPJ]", texto)
    return _CPF.sub("[CPF]", texto)


class FormatterMascarado(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return mascarar(super().format(record))


def configurar_logging(nivel: str = "INFO") -> None:
    handler = {"class": "logging.StreamHandler", "formatter": "mascarado"}
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "mascarado": {
                    "()": FormatterMascarado,
                    "format": "%(asctime)s %(levelname)s %(name)s: %(message)s",
                }
            },
            "handlers": {"stderr": handler},
            "root": {"handlers": ["stderr"], "level": nivel},
            "loggers": {
                name: {"handlers": ["stderr"], "level": nivel, "propagate": False}
                for name in ("uvicorn", "uvicorn.error", "uvicorn.access")
            },
        }
    )
