"""Tabelas do IT 2025.002: CST, cClassTrib e cCredPres (docs/fontes-oficiais.md, ADR 0013).

- Documento citável: o PDF do Informe Técnico 2025.002, versão vigente no Portal NF-e
  (`documento_fonte` tipo 'tabela'), com as seções do PDF como trechos.
- Linhas: JSON (CST/cClassTrib) e HTML (cCredPres) do Portal DF-e da SVRS, ligadas à versão do IT.
  Cada código vira um trecho citável (`tabela_linha`, vigência = vigência do código) e uma linha em
  `tabela_codigo` (consulta estruturada da ferramenta `consultar_tabela`).
- CHECAGEM DE DATA: a maior `DthPublicacao` do JSON tem de ser igual à data de publicação do IT. Se
  não for, a ingestão para e registra a divergência (as tabelas da SVRS e o PDF podem estar em
  versões diferentes).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date
from typing import Any

from app.logging_config import mascarar
from sqlalchemy import Connection, Engine, text

from chatrt_ingest.fontes.portal_nfe import ItemPortal
from chatrt_ingest.parsers.nt_pdf import extrair_secoes
from chatrt_ingest.parsers.svrs import (
    CClassTrib,
    CredPres,
    Cst,
    classificacao_tributaria,
    credito_presumido,
    publicacao_mais_recente,
)

IDENTIFICADOR = "IT 2025.002"
ORGAO = "ENCAT / Portal Nacional da NF-e (tabelas: Portal DF-e SVRS)"
URL_SVRS_CLASSIFICACAO = "https://dfe-portal.svrs.rs.gov.br/DFE/ClassificacaoTributaria"
URL_SVRS_CREDITO = "https://dfe-portal.svrs.rs.gov.br/DFE/TabelaCreditoPresumido"
_RX_ANCORA = re.compile(r"lcp214\.htm#(art[0-9a-z-]+)", re.I)
_DFE = {
    "IndNfe": "NF-e",
    "IndNfce": "NFC-e",
    "IndCte": "CT-e",
    "IndCteos": "CT-e OS",
    "IndBpe": "BP-e",
    "IndNf3e": "NF3e",
    "IndNfcom": "NFCom",
    "IndNfse": "NFS-e",
    "IndNfag": "NFAg",
    "IndNfgas": "NFGas",
    "IndNfabi": "NF-e ABI",
    "IndDere": "DeRE",
}


class ChecagemDeData(ValueError):
    """A data das tabelas da SVRS não bate com a do IT."""


@dataclass
class ResumoTabelas:
    versao: str = ""
    documento_id: int | None = None
    cst: int = 0
    cclasstrib: int = 0
    ccredpres: int = 0
    secoes: int = 0
    ligadas_a_lei: int = 0
    pulado: bool = False
    avisos: list[str] = field(default_factory=list)


def _br(d: date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else "sem data"


def _vigencia(inicio: date | None, fim: date | None) -> tuple[date | None, date | None]:
    if inicio and fim and fim <= inicio:
        return inicio, None  # fim inválido na fonte: não encerra
    return inicio, fim


def _texto_cst(x: Cst) -> str:
    ind = [k[3:] for k, v in x.atributos.items() if k.startswith("Ind") and v is True]
    return (
        f"CST {x.codigo} — {x.descricao}. Indicadores: {', '.join(ind) or 'nenhum'}. "
        f"Vigência desde {_br(x.inicio)}" + (f" até {_br(x.fim)}" if x.fim else "") + "."
    )


def _texto_cclasstrib(x: CClassTrib, nome_cst: str) -> str:
    a = x.atributos
    dfes = [nome for k, nome in _DFE.items() if a.get(k)]
    partes = [
        f"cClassTrib {x.codigo} — {x.descricao}",
        f"CST {x.cst} ({nome_cst})",
        f"redução IBS {a.get('PercRedIbs', 0)}%, CBS {a.get('PercRedCbs', 0)}%",
        f"documentos: {', '.join(dfes) or 'nenhum'}",
        f"vigência desde {_br(x.inicio)}" + (f" até {_br(x.fim)}" if x.fim else ""),
    ]
    if x.url_legislacao:
        partes.append(f"legislação: {x.url_legislacao}")
    return "; ".join(partes) + "."


def _texto_credpres(x: CredPres) -> str:
    ind = ", ".join(f"{k}: {'sim' if v else 'não'}" for k, v in x.indicadores.items())
    vig = "; ".join(
        f"{t}: "
        + ("aplicável, " if x.aplicavel.get(t) else "não aplicável")
        + (
            f"vigência desde {_br(x.vigencias[t][0])}"
            + (f" até {_br(x.vigencias[t][1])}" if x.vigencias[t][1] else "")
            if t in x.vigencias
            else ""
        )
        for t in ("IBS", "CBS")
    )
    return f"cCredPres {x.codigo} — {x.descricao} Indicadores: {ind}. {vig}."


def _ancora(url: str | None) -> str | None:
    m = _RX_ANCORA.search(url or "")
    return m.group(1).lower() if m else None


def ingerir_tabelas(
    engine: Engine,
    item: ItemPortal,
    pdf: bytes,
    pagina_classificacao: str,
    pagina_credito: str,
    *,
    forcar: bool = False,
) -> ResumoTabelas:
    resumo = ResumoTabelas(versao=item.versao)
    csts, classes = classificacao_tributaria(pagina_classificacao)
    creditos = credito_presumido(pagina_credito)
    pub_json = publicacao_mais_recente(csts, classes)
    with engine.begin() as conn:
        log_id = int(
            conn.execute(
                text("""INSERT INTO ingestao_log (origem, fonte, url) VALUES ('manual', :f, :u)
                RETURNING id"""),
                {"f": f"portal_nfe:{IDENTIFICADOR}", "u": item.url},
            ).scalar_one()
        )
    try:
        if item.publicacao is None or pub_json != item.publicacao:
            raise ChecagemDeData(
                f"checagem de data falhou: maior DthPublicacao do JSON da SVRS = {pub_json}, "
                f"publicação do {IDENTIFICADOR} v{item.versao} = {item.publicacao}"
            )
        # hash do CONTEÚDO interpretado, não do HTML bruto: a página da SVRS muda a cada acesso
        # (tokens, horários) e fazia o coletor "ver novidade" e reingerir todo dia (ADR 0023)
        conteudo = json.dumps(
            [
                [asdict(x) for x in csts],
                [asdict(x) for x in classes],
                [asdict(x) for x in creditos],
            ],
            sort_keys=True,
            default=str,
            ensure_ascii=False,
        )
        h = hashlib.sha256(pdf + conteudo.encode()).hexdigest()
        with engine.begin() as conn:
            existente = conn.execute(
                text(
                    "SELECT id FROM documento_fonte WHERE identificador = :i AND hash_conteudo = :h"
                ),
                {"i": IDENTIFICADOR, "h": h},
            ).first()
            if existente and not forcar:
                resumo.pulado = True
                resumo.documento_id = int(existente.id)
            else:
                _apagar_versao(conn, item.versao)
                resumo.documento_id = _gravar(
                    conn, item, pdf, h, csts, classes, creditos, resumo, pub_json
                )
        with engine.begin() as conn:
            conn.execute(
                text("""UPDATE ingestao_log SET status = 'sucesso', finalizado_em = now(),
                detalhes = CAST(:d AS jsonb), documento_id = :doc WHERE id = :id"""),
                {
                    "id": log_id,
                    "doc": resumo.documento_id,
                    "d": json.dumps(resumo.__dict__, ensure_ascii=False, default=str),
                },
            )
        return resumo
    except Exception as exc:
        with engine.begin() as conn:
            conn.execute(
                text("""UPDATE ingestao_log SET status = 'falha', finalizado_em = now(),
                mensagem = :m WHERE id = :id"""),
                {"id": log_id, "m": mascarar(f"{type(exc).__name__}: {exc}")[:2000]},
            )
        raise


_APAGAR_VERSAO = (
    """DELETE FROM tabela_codigo WHERE documento_id IN
       (SELECT id FROM documento_fonte WHERE identificador = :i AND versao = :v)""",
    """DELETE FROM trecho WHERE documento_id IN
       (SELECT id FROM documento_fonte WHERE identificador = :i AND versao = :v)""",
    "DELETE FROM documento_fonte WHERE identificador = :i AND versao = :v",
)


_REFERENCIADA = """
    SELECT 1 FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
    WHERE d.identificador = :i AND d.versao = :v
      AND (EXISTS (SELECT 1 FROM recuperacao r WHERE r.trecho_id = t.id)
           OR EXISTS (SELECT 1 FROM citacao c WHERE c.trecho_id = t.id))
    LIMIT 1
