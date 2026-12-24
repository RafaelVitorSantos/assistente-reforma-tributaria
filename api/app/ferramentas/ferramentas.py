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
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.busca.busca import TIPOS_DOCUMENTO, Reranker, TrechoRecuperado, buscar
from app.busca.dispositivo import chave_da_fonte
from app.config import Settings
from app.embeddings.base import EmbeddingProvider
from app.llm.base import Ferramenta

MAX_TEXTO = 2500  # caracteres por trecho devolvido ao modelo
MAX_TEXTO_VISAO = 9000  # ementa e estrutura (a da LC 214 tem ~8.500 caracteres)
# Versão com sentido para o usuário (NT v1.53, IT 1.71). Nas leis e atos a "versão" é o
# identificador interno da coleta (ex.: planalto-2026-11-28.3): não vai para o modelo.
_VERSAO_PUBLICA = ("nt", "tabela")
_TIPOS_COM_DATA_DA_NORMA = ("lei", "lc", "ec", "decreto", "ato", "aviso")


def _versao(tipo: str, versao: str) -> dict[str, str]:
    return {"versao": versao} if tipo in _VERSAO_PUBLICA else {}


def _limite(tipo_trecho: str) -> int:
    return MAX_TEXTO_VISAO if tipo_trecho in ("ementa", "estrutura") else MAX_TEXTO


_SQL_NORMAS = """
    SELECT DISTINCT ON (identificador) id, identificador, tipo, data_norma, data_publicacao,
           vigencia_inicio
    FROM documento_fonte
    WHERE identificador = ANY(CAST(:ids AS text[])) AND NOT somente_metadados
    ORDER BY identificador, (status = 'ativo') DESC, id DESC
"""


_SQL_AVISOS = """
    SELECT t.id, t.texto, d.data_publicacao, d.titulo, d.url_oficial, d.id AS documento_id
    FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
    WHERE t.id = ANY(CAST(:ids AS bigint[]))
    ORDER BY d.data_publicacao
"""


async def _avisos(s: AsyncSession, ids: set[int]) -> list[dict[str, Any]]:
    """Avisos do Portal DF-e que fixaram a data das regras devolvidas: citáveis (ADR 0019)."""
    if not ids:
        return []
    return [
        {
            "id": r.id,
            "documento_id": r.documento_id,
            "data": r.data_publicacao,
            "titulo": r.titulo,
            "texto": r.texto[:1500],
            "url_oficial": r.url_oficial,
        }
        for r in await s.execute(text(_SQL_AVISOS), {"ids": sorted(ids)})
    ]


async def _normas(s: AsyncSession, identificadores: set[str]) -> dict[str, dict[str, Any]]:
    """Datas de cada norma citada: identifique a norma pela data DA NORMA (ADR 0020)."""
    if not identificadores:
        return {}
    return {
        r.identificador: {
            "documento_id": r.id,
            "data_da_norma": r.data_norma,
            "publicacao": r.data_publicacao,
            "vigencia_desde": r.vigencia_inicio,
        }
        for r in await s.execute(text(_SQL_NORMAS), {"ids": sorted(identificadores)})
        if r.tipo in _TIPOS_COM_DATA_DA_NORMA
    }


DATA = {"type": "string", "format": "date", "pattern": r"^\d{4}-\d{2}-\d{2}$"}
# valores como texto: o JSON não tem decimal, e float perde centavos
DINHEIRO = {"type": "string", "pattern": r"^\d{1,13}(\.\d{1,2})?$"}
PERCENTUAL = {"type": "string", "pattern": r"^\d{1,3}(\.\d{1,4})?$"}
POR_TRIBUTO_PCT = {
    "type": "object",
    "properties": {"IBS_UF": PERCENTUAL, "IBS_MUN": PERCENTUAL, "CBS": PERCENTUAL},
    "additionalProperties": False,
}
POR_TRIBUTO_DINHEIRO = {
    "type": "object",
    "properties": {"IBS_UF": DINHEIRO, "IBS_MUN": DINHEIRO, "CBS": DINHEIRO},
    "additionalProperties": False,
}


