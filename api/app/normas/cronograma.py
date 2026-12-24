"""Situação de uma NT numa data: versão publicada, link oficial e o cronograma por ambiente.

Fonte dos dados: `documento_fonte` (versões, status, link) e `nt_cronograma` (migration 0016), que
vem da tabela "Histórico de alterações / cronograma" do PDF oficial. Nada aqui é inventado: datas
que a NT escreve como prazo ("até") ou com precisão de mês/ano não viram início exato; quando a NT
traz mais de uma data para o mesmo ambiente, a situação é `incerta` e as datas vão todas.

A situação por regra e por CRT × modelo (que pode ter sido adiada por aviso do Portal DF-e) é outra
camada (`regra_vigencia`); o cronograma é a visão por alteração da NT.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

AMBIENTES = ("homologacao", "producao")


@dataclass(frozen=True)
class DataCronograma:
    valor_fonte: str
    inicio: date | None
    precisao: str | None
    ate: bool = False


@dataclass
class LinhaCronograma:
    linha: int
    versao_alteracao: str
    descricao: str | None
    regras: list[str]
    excecoes: list[str]
    pagina: int | None
    datas: dict[str, list[DataCronograma]] = field(default_factory=lambda: defaultdict(list))


def _fim_do_periodo(d: DataCronograma) -> date | None:
    """Primeiro dia depois do período que a data cobre (mês ou ano); None para dia exato."""
    if d.inicio is None:
        return None
    if d.precisao == "mes":
        ano, mes = d.inicio.year, d.inicio.month
        return date(ano + (mes == 12), mes % 12 + 1, 1)
    if d.precisao == "ano":
        return date(d.inicio.year + 1, 1, 1)
    return None


def situacao_no_ambiente(datas: list[DataCronograma], data_ref: date) -> dict[str, Any]:
    """`em_vigor` | `prevista` | `incerta` | `sem_data`, com as datas como estão na NT."""
    valores = [d.valor_fonte for d in datas]
    if not datas:
        return {"situacao": "sem_data"}
    if any(d.ate or d.inicio is None for d in datas):
        return {
            "situacao": "incerta",
            "datas_na_nt": valores,
            "motivo": "a NT traz prazo ('até') ou data não legível para este ambiente",
        }
    inicios = {d.inicio for d in datas}
    if len(inicios) > 1:
        return {
            "situacao": "incerta",
            "datas_na_nt": valores,
            "motivo": "a NT traz mais de uma data para este ambiente nesta alteração",
        }
    d = datas[0]
    if d.inicio is None:  # coberto acima; deixa o tipo explícito
        return {"situacao": "incerta", "datas_na_nt": valores}
    fim_periodo = _fim_do_periodo(d)
    if data_ref < d.inicio:
        return {"situacao": "prevista", "a_partir_de": d.valor_fonte}
    if fim_periodo is not None and data_ref < fim_periodo:
        return {
            "situacao": "incerta",
            "datas_na_nt": valores,
            "motivo": f"a NT dá só {'o mês' if d.precisao == 'mes' else 'o ano'}, sem o dia",
        }
    return {"situacao": "em_vigor", "desde": d.valor_fonte}


def resumo_da_linha(linha: LinhaCronograma, data_ref: date) -> dict[str, Any]:
    hom = situacao_no_ambiente(linha.datas.get("homologacao", []), data_ref)
    prod = situacao_no_ambiente(linha.datas.get("producao", []), data_ref)
    if prod["situacao"] == "em_vigor":
        geral = "em_producao"
    elif prod["situacao"] == "incerta":
        geral = "incerta"
    elif hom["situacao"] == "em_vigor":
        geral = "em_homologacao"
    elif hom["situacao"] == "incerta":
        geral = "incerta"
    elif "prevista" in (hom["situacao"], prod["situacao"]):
        geral = "prevista"
    else:
        geral = "sem_data"
    return {
        "linha": linha.linha,
        "versao_alteracao": linha.versao_alteracao,
        "descricao": (linha.descricao or "")[:400] or None,
        **(
            {"regras": linha.regras[:40], "total_regras": len(linha.regras)} if linha.regras else {}
        ),
        **({"excecoes": linha.excecoes} if linha.excecoes else {}),
        "situacao_na_data": geral,
        "homologacao": hom,
        "producao": prod,
        **({"pagina": linha.pagina} if linha.pagina else {}),
    }


_SQL_VERSOES = """
    SELECT id, versao, status, data_publicacao, vigencia_inicio, url_oficial, escopo
    FROM documento_fonte
    WHERE tipo = 'nt' AND identificador = :i AND NOT somente_metadados
    ORDER BY data_publicacao NULLS FIRST, id
