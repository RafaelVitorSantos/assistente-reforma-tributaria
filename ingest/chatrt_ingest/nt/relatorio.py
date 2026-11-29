"""Relatórios de NT: diferenças por versão (criadas, alteradas, removidas), a partir de
nt_diferenca — a mesma tabela alimenta o diff do explorador de fontes —, e a comparação
heurística × leiaute do grupo IBSCBS."""

from __future__ import annotations

import re

from sqlalchemy import Engine, text

from chatrt_ingest.fontes.portal_nfe import chave_versao
from chatrt_ingest.nt.vigencia_nt import (
    XPATH_IBSCBS,
    campo_da_regra,
    grupo_ibscbs,
    grupo_ibscbs_heuristica,
)
from chatrt_ingest.parsers.nt_pdf import CampoNT, RegraNT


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


def relatorio_grupo_ibscbs(
    numero: str,
    versao: str,
    regras: list[RegraNT],
    leiaute: list[CampoNT],
    anteriores: set[str] | None = None,
) -> str:
    """Compara a heurística antiga do 'grupo IBSCBS' (código >= UB12 ou texto cita IBSCBS) com o
    mapeamento campo -> XPath do leiaute da NT. Só o grupo IBSCBS decide o 'nao_aplicavel' do CRT 4
    (MEI; NT 2026.005, seção 2.3)."""
    por_id = {c.id: c for c in leiaute}
    xpaths = {c.id: c.xpath for c in leiaute}
    linhas: list[tuple[str, str, str, str, bool, bool | None, str]] = []
    for r in regras:
        campo = campo_da_regra(r)
        c = por_id.get(campo)
        h = grupo_ibscbs_heuristica(r)
        lei = grupo_ibscbs(r, xpaths)
        m = re.match(r"UB(\d+)", r.codigo)
        motivo = (
            "código >= UB12"
            if m and int(m.group(1)) >= 12
            else ("texto cita IBSCBS" if "IBSCBS" in r.texto else "-")
        )
        linhas.append(
            (r.codigo, campo, c.campo if c else "-", (c.xpath or "-") if c else "-", h, lei, motivo)
        )
    diverg = [x for x in linhas if x[4] != bool(x[5])]
    fmt = {True: "sim", False: "não", None: "fora do leiaute"}
    out = [
        f"# NT {numero} v{versao}: grupo IBSCBS — heurística × leiaute",
        "",
        "Gerado por `python -m chatrt_ingest relatorio-ibscbs`. "
        "O grupo IBSCBS decide uma única coisa: "
        "o CRT 4 (MEI) fica `nao_aplicavel` nas regras do grupo, porque a NT 2026.005 (seção 2.3) "
        "dispensa o MEI de informar o grupo. Antes, o grupo era inferido pelo código da regra "
        '(UB12 em diante) ou pela menção a "IBSCBS" no texto. Agora vem do leiaute da própria NT: '
        f"a regra pertence ao grupo se o XPath do seu campo está sob `{XPATH_IBSCBS}`.",
        "",
        "| | regras |",
        "|---|---:|",
        f"| total | {len(linhas)} |",
        f"| as duas dizem que é do grupo | {sum(1 for x in linhas if x[4] and x[5])} |",
        f"| as duas dizem que não é | {sum(1 for x in linhas if not x[4] and x[5] is False)} |",
        f"| heurística sim, leiaute não | {sum(1 for x in linhas if x[4] and x[5] is False)} |",
        f"| heurística não, leiaute sim | {sum(1 for x in linhas if not x[4] and x[5])} |",
        f"| campo fora do leiaute da NT | {sum(1 for x in linhas if x[5] is None)} |",
        "",
        "Campo fora do leiaute: o campo da regra é do leiaute geral da NF-e (MOC) e não aparece "
        'nas tabelas desta NT; não é do grupo IBSCBS (criado pela NT), então conta como "não".',
        "",
        f"## Divergências ({len(diverg)})",
        "",
    ]
    if diverg:
        out += [
            "| regra | campo | tag | XPath (leiaute) | heurística | leiaute | por que a heurística "
            "disse sim/não |",
            "|---|---|---|---|---|---|---|",
        ]
        out += [
            f"| {cod} | {campo} | {tag} | `{xp}` | {fmt[h]} | {fmt[lei]} | {mot} |"
            for cod, campo, tag, xp, h, lei, mot in diverg
        ]
    else:
        out.append("Nenhuma.")
    if anteriores is not None:
        no_grupo = {x[0] for x in linhas if x[5]}
        saem = sorted(anteriores - no_grupo)
        entram = sorted(no_grupo - anteriores)
        out += [
            "",
            "## Efeito sobre a ingestão anterior (heurística)",
            "",
            f"Na base, antes da troca, {len(anteriores)} regras desta versão tinham CRT 4 "
            "`nao_aplicavel` pela heurística.",
            "",
            f"- Deixam de ser `nao_aplicavel` para o CRT 4 ({len(saem)}): "
            + (", ".join(saem) or "nenhuma")
            + ". Voltam ao padrão do CRT 4 (`implementacao_futura`).",
            f"- Estão no grupo pelo leiaute mas não tinham `nao_aplicavel` ({len(entram)}): "
            + (", ".join(entram) or "nenhuma")
            + ". Se forem as regras com coluna Modelo vazia, continuam `incerta` em todas as "
            "linhas: a dúvida sobre o modelo vem antes do grupo.",
        ]
    out += [
        "",
        "## Todas as regras",
        "",
        "| regra | campo | XPath (leiaute) | heurística | leiaute |",
        "|---|---|---|---|---|",
    ]
    out += [
        f"| {cod} | {campo} | `{xp}` | {fmt[h]} | {fmt[lei]} |"
        for cod, campo, _tag, xp, h, lei, _m in linhas
    ]
    return "\n".join(out) + "\n"
