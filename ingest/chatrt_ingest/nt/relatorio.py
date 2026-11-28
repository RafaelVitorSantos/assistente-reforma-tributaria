"""Relatório de diferenças por versão de uma NT (criadas, alteradas, removidas), a partir de
nt_diferenca. A mesma tabela alimenta o diff do explorador de fontes."""

from __future__ import annotations

from sqlalchemy import Engine, text

from chatrt_ingest.fontes.portal_nfe import chave_versao


def relatorio_diferencas(engine: Engine, identificador: str, escopo: str) -> str:
    with engine.connect() as c:
        versoes = c.execute(
            text("""
            SELECT d.id, d.versao, d.data_publicacao, d.vigencia_inicio AS producao, d.status,
                   (d.metadados->>'regras')::int AS regras, d.metadados->>'producao_fonte' AS fonte
            FROM documento_fonte d WHERE d.identificador = :i AND d.escopo = :e AND d.tipo = 'nt'
        """),
            {"i": identificador, "e": escopo},
        ).all()
        difs = c.execute(
            text("""
            SELECT nd.documento_id, nd.tipo, nd.codigo FROM nt_diferenca nd
            JOIN documento_fonte d ON d.id = nd.documento_id
            WHERE d.identificador = :i AND d.escopo = :e ORDER BY nd.codigo
        """),
            {"i": identificador, "e": escopo},
        ).all()
    versoes = sorted(versoes, key=lambda v: chave_versao(v.versao))
    por_doc: dict[int, dict[str, list[str]]] = {}
    for d in difs:
        por_doc.setdefault(d.documento_id, {}).setdefault(d.tipo, []).append(d.codigo)
    linhas = [
        f"# {identificador} ({escopo}) — diferenças por versão",
        "",
        "Gerado por `python -m chatrt_ingest relatorio-nt`. Regras removidas não somem: a vigência",
        "delas é encerrada na data de produção da versão que as removeu (ADR 0006).",
        "",
        "| versão | publicação | produção da versão | regras | criadas | alteradas | removidas |",
        "|---|---|---|---|---|---|---|",
    ]
    for v in versoes:
        t = por_doc.get(v.id, {})
        prod = f"{v.producao}" + ("" if (v.fonte or "") == "cronograma" else " ¹")
        linhas.append(
            f"| {v.versao}{' (vigente)' if v.status == 'ativo' else ''} "
            f"| {v.data_publicacao} | {prod} "
            f"| {v.regras} | {len(t.get('criada', []))} | {len(t.get('alterada', []))} "
            f"| {len(t.get('removida', []))} |"
        )
    linhas += [
        "",
        "¹ versão sem data de produção no próprio cronograma: usa a data de publicação.",
        "",
        '**Atenção:** "alterada" significa que o texto EXTRAÍDO do PDF mudou. A contagem inclui',
        "alterações reais e ruído de extração (ex.: uma nota de seção anexada à última regra da",
        "tabela em uma versão e não na outra). Confira o texto antes de concluir que mudou.",
        "",
    ]
    for v in versoes:
        t = por_doc.get(v.id, {})
        if not t:
            continue
        linhas.append(f"## v{v.versao}")
        for tipo in ("criada", "alterada", "removida"):
            if t.get(tipo):
                linhas.append(f"- **{tipo}s ({len(t[tipo])}):** " + ", ".join(t[tipo]))
        linhas.append("")
    return chr(10).join(linhas)