@dataclass
class ContextoFerramentas:
    sessionmaker: async_sessionmaker[AsyncSession]
    embeddings: EmbeddingProvider
    settings: Settings
    data_referencia: date  # padrão quando o modelo não informar
    reranker: Reranker | None = None
    recuperados: set[int] = field(default_factory=set)  # trechos devolvidos nesta interação
    documentos: set[int] = field(default_factory=set)  # documentos devolvidos ([[doc:ID]])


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
            **({"aviso": s["aviso_trecho_id"]} if s.get("aviso_trecho_id") else {}),
        }
        for s in regra["situacoes"]
    ]


def _trecho(t: TrechoRecuperado) -> dict[str, Any]:
    d: dict[str, Any] = {
        "id": t.id,
        "norma": t.norma,
        **({"documento_id": t.documento_id} if t.documento_id else {}),
        **_versao(t.tipo_documento, t.versao),
        "dispositivo": t.caminho,
        "vigencia": {"inicio": t.vigencia_inicio, "fim": t.vigencia_fim},
        "texto": t.texto[: _limite(t.tipo_trecho)],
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
            **(
                {"avisos": [a["trecho_id"] for a in t.regra["avisos"]]}
                if t.regra.get("avisos")
                else {}
            ),
        }
    return d


# ---------------------------------------------------------------------------------------------
# dispositivos superiores (caput e ancestrais) como trechos citáveis
#
# Um inciso como "II - compor o Fundo…" só faz sentido com o caput ("o IBS será cobrado à alíquota
# de 0,1%"). Se o caput vier só como contexto do inciso, o modelo lê o fato ali e cita o ID do
# inciso, cujo texto não o sustenta. Por isso o caput e os ancestrais voltam com ID próprio.

_TIPOS_HIERARQUICOS = ("artigo", "paragrafo", "inciso", "alinea", "item")
MAX_TEXTO_SUPERIOR = 1500

_SQL_SUPERIORES = """
    SELECT p.filho, a.id, a.caminho_hierarquico, a.texto, a.vigencia_inicio, a.vigencia_fim,
           d.identificador, d.versao, d.url_oficial, d.tipo
    FROM unnest(CAST(:filhos AS bigint[]), CAST(:chaves AS text[])) AS p(filho, chave)
    JOIN trecho c ON c.id = p.filho
    JOIN trecho a ON a.documento_id = c.documento_id AND a.chave_dispositivo = p.chave
    JOIN documento_fonte d ON d.id = a.documento_id
    WHERE a.busca_padrao AND a.vigencia @> CAST(:data AS date)
      AND a.tipo_trecho = ANY(CAST(:tipos AS text[]))
    ORDER BY p.filho, length(p.chave)
"""


def chaves_superiores(chave: str) -> list[str]:
    """`art343.parunico.inc2` -> [`art343`, `art343.parunico`].

    No texto citado por uma emenda (`art2.cit.art125.par4`), a hierarquia começa no dispositivo
    citado: o caput do art. 2º da EC ("O ADCT passa a vigorar…") não é superior do art. 125.
    """
    base = ""
    resto = chave
    if ".cit." in chave:
        i = chave.index(".cit.") + len(".cit.")
        base, resto = chave[:i], chave[i:]
    partes = resto.split(".")
    return [base + ".".join(partes[:n]) for n in range(1, len(partes))]


async def _superiores(
    s: AsyncSession, itens: list[tuple[int, str, str]], data_ref: date
) -> tuple[dict[int, list[int]], dict[int, dict[str, Any]]]:
    """itens = (trecho_id, chave, tipo_trecho). Devolve filho -> [ids superiores] e superiores."""
    filhos: list[int] = []
    chaves: list[str] = []
    for tid, chave, tipo in itens:
        if tipo in _TIPOS_HIERARQUICOS:
            for c in chaves_superiores(chave):
                filhos.append(tid)
                chaves.append(c)
    if not filhos:
        return {}, {}
    linhas = (
        await s.execute(
            text(_SQL_SUPERIORES),
            {
                "filhos": filhos,
                "chaves": chaves,
                "data": data_ref,
                "tipos": list(_TIPOS_HIERARQUICOS),
            },
        )
    ).all()
    por_filho: dict[int, list[int]] = {}
    superiores: dict[int, dict[str, Any]] = {}
    for r in linhas:
        por_filho.setdefault(r.filho, []).append(r.id)
        superiores[r.id] = {
            "id": r.id,
            "norma": r.identificador,
            **_versao(r.tipo, r.versao),
            "dispositivo": r.caminho_hierarquico,
            "vigencia": {"inicio": r.vigencia_inicio, "fim": r.vigencia_fim},
            "texto": r.texto[:MAX_TEXTO_SUPERIOR],
            "url_oficial": r.url_oficial,
        }
    return por_filho, superiores


