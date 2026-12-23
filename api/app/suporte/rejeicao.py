"""Explicar uma rejeição da SEFAZ: do `cStat` (ou do código da regra) à regra da NT que a gera.

Dados da base, sem LLM: `regra_validacao.rejeicao_codigo` (o cStat que a regra devolve), o texto da
regra (trecho citável), o campo do leiaute (`nt_campo`, pelo XPath da regra) e a situação da regra
por CRT × modelo (`regra_vigencia`). Um mesmo cStat pode vir de mais de uma regra: todas vão.

O que NÃO está na base: a tabela geral de códigos de rejeição do MOC (ex.: rejeições de schema).
Para esses cStat a resposta diz que não encontrou, e o atendimento encaminha a uma pessoa.
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

RX_CSTAT = re.compile(r"^\d{3,4}$")
RX_REGRA = re.compile(r"^[A-Z]{1,3}\d{1,3}[A-Z]?-\d{1,3}$", re.IGNORECASE)

# Uma linha por código de regra: a da NT ativa que prevalece, senão a mais recente.
_SQL_REGRAS = """
    SELECT DISTINCT ON (r.codigo) r.id, r.codigo, r.rejeicao_codigo, r.descricao, r.campo_xpath,
           r.efeito, r.trecho_id, t.texto, d.id AS documento_id, d.identificador, d.versao,
           d.status, d.url_oficial
    FROM regra_validacao r
    JOIN documento_fonte d ON d.id = r.nt_id
    JOIN trecho t ON t.id = r.trecho_id
    WHERE (CAST(:cstat AS text) IS NOT NULL AND r.rejeicao_codigo = :cstat)
       OR (CAST(:regra AS text) IS NOT NULL AND upper(r.codigo) = upper(:regra))
    ORDER BY r.codigo, (d.status = 'ativo') DESC,
             (r.metadados->'precedencia' ? 'prevalece_sobre') DESC NULLS LAST,
             d.data_publicacao DESC
    LIMIT 10
"""

_SQL_CAMPO = """
    SELECT id_campo, campo, descricao, tipo, ocorrencia, tamanho, observacao
    FROM nt_campo WHERE documento_id = :d AND xpath = :x LIMIT 1
"""


def classificar_codigo(codigo: str) -> tuple[str | None, str | None]:
    """(cstat, regra) a partir do que o usuário colou: '1026', 'Rejeição 1026', 'UB18-10'."""
    c = codigo.strip()
    achado = re.search(r"\b(\d{3,4})\b", c)
    if RX_REGRA.match(c):
        return None, c
    if RX_CSTAT.match(c) or achado:
        return (achado.group(1) if achado else c), None
    return None, None


async def explicar(s: AsyncSession, codigo: str) -> dict[str, Any]:
    """Regras da base que produzem a rejeição, com texto, campo e IDs citáveis."""
    cstat, regra = classificar_codigo(codigo)
    if cstat is None and regra is None:
        return {
            "erro": "código não reconhecido: informe o cStat (ex.: 1026) ou o código da regra "
            "(ex.: UB18-10)"
        }
    linhas = (await s.execute(text(_SQL_REGRAS), {"cstat": cstat, "regra": regra})).all()
    regras = []
    for r in linhas:
        campo = None
        if r.campo_xpath:
            c = (
                await s.execute(text(_SQL_CAMPO), {"d": r.documento_id, "x": r.campo_xpath})
            ).first()
            if c is not None:
                campo = {k: v for k, v in c._mapping.items() if v}
        regras.append(
            {
                "codigo": r.codigo,
                "cstat": r.rejeicao_codigo,
                "mensagem": r.descricao,
                "efeito": r.efeito,
                "campo_xpath": r.campo_xpath,
                **({"campo_do_leiaute": campo} if campo else {}),
                "nt": r.identificador,
                "versao": r.versao,
                "status_da_versao": r.status,
                "url_oficial": r.url_oficial,
                "documento_id": r.documento_id,
                "trecho_id": r.trecho_id,
                "texto_da_regra": r.texto[:2500],
            }
        )
    return {
        "consulta": {"cstat": cstat, "regra": regra},
        "regras": regras,
        **(
            {}
            if regras
            else {
                "aviso": "nenhuma regra das NTs da base produz esse código. A tabela geral de "
                "rejeições do MOC não está na base: não explique a rejeição de memória; "
                "encaminhe a uma pessoa e indique a fonte oficial (Portal Nacional da NF-e)."
            }
        ),
    }
