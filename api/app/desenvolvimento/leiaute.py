"""Leiaute e comparação de versões de NT, em código (sem LLM).

Leiaute (`nt_campo`): cada versão de uma NT reimprime só os grupos que ela muda. Por isso o leiaute
"de uma versão" é, para cada campo, a última definição publicada até aquela versão (inclusive).
Consequência: a base não sabe dizer se um campo foi REMOVIDO; quando um campo some da versão
seguinte, ele pode só não ter sido reimpresso. A comparação diz isso em vez de afirmar remoção.

Regras e demais dispositivos (`trecho`): cada versão tem o texto completo das regras, então a
comparação é dispositivo a dispositivo (criado, alterado, removido), como em `GET /fontes/diff`,
mais as palavras que entraram e saíram em cada regra alterada.
"""

from __future__ import annotations

import difflib
from datetime import date
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

ATRIBUTOS = (
    "campo",
    "descricao",
    "elemento",
    "pai",
    "tipo",
    "ocorrencia",
    "tamanho",
    "observacao",
    "xpath",
)
MAX_CAMPOS = 40
MAX_DIFERENCAS = 80
MAX_TEXTO = 1500
MAX_PEDACOS = 12
AVISO_REMOCAO = (
    "a base não detecta remoção de campo do leiaute: cada versão reimprime só os grupos que muda. "
    "Para confirmar se um campo saiu, confira o leiaute completo na NT"
)

_SQL_VERSOES = """
    SELECT id, versao, status, data_publicacao, vigencia_inicio, url_oficial
    FROM documento_fonte
    WHERE tipo = 'nt' AND identificador = :i AND NOT somente_metadados
    ORDER BY data_publicacao NULLS FIRST, id
"""

# para cada campo, a definição da versão mais recente entre as passadas (ordem em :ids)
_SQL_LEIAUTE_EFETIVO = """
    SELECT DISTINCT ON (c.id_campo) c.documento_id, c.id_campo, c.numero, c.campo, c.descricao,
           c.elemento, c.pai, c.tipo, c.ocorrencia, c.tamanho, c.observacao, c.xpath, c.pagina
    FROM nt_campo c
    WHERE c.documento_id = ANY(CAST(:ids AS bigint[]))
    ORDER BY c.id_campo, array_position(CAST(:ids AS bigint[]), c.documento_id) DESC
"""

_SQL_DIFF_DISPOSITIVOS = """
    WITH a AS (SELECT chave_dispositivo AS chave, id, caminho_hierarquico, texto, ordem
               FROM trecho WHERE documento_id = :de AND busca_padrao),
         b AS (SELECT chave_dispositivo AS chave, id, caminho_hierarquico, texto, ordem
               FROM trecho WHERE documento_id = :para AND busca_padrao)
    SELECT coalesce(b.chave, a.chave) AS chave,
           coalesce(b.caminho_hierarquico, a.caminho_hierarquico) AS dispositivo,
           CASE WHEN a.id IS NULL THEN 'criado' WHEN b.id IS NULL THEN 'removido'
                ELSE 'alterado' END AS tipo,
           a.id AS id_anterior, a.texto AS texto_anterior, b.id AS id_novo, b.texto AS texto_novo
    FROM a FULL JOIN b ON a.chave = b.chave
    WHERE a.id IS NULL OR b.id IS NULL OR a.texto IS DISTINCT FROM b.texto
    ORDER BY coalesce(b.ordem, a.ordem), 1
"""

# o cronograma muda em toda versão e não é dispositivo (consulte com consultar_nt)
_FORA_DA_COMPARACAO = {"cronograma"}


def _limpo(v: str | None) -> str | None:
    """Espaços do PDF normalizados: quebra de linha diferente não é mudança de leiaute."""
    return " ".join(v.split()) if v else None


def _cortar(t: str | None, limite: int = MAX_TEXTO) -> str | None:
    if t is None or len(t) <= limite:
        return t
    return t[:limite] + " […]"