"""

_ARQUIVAR_VERSAO = (
    # o histórico do chat (recuperacao, citacao) aponta para estes trechos: ficam, fora da busca
    """DELETE FROM tabela_codigo WHERE documento_id IN
       (SELECT id FROM documento_fonte WHERE identificador = :i AND versao = :v)""",
    """UPDATE trecho SET embedding = NULL, embedding_modelo = NULL WHERE documento_id IN
       (SELECT id FROM documento_fonte WHERE identificador = :i AND versao = :v)""",
    """UPDATE documento_fonte SET status = 'substituido',
       versao = versao || '~' || to_char(now(), 'YYYYMMDDHH24MISS')
       WHERE identificador = :i AND versao = :v""",
)


def _apagar_versao(conn: Connection, versao: str) -> None:
    """Substitui a versão: apaga, ou arquiva quando conversas já citaram os trechos dela."""
    p = {"i": IDENTIFICADOR, "v": versao}
    referenciada = conn.execute(text(_REFERENCIADA), p).first() is not None
    for sql in _ARQUIVAR_VERSAO if referenciada else _APAGAR_VERSAO:
        conn.execute(text(sql), p)


def _trecho(
    conn: Connection,
    doc_id: int,
    chave: str,
    caminho: str,
    tipo: str,
    ordem: int,
    texto: str,
    inicio: date,
    fim: date | None,
    meta: dict[str, Any],
) -> int:
    return int(
        conn.execute(
            text("""INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico,
                tipo_trecho, ordem, contexto, texto, vigencia_inicio, vigencia_fim, metadados)
            VALUES (:d, :c, :cam, :t, :o, :ctx, :tx, :vi, :vf, CAST(:m AS jsonb)) RETURNING id"""),
            {
                "d": doc_id,
                "c": chave,
                "cam": f"{IDENTIFICADOR} > {caminho}",
                "t": tipo,
                "o": ordem,
                "ctx": f"{IDENTIFICADOR}: tabelas CST, cClassTrib e cCredPres",
                "tx": texto,
                "vi": inicio,
                "vf": fim,
                "m": json.dumps(meta, ensure_ascii=False, default=str),
            },
        ).scalar_one()
    )


def _gravar(
    conn: Connection,
    item: ItemPortal,
    pdf: bytes,
    h: str,
    csts: list[Cst],
    classes: list[CClassTrib],
    creditos: list[CredPres],
    resumo: ResumoTabelas,
    pub_json: date | None,
) -> int:
    pub = item.publicacao
    if pub is None:
        raise ChecagemDeData(f"{IDENTIFICADOR} v{item.versao}: sem data de publicação")
    doc_id = int(
        conn.execute(
            text("""INSERT INTO documento_fonte (tipo, identificador, versao, titulo, orgao,
                url_oficial, data_publicacao, vigencia_inicio, hash_conteudo, status, metadados)
            VALUES ('tabela', :i, :v, :t, :o, :u, :p, :p, :h, 'ativo', CAST(:m AS jsonb))
            RETURNING id"""),
            {
                "i": IDENTIFICADOR,
                "v": item.versao,
                "t": item.titulo,
                "o": ORGAO,
                "u": item.url,
                "p": pub,
                "h": h,
                "m": json.dumps(
                    {
                        "svrs": [URL_SVRS_CLASSIFICACAO, URL_SVRS_CREDITO],
                        "checagem_de_data": f"DthPublicacao máx. do JSON = {pub_json} = publicação "
                        f"do IT v{item.versao}",
                    },
                    ensure_ascii=False,
                ),
            },
        ).scalar_one()
    )
    conn.execute(
        text("""UPDATE documento_fonte SET status = 'substituido'
        WHERE identificador = :i AND id <> :d"""),
        {"i": IDENTIFICADOR, "d": doc_id},
    )
    # seções do PDF (documento citável)
    for i, s in enumerate(extrair_secoes(pdf)):
        _trecho(
            conn,
            doc_id,
            f"secao:{s.numero}",
            f"{s.numero} {s.titulo}",
            "secao",
            i,
            f"{s.numero} {s.titulo}\n{s.texto}".strip(),
            pub,
            None,
            {"paginas": [s.pagina_inicio, s.pagina_fim]},
        )
        resumo.secoes += 1
    lei = {
        x.chave: x.id
        for x in conn.execute(
            text("""SELECT DISTINCT t.chave_dispositivo AS chave, d.id FROM trecho t
            JOIN documento_fonte d ON d.id = t.documento_id
            WHERE d.identificador = 'LC 214/2025' AND d.status = 'ativo'
              AND t.chave_dispositivo ~ '^art[0-9a-z-]+$'""")
        )
    }
    nome_cst = {x.codigo: x.descricao for x in csts}
    linhas: list[dict[str, Any]] = []
    base = 1000
    for k, x in enumerate(csts):
        ini, fim = _vigencia(x.inicio, x.fim)
        t = _trecho(
            conn,
            doc_id,
            f"cst:{x.codigo}",
            f"CST {x.codigo}",
            "tabela_linha",
            base + k,
            _texto_cst(x),
            ini or pub,
            fim,
            {"tabela": "cst", "publicacao": x.publicacao},
        )
        linhas.append(
            {
                "t": t,
                "tab": "cst",
                "c": x.codigo,
                "trib": None,
                "desc": x.descricao,
                "vi": ini,
                "vf": fim,
                "a": x.atributos,
                "u": None,
                "ch": None,
            }
        )
    for k, cl in enumerate(classes):
        ini, fim = _vigencia(cl.inicio, cl.fim)
        ancora = _ancora(cl.url_legislacao)
        t = _trecho(
            conn,
            doc_id,
            f"cclasstrib:{cl.codigo}",
            f"cClassTrib {cl.codigo}",
            "tabela_linha",
            2000 + k,
            _texto_cclasstrib(cl, nome_cst.get(cl.cst, "")),
            ini or pub,
            fim,
            {
                "tabela": "cclasstrib",
                "cst": cl.cst,
                "publicacao": cl.publicacao,
                "dispositivo": ancora,
            },
        )
        if ancora and ancora in lei:
            resumo.ligadas_a_lei += 1
        elif cl.url_legislacao:
            resumo.avisos.append(
                f"cClassTrib {cl.codigo}: link sem dispositivo na base ({cl.url_legislacao})"
            )
        linhas.append(
            {
                "t": t,
                "tab": "cclasstrib",
                "c": cl.codigo,
                "trib": None,
                "desc": cl.descricao,
                "vi": ini,
                "vf": fim,
                "a": cl.atributos,
                "u": cl.url_legislacao,
                "ch": ancora if ancora in lei else None,
            }
        )
    for k, cp in enumerate(creditos):
        inicios = [v[0] for v in cp.vigencias.values() if v[0]]
        t = _trecho(
            conn,
            doc_id,
            f"ccredpres:{cp.codigo}",
            f"cCredPres {cp.codigo}",
            "tabela_linha",
            3000 + k,
            _texto_credpres(cp),
            min(inicios, default=pub),
            None,
            {"tabela": "ccredpres"},
        )
        for tributo in ("IBS", "CBS"):
            if not cp.aplicavel.get(tributo):
                continue
            ini, fim = _vigencia(*cp.vigencias.get(tributo, (None, None)))
            linhas.append(
                {
                    "t": t,
                    "tab": "ccredpres",
                    "c": cp.codigo,
                    "trib": tributo,
                    "desc": cp.descricao,
                    "vi": ini,
                    "vf": fim,
                    "a": {"indicadores": cp.indicadores, "aplicavel": cp.aplicavel},
                    "u": None,
                    "ch": None,
                }
            )
    conn.execute(
        text("""INSERT INTO tabela_codigo (documento_id, trecho_id, tabela, codigo, tributo,
            descricao, vigencia_inicio, vigencia_fim, atributos, dispositivo_url,
            dispositivo_chave)
        VALUES (:d, :t, :tab, :c, :trib, :desc, :vi, :vf, CAST(:a AS jsonb), :u, :ch)"""),
        [
            {**x, "d": doc_id, "a": json.dumps(x["a"], ensure_ascii=False, default=str)}
            for x in linhas
        ],
    )
    resumo.cst, resumo.cclasstrib, resumo.ccredpres = len(csts), len(classes), len(creditos)
    return doc_id


def consultar(conn: Connection, tabela: str, codigo: str, data_ref: date) -> list[dict[str, Any]]:
    """Linhas vigentes em `data_ref` (consulta da ferramenta `consultar_tabela`). Linha sem início
    de vigência (ex.: cCredPres 8, IBS "não informado") volta com `situacao = 'incerta'`."""
    return [
        dict(r._mapping)
        for r in conn.execute(
            text("""SELECT tc.tabela, tc.codigo, tc.tributo, tc.descricao, tc.vigencia_inicio,
                tc.vigencia_fim, tc.atributos, tc.dispositivo_chave, tc.trecho_id,
                CASE WHEN tc.vigencia_inicio IS NULL THEN 'incerta' ELSE 'definida' END AS situacao
            FROM tabela_codigo tc JOIN documento_fonte d ON d.id = tc.documento_id
            WHERE d.status = 'ativo' AND tc.tabela = :t AND tc.codigo = :c
              AND (tc.vigencia_inicio IS NULL OR tc.vigencia @> CAST(:d AS date))
            ORDER BY tc.tributo NULLS FIRST"""),
            {"t": tabela.lower(), "c": codigo, "d": data_ref},
        )
    ]
