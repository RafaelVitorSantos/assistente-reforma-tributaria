"""Ferramentas do Claude (PROMPT.md, <ferramentas_do_llm>; ADR 0015).

Todas devolvem JSON com os IDs dos trechos citáveis. Cada ID devolvido entra em
`ContextoFerramentas.recuperados`: a validação de citações do chat (item 3 da Fase 2) só aceita
`[[fonte:ID]]` que estejam nesse conjunto, ou seja, que tenham sido devolvidos NESTA interação.

A entrada vem do modelo (dado não confiável): os schemas são estritos
(`additionalProperties: false`)
e `app.llm.base.executar_ferramenta` valida antes de executar.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.busca.busca import TIPOS_DOCUMENTO, Reranker, TrechoRecuperado, buscar
from app.busca.dispositivo import chave_da_fonte
from app.config import Settings
from app.embeddings.base import EmbeddingProvider
from app.llm.base import Ferramenta

MAX_TEXTO = 2500  # caracteres por trecho devolvido ao modelo
DATA = {"type": "string", "format": "date", "pattern": r"^\d{4}-\d{2}-\d{2}$"}


@dataclass
class ContextoFerramentas:
    sessionmaker: async_sessionmaker[AsyncSession]
    embeddings: EmbeddingProvider
    settings: Settings
    data_referencia: date  # padrão quando o modelo não informar
    reranker: Reranker | None = None
    recuperados: set[int] = field(default_factory=set)  # trechos devolvidos nesta interação


def _data(entrada: dict[str, Any], ctx: ContextoFerramentas) -> date:
    valor = entrada.get("data_referencia")
    return date.fromisoformat(valor) if valor else ctx.data_referencia


def _json(dados: Any) -> str:
    return json.dumps(dados, ensure_ascii=False, default=str)


def _situacoes(regra: dict[str, Any] | None) -> list[dict[str, Any]] | None:
    """Compacta as 8 linhas CRT x modelo: só os campos que o modelo precisa para responder."""
    if not regra:
        return None
    return [
        {
            "modelo": s["modelo"],
            "crt": s["crt"],
            "situacao": s["situacao"],
            **({"desde": s["inicio"]} if s["inicio"] else {}),
            **({"ate": s["fim"]} if s["fim"] else {}),
            **({"precisao": s["precisao"]} if s["precisao"] and s["precisao"] != "dia" else {}),
            **({"nota": s["nota"][:300]} if s["nota"] else {}),
        }
        for s in regra["situacoes"]
    ]


def _trecho(t: TrechoRecuperado) -> dict[str, Any]:
    d: dict[str, Any] = {
        "id": t.id,
        "norma": t.norma,
        "versao": t.versao,
        "dispositivo": t.caminho,
        "vigencia": {"inicio": t.vigencia_inicio, "fim": t.vigencia_fim},
        "texto": t.texto[:MAX_TEXTO],
        "url_oficial": t.url_oficial,
    }
    if t.contexto:
        d["contexto"] = t.contexto[:500]
    if t.regra:
        d["regra"] = {
            "codigo": t.regra["codigo"],
            "situacao_por_modelo_e_crt": _situacoes(t.regra),
            **({"alertas": t.regra["alertas"]} if t.regra.get("alertas") else {}),
            **({"precedencia": t.regra["precedencia"]} if t.regra.get("precedencia") else {}),
            **({"removida_por": t.regra["removida_por"]} if t.regra.get("removida_por") else {}),
        }
    return d


# ---------------------------------------------------------------------------------------------
# buscar_legislacao


async def _buscar_legislacao(ctx: ContextoFerramentas, entrada: dict[str, Any]) -> str:
    data_ref = _data(entrada, ctx)
    async with ctx.sessionmaker() as s:
        r = await buscar(
            s,
            ctx.embeddings,
            entrada["consulta"],
            data_ref,
            tipos=entrada.get("tipos") or None,
            k=ctx.settings.busca_k,
            candidatos=ctx.settings.busca_candidatos,
            reranker=ctx.reranker,
            reranker_candidatos=ctx.settings.busca_reranker_candidatos,
            norma_texto=ctx.settings.busca_norma_texto,
            escala_tamanho=ctx.settings.busca_escala_tamanho,
        )
    ctx.recuperados.update(t.id for t in r.trechos)
    return _json(
        {
            "data_referencia": data_ref,
            "trechos": [_trecho(t) for t in r.trechos],
            "aviso": None
            if r.trechos
            else "nenhum trecho vigente nessa data responde à consulta; considere abster-se",
        }
    )


# ---------------------------------------------------------------------------------------------
# obter_dispositivo

_SQL_DISPOSITIVO = """
    SELECT t.id, t.chave_dispositivo, t.caminho_hierarquico, t.texto, t.contexto, t.vigencia_inicio,
           t.vigencia_fim, t.tipo_trecho, d.identificador, d.versao, d.url_oficial
    FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
    WHERE d.identificador = :i
      AND (d.tipo = 'nt' OR d.status = 'ativo')
      AND t.vigencia @> CAST(:data AS date)
      AND (t.chave_dispositivo = :c OR t.chave_dispositivo LIKE :p)
    ORDER BY t.ordem, t.chave_dispositivo
    LIMIT 40