"""

_SQL_CRONOGRAMA = """
    SELECT linha, versao_alteracao, descricao, regras, excecoes, pagina, ambiente, valor_fonte,
           inicio, precisao, ate, trecho_id
    FROM nt_cronograma WHERE documento_id = :d ORDER BY linha, ambiente, inicio NULLS LAST
"""


async def situacao_nt(
    s: AsyncSession, identificador: str, data_ref: date, versao: str | None = None
) -> dict[str, Any]:
    """Versões da NT, a versão que vale na data (ou a pedida) e o cronograma dela por ambiente."""
    docs = (await s.execute(text(_SQL_VERSOES), {"i": identificador})).all()
    if not docs:
        return {"erro": f"NT não está na base: {identificador}"}
    if versao:
        escolhido = next((d for d in docs if d.versao == versao), None)
        if escolhido is None:
            return {
                "erro": f"versão {versao} da {identificador} não está na base",
                "versoes": [d.versao for d in docs],
            }
        motivo = "versão pedida"
    else:
        publicadas = [d for d in docs if d.data_publicacao is None or d.data_publicacao <= data_ref]
        escolhido = publicadas[-1] if publicadas else None
        motivo = "última versão publicada até a data de referência"
    versoes = [
        {
            "documento_id": d.id,
            "versao": d.versao,
            "publicacao": d.data_publicacao,
            "producao_da_versao": d.vigencia_inicio,
            "status": d.status,
            "url_oficial": d.url_oficial,
        }
        for d in docs
    ]
    if escolhido is None:
        return {
            "identificador": identificador,
            "data_referencia": data_ref,
            "versoes": versoes,
            "aviso": "nenhuma versão desta NT tinha sido publicada até a data de referência",
        }
    linhas: dict[int, LinhaCronograma] = {}
    trechos: set[int] = set()
    for r in await s.execute(text(_SQL_CRONOGRAMA), {"d": escolhido.id}):
        lin = linhas.setdefault(
            r.linha,
            LinhaCronograma(
                r.linha,
                r.versao_alteracao,
                r.descricao,
                list(r.regras or []),
                list(r.excecoes or []),
                r.pagina,
            ),
        )
        lin.datas[r.ambiente].append(DataCronograma(r.valor_fonte, r.inicio, r.precisao, r.ate))
        if r.trecho_id:
            trechos.add(r.trecho_id)
    ativo = next((d for d in reversed(docs) if d.status == "ativo"), docs[-1])
    return {
        "identificador": identificador,
        "data_referencia": data_ref,
        "versao_considerada": {
            "documento_id": escolhido.id,
            "versao": escolhido.versao,
            "motivo": motivo,
            "publicacao": escolhido.data_publicacao,
            "status": escolhido.status,
            "url_oficial": escolhido.url_oficial,
        },
        **(
            {
                "versao_mais_recente": {
                    "documento_id": ativo.id,
                    "versao": ativo.versao,
                    "publicacao": ativo.data_publicacao,
                }
            }
            if ativo.id != escolhido.id
            else {}
        ),
        "versoes": versoes,
        "cronograma_trecho_ids": sorted(trechos),
        "cronograma": [resumo_da_linha(linhas[k], data_ref) for k in sorted(linhas)],
        **(
            {}
            if linhas
            else {"aviso": "esta versão não tem cronograma por ambiente na base (sem datas no PDF)"}
        ),
    }