def _com_superiores(
    trechos: list[dict[str, Any]],
    por_filho: dict[int, list[int]],
    superiores: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Liga cada trecho aos superiores e devolve os superiores que não estão na lista."""
    presentes = {t["id"] for t in trechos}
    for t in trechos:
        ids = por_filho.get(t["id"])
        if ids:
            t["superiores"] = ids
            t.pop("contexto", None)  # o caput agora vem com ID próprio; o contexto induzia o erro
    return [superiores[i] for i in superiores if i not in presentes]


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
        por_filho, superiores = await _superiores(
            s, [(t.id, t.chave, t.tipo_trecho) for t in r.trechos], data_ref
        )
        normas = await _normas(s, {t.norma for t in r.trechos})
        avisos = await _avisos(
            s, {a["trecho_id"] for t in r.trechos for a in (t.regra or {}).get("avisos", [])}
        )
    ctx.recuperados.update(t.id for t in r.trechos)
    ctx.recuperados.update(superiores)
    ctx.recuperados.update(a["id"] for a in avisos)  # aviso: citável ao lado da regra
    ctx.documentos.update(t.documento_id for t in r.trechos if t.documento_id)
    ctx.documentos.update(n["documento_id"] for n in normas.values())
    ctx.documentos.update(a["documento_id"] for a in avisos)
    trechos = [_trecho(t) for t in r.trechos]
    extras = _com_superiores(trechos, por_filho, superiores)
    return _json(
        {
            "data_referencia": data_ref,
            "trechos": trechos,
            **({"dispositivos_superiores": extras} if extras else {}),
            **({"avisos_portal_dfe": avisos} if avisos else {}),
            **({"normas": normas} if normas else {}),
            "aviso": None
            if r.trechos
            else "nenhum trecho vigente nessa data responde à consulta; considere abster-se",
        }
    )


# ---------------------------------------------------------------------------------------------
# obter_dispositivo

_SQL_DISPOSITIVO = """
    SELECT t.id, t.chave_dispositivo, t.caminho_hierarquico, t.texto, t.contexto, t.vigencia_inicio,
           t.vigencia_fim, t.tipo_trecho, d.identificador, d.versao, d.url_oficial, d.tipo,
           d.id AS documento_id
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
        por_filho, superiores = await _superiores(
            s, [(r.id, r.chave_dispositivo, r.tipo_trecho) for r in linhas], data_ref
        )
        normas = await _normas(s, {entrada["identificador"]})
        avisos = await _avisos(s, {i for info in regras.values() for i in info.get("avisos", [])})
    ctx.recuperados.update(r.id for r in linhas)
    ctx.recuperados.update(superiores)
    ctx.recuperados.update(a["id"] for a in avisos)
    ctx.documentos.update(r.documento_id for r in linhas)
    ctx.documentos.update(n["documento_id"] for n in normas.values())
    ctx.documentos.update(a["documento_id"] for a in avisos)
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
    trechos = [
        {
            "id": r.id,
            "norma": r.identificador,
            "documento_id": r.documento_id,
            **_versao(r.tipo, r.versao),
            "dispositivo": r.caminho_hierarquico,
            "vigencia": {"inicio": r.vigencia_inicio, "fim": r.vigencia_fim},
            "texto": r.texto[: _limite(r.tipo_trecho)],
            "url_oficial": r.url_oficial,
            **({"regra": regras[r.id]} if r.id in regras else {}),
        }
        for r in linhas
    ]
    extras = _com_superiores(trechos, por_filho, superiores)
    return _json(
        {
            "data_referencia": data_ref,
            "chave": chave,
            "trechos": trechos,
            **({"dispositivos_superiores": extras} if extras else {}),
            **({"avisos_portal_dfe": avisos} if avisos else {}),
            **({"normas": normas} if normas else {}),
        }
    )


async def _regras(s: AsyncSession, ids: list[int]) -> dict[int, dict[str, Any]]:
    if not ids:
        return {}
    out: dict[int, dict[str, Any]] = {}
    for r in await s.execute(
        text("""SELECT r.trecho_id, r.codigo, r.metadados, rv.crt, rv.modelo, rv.situacao,
            rv.vigencia_inicio, rv.vigencia_fim, rv.precisao, rv.nota,
            ae.trecho_id AS aviso_trecho_id, a.data_publicacao AS aviso_data,
            a.titulo AS aviso_titulo
        FROM regra_validacao r JOIN regra_vigencia rv ON rv.regra_validacao_id = r.id
        LEFT JOIN aviso_efeito ae ON ae.id = rv.aviso_efeito_id
        LEFT JOIN documento_fonte a ON a.id = ae.documento_id
        WHERE r.trecho_id = ANY(CAST(:ids AS bigint[])) ORDER BY rv.modelo, rv.crt"""),
        {"ids": ids},
    ):
        info = out.setdefault(
            r.trecho_id,
            {
                "codigo": r.codigo,
                "situacoes": [],
                "alertas": (r.metadados or {}).get("alertas", []),
                "avisos": {},
            },
        )
        if r.aviso_trecho_id is not None:
            info["avisos"][r.aviso_trecho_id] = {
                "trecho_id": r.aviso_trecho_id,
                "data": r.aviso_data,
                "titulo": r.aviso_titulo,
            }
        info["situacoes"].append(
            {
                "crt": r.crt,
                "modelo": r.modelo,
                "situacao": r.situacao,
                "inicio": r.vigencia_inicio,
                "fim": r.vigencia_fim,
                "precisao": r.precisao,
                "nota": r.nota,
                "aviso_trecho_id": r.aviso_trecho_id,
            }
        )
    return {
        k: {
            "codigo": v["codigo"],
            "situacao_por_modelo_e_crt": _situacoes(v),
            **({"alertas": v["alertas"]} if v["alertas"] else {}),
            **({"avisos": list(v["avisos"])} if v["avisos"] else {}),
        }
        for k, v in out.items()
    }


# ---------------------------------------------------------------------------------------------
# historico_versoes


async def _historico_versoes(ctx: ContextoFerramentas, entrada: dict[str, Any]) -> str:
    async with ctx.sessionmaker() as s:
        docs = (
            await s.execute(
                text("""SELECT id, tipo, versao, data_publicacao, vigencia_inicio, status,
                    url_oficial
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
                        **_versao(docs[0].tipo if docs else "", r.versao),
                        "vigencia": {"inicio": r.vigencia_inicio, "fim": r.vigencia_fim},
                        **({"alterado_por": r.alterado_por} if r.alterado_por else {}),
                        "texto": r.texto[:800],
                    }
                )
    if not docs:
        return _json({"erro": f"identificador não está na base: {entrada['identificador']}"})
    if docs[0].tipo not in _VERSAO_PUBLICA:
        ativo = next((d for d in docs if d.status == "ativo"), docs[-1])
        ctx.documentos.add(ativo.id)
        return _json(
            {
                "identificador": entrada["identificador"],
                "documento_id": ativo.id,
                "nota": "texto compilado: as versões internas são coletas do texto oficial; a "
                "história do dispositivo está nas redações, com a vigência de cada uma",
                **({"dispositivo": {"chave": chave, "redacoes": dispositivo}} if chave else {}),
            }
        )
    ctx.documentos.update(d.id for d in docs)
    return _json(
        {
            "identificador": entrada["identificador"],
            "versoes": [
                {
                    "documento_id": d.id,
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


async def _analisar_xml(ctx: ContextoFerramentas, entrada: dict[str, Any]) -> str:
    """Resultado do validador determinístico (CPF/CNPJ mascarados; o XML nunca é guardado)."""
    from app.analise.servico import carregar

    try:
        analise_id = UUID(entrada["arquivo_id"])
    except ValueError:
        return _json({"erro": "arquivo_id inválido: use o id da análise mostrado ao usuário"})
    r = await carregar(ctx.sessionmaker, analise_id)
    if r is None:
        return _json({"erro": "análise não encontrada ou expirada (7 dias); peça o upload de novo"})
    ids = {a["regra_trecho_id"] for a in r["achados"] if a.get("regra_trecho_id")}
    ctx.recuperados.update(ids)  # a regra violada é citável pelo ID do trecho dela
    if ids:
        async with ctx.sessionmaker() as s:
            for x in await s.execute(
                text(
                    "SELECT DISTINCT documento_id FROM trecho WHERE id = ANY(CAST(:i AS bigint[]))"
                ),
                {"i": sorted(ids)},
            ):
                ctx.documentos.add(x.documento_id)
    return _json(
        {
            "aviso": "veredito do validador determinístico; explique, não acrescente nem retire "
            "achados. Cite a regra pelo regra_trecho_id.",
            **r,
        }
    )


# ---------------------------------------------------------------------------------------------
# consultar_nt (cronograma por ambiente, migration 0016)


async def _consultar_nt(ctx: ContextoFerramentas, entrada: dict[str, Any]) -> str:
    from app.normas.cronograma import situacao_nt

    data_ref = _data(entrada, ctx)
    async with ctx.sessionmaker() as s:
        r = await situacao_nt(s, entrada["identificador"], data_ref, entrada.get("versao"))
    ctx.recuperados.update(r.get("cronograma_trecho_ids", []))
    ctx.documentos.update(v["documento_id"] for v in r.get("versoes", []))
    return _json(
        {
            **r,
            **(
                {
                    "como_citar": "datas do cronograma: cite o trecho em cronograma_trecho_ids "
                    "([[fonte:ID]]); publicação e link de uma versão: [[doc:documento_id]]"
                }
                if "erro" not in r
                else {}
            ),
        }
    )


# ---------------------------------------------------------------------------------------------
# calcular_tributos e explicar_rejeicao (Etapa 2: cálculo e explicação em código)

_SQL_TRECHOS_DAS_REGRAS = """
    SELECT DISTINCT ON (r.codigo) r.codigo, r.trecho_id, d.id AS documento_id, d.versao
    FROM regra_validacao r JOIN documento_fonte d ON d.id = r.nt_id
    WHERE d.identificador = :nt AND r.codigo = ANY(CAST(:codigos AS text[]))
    ORDER BY r.codigo, (d.status = 'ativo') DESC, d.data_publicacao DESC
"""


def _dec(entrada: dict[str, Any], chave: str) -> Decimal | None:
    v = entrada.get(chave)
    return None if v is None else Decimal(str(v))


def _por_tributo(entrada: dict[str, Any], chave: str) -> dict[str, Decimal]:
    return {k: Decimal(str(v)) for k, v in (entrada.get(chave) or {}).items()}


async def _calcular_tributos(ctx: ContextoFerramentas, entrada: dict[str, Any]) -> str:
    from app.analise.servico import carregar_aliquotas
    from app.calculo.tributos import FONTE_FORMULAS, EntradaCalculo, ErroCalculo, calcular

    try:
        e = EntradaCalculo(
            base_calculo=Decimal(entrada["base_calculo"]),
            data_emissao=date.fromisoformat(entrada["data_emissao"]),
            ambiente=entrada.get("ambiente", "producao"),
            reducao_base_ibs=_dec(entrada, "reducao_base_ibs") or Decimal(0),
            reducao_base_cbs=_dec(entrada, "reducao_base_cbs") or Decimal(0),
            reducao_aliquota=_por_tributo(entrada, "reducao_aliquota"),
            redutor_compra_governamental=_dec(entrada, "redutor_compra_governamental"),
            diferimento=_por_tributo(entrada, "diferimento"),
            devolucao_tributos=_por_tributo(entrada, "devolucao_tributos"),
            tributacao_regular=bool(entrada.get("tributacao_regular", False)),
            credito_presumido_deduzido=_dec(entrada, "credito_presumido_deduzido") or Decimal(0),
        )
        async with ctx.sessionmaker() as s:
            r = calcular(e, await carregar_aliquotas(s))
            trechos = (
                await s.execute(
                    text(_SQL_TRECHOS_DAS_REGRAS), {"nt": FONTE_FORMULAS[0], "codigos": r["regras"]}
                )
            ).all()
    except (ErroCalculo, ArithmeticError, ValueError) as exc:
        return _json({"erro": f"entrada inválida para o cálculo: {exc}"})
    ctx.recuperados.update(t.trecho_id for t in trechos if t.trecho_id)
    ctx.documentos.update(t.documento_id for t in trechos)
    return _json(
        {
            "aviso": "cálculo feito pelo código (não refaça a conta); mostre os passos e cite as "
            "regras pelos IDs de regras_citaveis",
            **r,
            "regras_citaveis": [
                {"codigo": t.codigo, "id": t.trecho_id, "versao": t.versao} for t in trechos
            ],
        }
    )


async def _explicar_rejeicao(ctx: ContextoFerramentas, entrada: dict[str, Any]) -> str:
    from app.suporte.rejeicao import explicar

    async with ctx.sessionmaker() as s:
        r = await explicar(s, entrada["codigo"])
        situacoes = await _regras(s, [x["trecho_id"] for x in r.get("regras", [])])
    for x in r.get("regras", []):
        ctx.recuperados.add(x["trecho_id"])
        ctx.documentos.add(x["documento_id"])
        info = situacoes.get(x["trecho_id"])
        if info:
            x["situacao_por_modelo_e_crt"] = info["situacao_por_modelo_e_crt"]
    return _json(
        {
            **r,
            **(
                {"como_citar": "cite cada regra pelo trecho_id ([[fonte:ID]])"}
                if r.get("regras")
                else {}
            ),
        }
    )


# ---------------------------------------------------------------------------------------------
# consultar_sistema (ConectorSistema; hoje sempre "não disponível")


async def _consultar_sistema(ctx: ContextoFerramentas, entrada: dict[str, Any]) -> str:
    from app.conector_sistema import obter_conector

    r = await obter_conector(ctx.settings.conector_sistema).consultar(entrada["pergunta"])
    return _json({"sistema": "sistema fiscal da empresa (Delphi)", **r.como_dict()})


# ---------------------------------------------------------------------------------------------
# consultar_leiaute e comparar_versoes_nt (Etapa 4: modo Desenvolvimento, em código)


async def _consultar_leiaute(ctx: ContextoFerramentas, entrada: dict[str, Any]) -> str:
    from app.desenvolvimento.leiaute import consultar_leiaute

    async with ctx.sessionmaker() as s:
        r = await consultar_leiaute(
            s,
            entrada["identificador"],
            entrada["termo"],
            _data(entrada, ctx),
            entrada.get("versao"),
        )
    ctx.documentos.update(c["documento_id"] for c in r.get("campos", []))
    if "versao_consultada" in r:
        ctx.documentos.add(r["versao_consultada"]["documento_id"])
    return _json(
        {
            **r,
            **(
                {
                    "como_citar": "cada campo: [[doc:documento_id]] da versão que o "
                    "definiu, com a página"
                }
                if r.get("campos")
                else {}
            ),
        }
    )


async def _comparar_versoes_nt(ctx: ContextoFerramentas, entrada: dict[str, Any]) -> str:
    from app.desenvolvimento.leiaute import comparar_versoes

    async with ctx.sessionmaker() as s:
        r = await comparar_versoes(s, entrada["identificador"], entrada["de"], entrada["para"])
    for d in r.get("dispositivos", []):
        ctx.recuperados.update(i for i in (d["trecho_id_anterior"], d["trecho_id_novo"]) if i)
    ctx.documentos.update(c["documento_id"] for c in r.get("campos", []))
    for lado in ("de", "para"):
        if lado in r:
            ctx.documentos.add(r[lado]["documento_id"])
    return _json(
        {
            **r,
            **(
                {
                    "como_citar": "regra/dispositivo: [[fonte:trecho_id_novo]] (ou "
                    "trecho_id_anterior, se removido); campo: [[doc:documento_id]]"
                }
                if "erro" not in r
                else {}
            ),
        }
    )


async def _buscar_solucoes_conhecidas(ctx: ContextoFerramentas, entrada: dict[str, Any]) -> str:
    from app.suporte.solucoes import buscar

    async with ctx.sessionmaker() as s:
        solucoes = await buscar(s, entrada["consulta"])
    for sol in solucoes:
        for f in sol["fontes"]:
            (ctx.recuperados if f.get("tipo") == "trecho" else ctx.documentos).add(int(f["id"]))
    if not solucoes:
        return _json({"solucoes": [], "aviso": "nenhuma solução conhecida aprovada para isso"})
    return _json(
        {
            "solucoes": solucoes,
            "como_citar": "a solução foi aprovada por um analista; cite os fatos pelas fontes "
            "dela ([[fonte:id]] para tipo trecho, [[doc:id]] para documento) e diga que é a "
            "solução conhecida da especificação #especificacao_numero. Confira se o caso do "
            "usuário é o mesmo antes de aplicá-la.",
        }
    )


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
        "properties": {"arquivo_id": {"type": "string", "minLength": 36, "maxLength": 36}},
        "required": ["arquivo_id"],
        "additionalProperties": False,
    },
    "calcular_tributos": {
        "type": "object",
        "properties": {
            "base_calculo": DINHEIRO,
            "data_emissao": DATA,
            "ambiente": {"enum": ["producao", "homologacao"]},
            "reducao_base_ibs": DINHEIRO,
            "reducao_base_cbs": DINHEIRO,
            "reducao_aliquota": POR_TRIBUTO_PCT,
            "redutor_compra_governamental": PERCENTUAL,
            "diferimento": POR_TRIBUTO_DINHEIRO,
            "devolucao_tributos": POR_TRIBUTO_DINHEIRO,
            "tributacao_regular": {"type": "boolean"},
            "credito_presumido_deduzido": DINHEIRO,
        },
        "required": ["base_calculo", "data_emissao"],
        "additionalProperties": False,
    },
    "explicar_rejeicao": {
        "type": "object",
        "properties": {"codigo": {"type": "string", "minLength": 3, "maxLength": 200}},
        "required": ["codigo"],
        "additionalProperties": False,
    },
    "consultar_sistema": {
        "type": "object",
        "properties": {"pergunta": {"type": "string", "minLength": 3, "maxLength": 500}},
        "required": ["pergunta"],
        "additionalProperties": False,
    },
    "consultar_nt": {
        "type": "object",
        "properties": {
            "identificador": {"type": "string", "pattern": r"^NT \d{4}\.\d{3}$"},
            "versao": {"type": "string", "pattern": r"^\d\.\d{2}[a-z]?$"},
            "data_referencia": DATA,
        },
        "required": ["identificador"],
        "additionalProperties": False,
    },
    "consultar_leiaute": {
        "type": "object",
        "properties": {
            "identificador": {"type": "string", "pattern": r"^NT \d{4}\.\d{3}$"},
            "termo": {"type": "string", "minLength": 2, "maxLength": 120},
            "versao": {"type": "string", "pattern": r"^\d\.\d{2}[a-z]?$"},
            "data_referencia": DATA,
        },
        "required": ["identificador", "termo"],
        "additionalProperties": False,
    },
    "comparar_versoes_nt": {
        "type": "object",
        "properties": {
            "identificador": {"type": "string", "pattern": r"^NT \d{4}\.\d{3}$"},
            "de": {"type": "string", "pattern": r"^\d\.\d{2}[a-z]?$"},
            "para": {"type": "string", "pattern": r"^\d\.\d{2}[a-z]?$"},
        },
        "required": ["identificador", "de", "para"],
        "additionalProperties": False,
    },
    "buscar_solucoes_conhecidas": {
        "type": "object",
        "properties": {"consulta": {"type": "string", "minLength": 2, "maxLength": 500}},
        "required": ["consulta"],
        "additionalProperties": False,
    },
}

DESCRICOES = {
    "buscar_legislacao": (
        "Busca trechos da legislação e das NTs (LC 214/2025, LC 227/2026, EC 132/2023, Atos "
        "Conjuntos RFB/CGIBS, NTs da NF-e/NFC-e, tabelas do IT 2025.002) vigentes na data de "
        "referência. Devolve trechos com ID para citar como [[fonte:ID]]; regras de NT vêm com a "
        "situação por modelo e CRT. Incisos, alíneas e parágrafos vêm ligados (`superiores`) ao "
        "caput e aos dispositivos acima deles, listados em `dispositivos_superiores` com ID "
        "próprio: cite o ID do dispositivo cujo texto contém o fato."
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
        "Resultado do validador determinístico (sem LLM) para um XML enviado pelo usuário: "
        "resumo do documento, validação XSD, achados (🔴 erro, 🟡 aviso, 🔵 informação) com o "
        "código da regra da NT, valor encontrado e esperado e a situação de vigência da regra. "
        "`arquivo_id` é o id da análise."
    ),
    "calcular_tributos": (
        "Calcula IBS da UF, IBS do município, CBS e vIBS de um item pelas fórmulas da NT "
        "2025.002 e pela tabela de alíquotas aprovadas na data de emissão. Valores em texto "
        "decimal ('1000.00'). Opcional: redução de alíquota do cClassTrib por tributo "
        "(pRedAliq), redutor de compra governamental, redução de base, diferimento (vDif), "
        "devolução de tributos (vDevTrib), tributação regular e crédito presumido deduzido. "
        "Devolve os passos da conta e as regras citáveis. Use sempre que a pergunta pedir um valor."
    ),
    "explicar_rejeicao": (
        "Explica uma rejeição da SEFAZ a partir do cStat ('1026', ou a mensagem colada "
        "'Rejeição 1026: ...') ou do código da regra ('UB18-10'): as regras das NTs que a geram, "
        "com o texto, o campo do leiaute (XPath, tipo, tamanho), a NT e versão e a situação por "
        "CRT e modelo. Use no começo de todo atendimento de rejeição."
    ),
    "consultar_sistema": (
        "Consulta o sistema fiscal da empresa (em Delphi): configuração do cliente, como o sistema "
        "monta o XML ou calcula. Use quando a causa ou o impacto puder estar no sistema. Ainda não "
        "integrado: responde 'não disponível'; então escreva 'impacto a confirmar no Delphi'."
    ),
    "consultar_nt": (
        "Situação de uma NT ('NT 2025.002') na data: todas as versões (publicação, status, link "
        "oficial), a versão que vale na data (ou a pedida em `versao`) e o cronograma dela por "
        "alteração, com a situação em HOMOLOGAÇÃO e em PRODUÇÃO (em_vigor, prevista, incerta, "
        "sem_data) e as datas como estão na NT. Use para 'já está em produção?', 'quando entra "
        "em homologação?', 'qual a versão vigente?'."
    ),
    "consultar_leiaute": (
        "Campos do leiaute de uma NT ('NT 2025.002') na versão pedida (ou na que vale na data): "
        "id do campo, tag, descrição, tipo, tamanho, ocorrência, observação, XPath, grupo pai, "
        "versão que definiu o campo e página. `termo`: id do campo ('UB23'), tag ('vDif'), grupo "
        "pai ('UB01', devolve os filhos) ou fim do XPath ('gIBSUF/pIBSUF'). Use antes de "
        "especificar qualquer campo."
    ),
    "comparar_versoes_nt": (
        "O que mudou entre duas versões da mesma NT ('1.60' para '1.61'), calculado em código: "
        "regras e dispositivos criados, alterados (com as palavras que saíram e entraram) e "
        "removidos, e campos do leiaute novos ou alterados (com os atributos antes e depois). "
        "Remoção de campo do leiaute não é detectável pela base (ver `aviso_leiaute`). Use em "
        "todo pedido de impacto de versão nova."
    ),
    "buscar_solucoes_conhecidas": (
        "Soluções já aprovadas por um analista fiscal para chamados anteriores (sintoma, solução, "
        "fontes). `consulta`: o cStat ('1026'), a regra ('UB18-10') ou o sintoma em palavras. "
        "Use no começo de todo atendimento de rejeição ou erro."
    ),
}

_EXECUTORES: dict[str, Callable[[ContextoFerramentas, dict[str, Any]], Awaitable[str]]] = {
    "buscar_legislacao": _buscar_legislacao,
    "obter_dispositivo": _obter_dispositivo,
    "historico_versoes": _historico_versoes,
    "consultar_obrigatoriedade": _consultar_obrigatoriedade,
    "consultar_tabela": _consultar_tabela,
    "analisar_xml": _analisar_xml,
    "consultar_nt": _consultar_nt,
    "calcular_tributos": _calcular_tributos,
    "explicar_rejeicao": _explicar_rejeicao,
    "consultar_sistema": _consultar_sistema,
    "consultar_leiaute": _consultar_leiaute,
    "comparar_versoes_nt": _comparar_versoes_nt,
    "buscar_solucoes_conhecidas": _buscar_solucoes_conhecidas,
}


def criar_ferramentas(ctx: ContextoFerramentas) -> list[Ferramenta]:
    def ligar(nome: str) -> Callable[[dict[str, Any]], Awaitable[str]]:
        executor = _EXECUTORES[nome]

        async def executar(entrada: dict[str, Any]) -> str:
            return await executor(ctx, entrada)

        return executar

    return [Ferramenta(n, DESCRICOES[n], SCHEMAS[n], ligar(n)) for n in SCHEMAS]