"""


async def _obter_dispositivo(ctx: ContextoFerramentas, entrada: dict[str, Any]) -> str:
    data_ref = _data(entrada, ctx)
    chave = chave_da_fonte(entrada["artigo_ou_regra"])
    if chave is None:
        return _json(
            {
                "erro": "dispositivo não reconhecido",
                "exemplos": [
                    "art. 346",
                    "art. 544 III",
                    "art. 1º § 1º II",
                    "regra UB12-10",
                    "seção 4.2",
                    "cClassTrib 000001",
                    "CST 410",
                    "cronograma",
                ],
            }
        )
    async with ctx.sessionmaker() as s:
        linhas = (
            await s.execute(
                text(_SQL_DISPOSITIVO),
                {"i": entrada["identificador"], "data": data_ref, "c": chave, "p": chave + ".%"},
            )
        ).all()
        regras = await _regras(s, [r.id for r in linhas if r.tipo_trecho == "regra_validacao"])
    ctx.recuperados.update(r.id for r in linhas)
    if not linhas:
        return _json(
            {
                "data_referencia": data_ref,
                "chave": chave,
                "trechos": [],
                "aviso": "dispositivo inexistente ou fora da vigência nessa data; veja "
                "historico_versoes",
            }
        )
    return _json(
        {
            "data_referencia": data_ref,
            "chave": chave,
            "trechos": [
                {
                    "id": r.id,
                    "norma": r.identificador,
                    "versao": r.versao,
                    "dispositivo": r.caminho_hierarquico,
                    "vigencia": {"inicio": r.vigencia_inicio, "fim": r.vigencia_fim},
                    "texto": r.texto[:MAX_TEXTO],
                    "url_oficial": r.url_oficial,
                    **({"regra": regras[r.id]} if r.id in regras else {}),
                }
                for r in linhas
            ],
        }
    )


async def _regras(s: AsyncSession, ids: list[int]) -> dict[int, dict[str, Any]]:
    if not ids:
        return {}
    out: dict[int, dict[str, Any]] = {}
    for r in await s.execute(
        text("""SELECT r.trecho_id, r.codigo, r.metadados, rv.crt, rv.modelo, rv.situacao,
            rv.vigencia_inicio, rv.vigencia_fim, rv.precisao, rv.nota
        FROM regra_validacao r JOIN regra_vigencia rv ON rv.regra_validacao_id = r.id
        WHERE r.trecho_id = ANY(CAST(:ids AS bigint[])) ORDER BY rv.modelo, rv.crt"""),
        {"ids": ids},
    ):
        info = out.setdefault(
            r.trecho_id,
            {
                "codigo": r.codigo,
                "situacoes": [],
                "alertas": (r.metadados or {}).get("alertas", []),
            },
        )
        info["situacoes"].append(
            {
                "crt": r.crt,
                "modelo": r.modelo,
                "situacao": r.situacao,
                "inicio": r.vigencia_inicio,
                "fim": r.vigencia_fim,
                "precisao": r.precisao,
                "nota": r.nota,
            }
        )
    return {
        k: {
            "codigo": v["codigo"],
            "situacao_por_modelo_e_crt": _situacoes(v),
            **({"alertas": v["alertas"]} if v["alertas"] else {}),
        }
        for k, v in out.items()
    }


# ---------------------------------------------------------------------------------------------
# historico_versoes


async def _historico_versoes(ctx: ContextoFerramentas, entrada: dict[str, Any]) -> str:
    async with ctx.sessionmaker() as s:
        docs = (
            await s.execute(
                text("""SELECT id, versao, data_publicacao, vigencia_inicio, status, url_oficial
                FROM documento_fonte WHERE identificador = :i AND NOT somente_metadados
                ORDER BY data_publicacao NULLS FIRST, id"""),
                {"i": entrada["identificador"]},
            )
        ).all()
        dispositivo: list[dict[str, Any]] = []
        chave = (
            chave_da_fonte(entrada["artigo_ou_regra"]) if entrada.get("artigo_ou_regra") else None
        )
        if chave:
            for r in await s.execute(
                text("""SELECT t.id, t.chave_dispositivo, t.vigencia_inicio, t.vigencia_fim,
                    t.texto, d.versao, a.identificador AS alterado_por
                FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
                LEFT JOIN documento_fonte a ON a.id = t.alterado_por_id
                WHERE d.identificador = :i AND t.chave_dispositivo = :c
                  AND (d.tipo = 'nt' OR d.status = 'ativo')
                ORDER BY t.vigencia_inicio"""),
                {"i": entrada["identificador"], "c": chave},
            ):
                ctx.recuperados.add(r.id)
                dispositivo.append(
                    {
                        "id": r.id,
                        "versao": r.versao,
                        "vigencia": {"inicio": r.vigencia_inicio, "fim": r.vigencia_fim},
                        **({"alterado_por": r.alterado_por} if r.alterado_por else {}),
                        "texto": r.texto[:800],
                    }
                )
    if not docs:
        return _json({"erro": f"identificador não está na base: {entrada['identificador']}"})
    return _json(
        {
            "identificador": entrada["identificador"],
            "versoes": [
                {
                    "versao": d.versao,
                    "publicacao": d.data_publicacao,
                    "inicio": d.vigencia_inicio,
                    "status": d.status,
                    "url_oficial": d.url_oficial,
                }
                for d in docs
            ],
            **({"dispositivo": {"chave": chave, "redacoes": dispositivo}} if chave else {}),
        }
    )


# ---------------------------------------------------------------------------------------------
# consultar_obrigatoriedade (camada LEGAL, ADR 0006/0011)


async def _consultar_obrigatoriedade(ctx: ContextoFerramentas, entrada: dict[str, Any]) -> str:
    data_ref = _data(entrada, ctx)
    async with ctx.sessionmaker() as s:
        linhas = (
            await s.execute(
                text("""SELECT o.vigencia_inicio AS obrigatoria_desde, o.condicao, o.situacao,
                    o.metadados, t.id AS trecho_id, t.caminho_hierarquico, t.texto,
                    t.vigencia_inicio AS redacao_desde, t.vigencia_fim AS redacao_ate
                FROM obrigatoriedade_emissao o JOIN trecho t ON t.id = o.trecho_id
                WHERE o.modelo = :m AND o.crt = :c AND o.condicao = :cond
                  AND t.vigencia @> CAST(:d AS date)
                ORDER BY o.vigencia_inicio NULLS LAST"""),
                {
                    "m": entrada["modelo"],
                    "c": entrada["crt"],
                    "cond": entrada.get("condicao", "geral"),
                    "d": data_ref,
                },
            )
        ).all()
    resultado = []
    for r in linhas:
        ctx.recuperados.add(r.trecho_id)
        meta = r.metadados or {}
        for cand in meta.get("candidatas", []):
            if cand.get("trecho_id"):
                ctx.recuperados.add(int(cand["trecho_id"]))
        resultado.append(
            {
                "situacao": r.situacao,
                "obrigatoria_desde": r.obrigatoria_desde,
                "condicao": r.condicao,
                "fundamento": {
                    "id": r.trecho_id,
                    "dispositivo": r.caminho_hierarquico,
                    "texto": r.texto[:MAX_TEXTO],
                    "redacao_vigente": {"inicio": r.redacao_desde, "fim": r.redacao_ate},
                },
                **(
                    {
                        "candidatas": meta["candidatas"],
                        "mais_cedo": meta.get("mais_cedo"),
                        "motivo": meta.get("motivo"),
                    }
                    if r.situacao == "incerta"
                    else {}
                ),
                **({"nota": meta["nota"]} if meta.get("nota") else {}),
            }
        )
    return _json(
        {
            "data_referencia": data_ref,
            "modelo": entrada["modelo"],
            "crt": entrada["crt"],
            "condicao": entrada.get("condicao", "geral"),
            "linhas": resultado,
            "aviso": None
            if resultado
            else "sem linha de obrigatoriedade para essa combinação na base",
        }
    )


# ---------------------------------------------------------------------------------------------
# consultar_tabela (IT 2025.002, ADR 0013)


async def _consultar_tabela(ctx: ContextoFerramentas, entrada: dict[str, Any]) -> str:
    data_ref = _data(entrada, ctx)
    async with ctx.sessionmaker() as s:
        linhas = (
            await s.execute(
                text("""SELECT tc.tabela, tc.codigo, tc.tributo, tc.descricao, tc.vigencia_inicio,
                    tc.vigencia_fim, tc.atributos, tc.dispositivo_chave, tc.trecho_id,
                    t.texto, d.versao,
                    CASE WHEN tc.vigencia_inicio IS NULL THEN 'incerta' ELSE 'definida' END AS sit
                FROM tabela_codigo tc JOIN documento_fonte d ON d.id = tc.documento_id
                JOIN trecho t ON t.id = tc.trecho_id
                WHERE d.status = 'ativo' AND tc.tabela = :t AND tc.codigo = :c
                  AND (tc.vigencia_inicio IS NULL OR tc.vigencia @> CAST(:d AS date))
                ORDER BY tc.tributo NULLS FIRST"""),
                {"t": entrada["tabela"], "c": entrada["codigo"], "d": data_ref},
            )
        ).all()
    ctx.recuperados.update(r.trecho_id for r in linhas)
    return _json(
        {
            "data_referencia": data_ref,
            "linhas": [
                {
                    "id": r.trecho_id,
                    "fonte": f"IT 2025.002 v{r.versao}",
                    "tabela": r.tabela,
                    "codigo": r.codigo,
                    **({"tributo": r.tributo} if r.tributo else {}),
                    "descricao": r.descricao,
                    "situacao": r.sit,
                    "vigencia": {"inicio": r.vigencia_inicio, "fim": r.vigencia_fim},
                    "texto": r.texto[:MAX_TEXTO],
                    **({"dispositivo_lc214": r.dispositivo_chave} if r.dispositivo_chave else {}),
                }
                for r in linhas
            ],
            "aviso": None if linhas else "código não encontrado ou fora da vigência nessa data",
        }
    )


# ---------------------------------------------------------------------------------------------
# analisar_xml (Fase 3)


async def _analisar_xml(_ctx: ContextoFerramentas, _entrada: dict[str, Any]) -> str:
    return _json({"erro": "análise de XML ainda não disponível (Fase 3)"})


# ---------------------------------------------------------------------------------------------

SCHEMAS: dict[str, dict[str, Any]] = {
    "buscar_legislacao": {
        "type": "object",
        "properties": {
            "consulta": {"type": "string", "minLength": 2, "maxLength": 500},
            "data_referencia": DATA,
            "tipos": {"type": "array", "items": {"enum": list(TIPOS_DOCUMENTO)}, "maxItems": 6},
        },
        "required": ["consulta"],
        "additionalProperties": False,
    },
    "obter_dispositivo": {
        "type": "object",
        "properties": {
            "identificador": {"type": "string", "minLength": 3, "maxLength": 60},
            "artigo_ou_regra": {"type": "string", "minLength": 2, "maxLength": 80},
            "data_referencia": DATA,
        },
        "required": ["identificador", "artigo_ou_regra"],
        "additionalProperties": False,
    },
    "historico_versoes": {
        "type": "object",
        "properties": {
            "identificador": {"type": "string", "minLength": 3, "maxLength": 60},
            "artigo_ou_regra": {"type": "string", "minLength": 2, "maxLength": 80},
        },
        "required": ["identificador"],
        "additionalProperties": False,
    },
    "consultar_obrigatoriedade": {
        "type": "object",
        "properties": {
            "modelo": {"enum": [55, 65]},
            "crt": {"enum": [1, 2, 3, 4]},
            "condicao": {"enum": ["geral", "monofasica", "nao_contribuinte_icms"]},
            "data_referencia": DATA,
        },
        "required": ["modelo", "crt"],
        "additionalProperties": False,
    },
    "consultar_tabela": {
        "type": "object",
        "properties": {
            "tabela": {"enum": ["cst", "cclasstrib", "ccredpres"]},
            "codigo": {"type": "string", "pattern": r"^\d{1,6}$"},
            "data_referencia": DATA,
        },
        "required": ["tabela", "codigo"],
        "additionalProperties": False,
    },
    "analisar_xml": {
        "type": "object",
        "properties": {"arquivo_id": {"type": "string", "minLength": 1, "maxLength": 80}},
        "required": ["arquivo_id"],
        "additionalProperties": False,
    },
}

DESCRICOES = {
    "buscar_legislacao": (
        "Busca trechos da legislação e das NTs (LC 214/2025, LC 227/2026, EC 132/2023, Atos "
        "Conjuntos RFB/CGIBS, NTs da NF-e/NFC-e, tabelas do IT 2025.002) vigentes na data de "
        "referência. Devolve trechos com ID para citar como [[fonte:ID]]; regras de NT vêm com a "
        "situação por modelo e CRT."
    ),
    "obter_dispositivo": (
        "Texto exato de um dispositivo vigente na data: artigo/parágrafo/inciso de uma norma "
        "('LC 214/2025', 'art. 346'), regra de NT ('NT 2025.002', 'regra UB12-10'), seção ou "
        "cronograma de NT, ou linha de tabela ('IT 2025.002', 'cClassTrib 000001')."
    ),
    "historico_versoes": (
        "Versões de uma norma ou NT na base (publicação, início, status) e, se informado o "
        "dispositivo, as redações dele ao longo do tempo."
    ),
    "consultar_obrigatoriedade": (
        "Desde quando a emissão do documento fiscal com IBS/CBS é obrigatória (camada legal: Atos "
        "Conjuntos RFB/CGIBS 4 e 7/2026), por modelo (55 NF-e, 65 NFC-e), CRT (1, 2, 4 = Simples; "
        "3 = regime normal) e condição, segundo a redação vigente na data de referência. Pode "
        "voltar 'incerta', com as datas candidatas."
    ),
    "consultar_tabela": (
        "Linha das tabelas do IT 2025.002 (cst, cclasstrib, ccredpres) vigente na data, com a "
        "descrição, as reduções, os documentos em que vale e o dispositivo da LC 214."
    ),
    "analisar_xml": (
        "Resultado do validador determinístico para um XML enviado (ainda não disponível: Fase 3)."
    ),
}

_EXECUTORES: dict[str, Callable[[ContextoFerramentas, dict[str, Any]], Awaitable[str]]] = {
    "buscar_legislacao": _buscar_legislacao,
    "obter_dispositivo": _obter_dispositivo,
    "historico_versoes": _historico_versoes,
    "consultar_obrigatoriedade": _consultar_obrigatoriedade,
    "consultar_tabela": _consultar_tabela,
    "analisar_xml": _analisar_xml,
}


def criar_ferramentas(ctx: ContextoFerramentas) -> list[Ferramenta]:
    def ligar(nome: str) -> Callable[[dict[str, Any]], Awaitable[str]]:
        executor = _EXECUTORES[nome]

        async def executar(entrada: dict[str, Any]) -> str:
            return await executor(ctx, entrada)

        return executar

    return [Ferramenta(n, DESCRICOES[n], SCHEMAS[n], ligar(n)) for n in SCHEMAS]
