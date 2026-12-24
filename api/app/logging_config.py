"""Logging com mascaramento de identificadores fiscais (CPF, CNPJ, chave de acesso) e de nomes.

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
# Nomes de pessoas e empresas: só onde dá para reconhecer com segurança, isto é, nas tags do XML
# fiscal (<xNome>, <xFant>) e em campos nomeados (JSON "nome": "...", nome=...). Texto livre não é
# logado (o chat e a análise de XML só logam IDs e números).
_TAGS_NOME = "xNome|xFant|xContato|xNomeResp"
_NOME_XML = re.compile(rf"<(?P<t>(?:\w+:)?(?:{_TAGS_NOME}))>[^<]*</(?P=t)>", re.IGNORECASE)
_CAMPOS_NOME = r"x?nome|xFant|razao_social|razaoSocial|nome_fantasia|cliente|analista|contato"
_NOME_JSON = re.compile(rf'(?P<k>"(?:{_CAMPOS_NOME})"\s*:\s*)"(?:[^"\\]|\\.)*"', re.IGNORECASE)
_NOME_CHAVE_VALOR = re.compile(
    rf"(?P<k>\b(?:{_CAMPOS_NOME})=)(?:'[^']*'|\"[^\"]*\"|[^\s,;&]+)", re.IGNORECASE
)


def mascarar(texto: str) -> str:
    texto = _CHAVE.sub("[CHAVE]", texto)
    texto = _CNPJ.sub("[CNPJ]", texto)
    texto = _CPF.sub("[CPF]", texto)
    texto = _NOME_XML.sub(lambda m: f"<{m['t']}>[NOME]</{m['t']}>", texto)
    texto = _NOME_JSON.sub(lambda m: f'{m["k"]}"[NOME]"', texto)
    return _NOME_CHAVE_VALOR.sub(lambda m: f"{m['k']}[NOME]", texto)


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