def mudancas_no_texto(antes: str, depois: str) -> dict[str, list[str]]:
    """Pedaços de texto que saíram e entraram, por palavras (difflib, determinístico)."""
    a, b = antes.split(), depois.split()
    saiu: list[str] = []
    entrou: list[str] = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if op in ("replace", "delete"):
            saiu.append(" ".join(a[i1:i2]))
        if op in ("replace", "insert"):
            entrou.append(" ".join(b[j1:j2]))
    return {
        "saiu": [_cortar(x, 300) or "" for x in saiu[:MAX_PEDACOS]],
        "entrou": [_cortar(x, 300) or "" for x in entrou[:MAX_PEDACOS]],
    }


def comparar_campos(
    antes: dict[str, dict[str, Any]], depois: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    """Campos novos e alterados entre dois leiautes efetivos (id_campo → definição)."""
    saida: list[dict[str, Any]] = []
    for id_campo, novo in depois.items():
        velho = antes.get(id_campo)
        if velho is None:
            saida.append({"tipo": "criado", **_campo(novo)})
            continue
        alterados = {
            a: {"antes": velho.get(a), "depois": novo.get(a)}
            for a in ATRIBUTOS
            if _limpo(velho.get(a)) != _limpo(novo.get(a))
        }
        if alterados:
            saida.append({"tipo": "alterado", **_campo(novo), "alteracoes": alterados})
    return sorted(saida, key=lambda c: (c.get("numero") or "", c["id_campo"]))


def _campo(c: dict[str, Any]) -> dict[str, Any]:
    return {
        "id_campo": c["id_campo"],
        "numero": c.get("numero"),
        "campo": c.get("campo"),
        "descricao": _cortar(c.get("descricao"), 400),
        "elemento": c.get("elemento"),
        "pai": c.get("pai"),
        "tipo_dado": c.get("tipo"),
        "ocorrencia": c.get("ocorrencia"),
        "tamanho": c.get("tamanho"),
        "observacao": _cortar(c.get("observacao"), 600),
        "xpath": c.get("xpath"),
        "documento_id": c["documento_id"],
        "versao_da_definicao": c.get("versao_da_definicao"),
        "pagina": c.get("pagina"),
    }


async def _versoes(s: AsyncSession, identificador: str) -> list[Any]:
    return list((await s.execute(text(_SQL_VERSOES), {"i": identificador})).all())


async def _leiaute_efetivo(s: AsyncSession, docs: list[Any]) -> dict[str, dict[str, Any]]:
    ids = [d.id for d in docs]
    versao = {d.id: d.versao for d in docs}
    linhas = await s.execute(text(_SQL_LEIAUTE_EFETIVO), {"ids": ids})
    return {
        r.id_campo: {**dict(r._mapping), "versao_da_definicao": versao[r.documento_id]}
        for r in linhas
    }


def _escolher(docs: list[Any], versao: str | None, data_ref: date) -> Any | None:
    if versao:
        return next((d for d in docs if d.versao == versao), None)
    publicadas = [d for d in docs if d.data_publicacao is None or d.data_publicacao <= data_ref]
    return publicadas[-1] if publicadas else None


def _doc(d: Any) -> dict[str, Any]:
    return {
        "documento_id": d.id,
        "versao": d.versao,
        "publicacao": d.data_publicacao,
        "status": d.status,
        "url_oficial": d.url_oficial,
    }


def _casa(c: dict[str, Any], termo: str) -> bool:
    t = termo.strip().lower()
    if c["id_campo"].lower() == t or (c.get("campo") or "").lower() == t:
        return True
    if (c.get("pai") or "").lower() == t:  # filhos de um grupo ("UB01")
        return True
    xp = (c.get("xpath") or "").lower()
    return "/" in t and xp.endswith(t if t.startswith("/") else "/" + t)


async def consultar_leiaute(
    s: AsyncSession, identificador: str, termo: str, data_ref: date, versao: str | None = None
) -> dict[str, Any]:
    """Campos do leiaute que casam com o termo (id do campo, tag, grupo pai ou fim do XPath)."""
    docs = await _versoes(s, identificador)
    if not docs:
        return {"erro": f"NT não está na base: {identificador}"}
    escolhido = _escolher(docs, versao, data_ref)
    if escolhido is None:
        return {
            "erro": (
                f"versão {versao} da {identificador} não está na base"
                if versao
                else "nenhuma versão desta NT tinha sido publicada até a data de referência"
            ),
            "versoes": [d.versao for d in docs],
        }
    ate = docs[: docs.index(escolhido) + 1]
    leiaute = await _leiaute_efetivo(s, ate)
    achados = [c for c in leiaute.values() if _casa(c, termo)]
    achados.sort(key=lambda c: (c.get("numero") or "", c["id_campo"]))
    return {
        "identificador": identificador,
        "versao_consultada": _doc(escolhido),
        "criterio": "última definição de cada campo publicada até a versão consultada",
        "total": len(achados),
        "campos": [_campo(c) for c in achados[:MAX_CAMPOS]],
        **({"truncado": True} if len(achados) > MAX_CAMPOS else {}),
        **(
            {"aviso": "nenhum campo com esse id, tag, grupo ou XPath no leiaute desta NT"}
            if not achados
            else {}
        ),
    }


async def comparar_versoes(
    s: AsyncSession, identificador: str, de: str, para: str
) -> dict[str, Any]:
    """O que mudou de `de` para `para`: regras/dispositivos e campos do leiaute."""
    docs = await _versoes(s, identificador)
    if not docs:
        return {"erro": f"NT não está na base: {identificador}"}
    por_versao = {d.versao: d for d in docs}
    faltam = [v for v in (de, para) if v not in por_versao]
    if faltam:
        return {
            "erro": f"versão não está na base: {', '.join(faltam)}",
            "versoes": [d.versao for d in docs],
        }
    d_de, d_para = por_versao[de], por_versao[para]
    if docs.index(d_de) >= docs.index(d_para):
        return {"erro": "`de` deve ser uma versão anterior a `para`"}

    linhas = [
        r
        for r in await s.execute(text(_SQL_DIFF_DISPOSITIVOS), {"de": d_de.id, "para": d_para.id})
        if r.chave not in _FORA_DA_COMPARACAO
    ]
    dispositivos: list[dict[str, Any]] = []
    for r in linhas[:MAX_DIFERENCAS]:
        item: dict[str, Any] = {
            "tipo": r.tipo,
            "dispositivo": r.dispositivo,
            "trecho_id_anterior": r.id_anterior,
            "trecho_id_novo": r.id_novo,
        }
        if r.tipo == "alterado":
            item["mudancas"] = mudancas_no_texto(r.texto_anterior or "", r.texto_novo or "")
            item["texto_novo"] = _cortar(r.texto_novo)
        elif r.tipo == "criado":
            item["texto_novo"] = _cortar(r.texto_novo)
        else:
            item["texto_anterior"] = _cortar(r.texto_anterior)
        dispositivos.append(item)

    i_de, i_para = docs.index(d_de), docs.index(d_para)
    campos = comparar_campos(
        await _leiaute_efetivo(s, docs[: i_de + 1]), await _leiaute_efetivo(s, docs[: i_para + 1])
    )
    contagem = {
        "dispositivos": {
            t: sum(1 for r in linhas if r.tipo == t) for t in ("criado", "alterado", "removido")
        },
        "campos": {t: sum(1 for c in campos if c["tipo"] == t) for t in ("criado", "alterado")},
    }
    return {
        "identificador": identificador,
        "de": _doc(d_de),
        "para": _doc(d_para),
        "versoes_no_intervalo": [d.versao for d in docs[i_de + 1 : i_para + 1]],
        "contagem": contagem,
        "dispositivos": dispositivos,
        "campos": campos[:MAX_CAMPOS],
        **({"truncado": True} if len(linhas) > MAX_DIFERENCAS or len(campos) > MAX_CAMPOS else {}),
        "aviso_leiaute": AVISO_REMOCAO,
    }
