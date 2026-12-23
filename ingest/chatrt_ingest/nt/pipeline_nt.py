"""Ingestão de Notas Técnicas: todas as versões, em ordem, com vigência por CRT × modelo.

Por versão vN (ordem numérica): documento_fonte (tipo nt, escopo) + um trecho por regra +
regra_validacao + 8 linhas de regra_vigencia. Depois, para cada par (vN-1, vN):
- nt_diferenca de vN: criadas, alteradas (texto/mensagem mudou) e removidas;
- regras REMOVIDAS em vN não somem: a vigência delas (em vN-1) é encerrada na data de produção
  de vN.

Datas (ADR 0006 e decisões de 28/11/2026):
- data de produção de uma versão = maior data de produção das linhas DELA no próprio cronograma;
  sem nenhuma, a data de publicação (com nota);
- vigência do TRECHO (o que o texto da NT dizia) = [publicação de vN, publicação de vN+1). A data
  em que cada regra vale tecnicamente fica em regra_vigencia.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from app.logging_config import mascarar
from sqlalchemy import Connection, Engine, text

from chatrt_ingest.fontes.portal_nfe import chave_versao
from chatrt_ingest.nt.vigencia_nt import (
    FONTE_IBSCBS,
    NOTA_DERIVADA,
    NOTA_DERIVADA_GENERICA,
    Vig,
    VigenciaRegra,
    _extensoes,
    calcular,
    campo_da_regra,
)
from chatrt_ingest.parsers.nt_pdf import (
    PARSER_VERSAO,
    CampoNT,
    DataNT,
    LinhaCronograma,
    RegraNT,
    SecaoNT,
    extrair_cronograma,
    extrair_leiaute,
    extrair_regras,
    extrair_secoes,
)

log = logging.getLogger(__name__)
DIR_CACHE = Path("data/cache/nt")

# Cronograma por ambiente (homologação = coluna "teste" da NT; produção), uma linha por data, ligado
# ao trecho `cronograma` citável. Mesma leitura do preenchimento inicial da migration 0016.
CRONOGRAMA_SQL = """
INSERT INTO nt_cronograma (documento_id, linha, versao_alteracao, descricao, regras, excecoes,
    ambiente, valor_fonte, inicio, precisao, ate, pagina, trecho_id)
SELECT d.id, l.ord::smallint, coalesce(l.item->>'versao', d.versao),
       nullif(l.item->>'descricao', ''),
       coalesce(ARRAY(SELECT jsonb_array_elements_text(l.item->'regras')), '{}'),
       coalesce(ARRAY(SELECT jsonb_array_elements_text(l.item->'excecoes')), '{}'),
       a.ambiente, dt->>'valor', nullif(dt->>'inicio', '')::date, nullif(dt->>'precisao', ''),
       coalesce((dt->>'ate')::boolean, false), (l.item->>'pagina')::int,
       (SELECT min(t.id) FROM trecho t
         WHERE t.documento_id = d.id AND t.chave_dispositivo = 'cronograma')
FROM documento_fonte d
CROSS JOIN LATERAL jsonb_array_elements(coalesce(d.metadados->'cronograma', '[]'::jsonb))
     WITH ORDINALITY AS l(item, ord)
CROSS JOIN LATERAL (VALUES ('homologacao', 'teste'), ('producao', 'producao')) AS a(ambiente, chave)
CROSS JOIN LATERAL jsonb_array_elements(coalesce(l.item->a.chave, '[]'::jsonb)) AS dt
WHERE d.id = :d AND dt->>'valor' IS NOT NULL
ON CONFLICT DO NOTHING
"""
ORGAO = "ENCAT / Portal Nacional da NF-e"


@dataclass(frozen=True)
class FonteNT:
    numero: str  # "2025.002"
    escopo: str  # "nfe" (modelos 55/65)
    crts_definidos: frozenset[int] = frozenset({3})  # NT 2026.005 (Simples): {1, 2, 3}
    # produção pelo histórico de versões, com linhas gerais (NTs 2026.006 e 2026.008)
    historico: bool = False
    # NT sem regras de validação (NT 2026.010, DANFE): trechos por seção, sem regra_vigencia
    secoes: bool = False
    # NT específica do Simples (2026.005): a resposta mostra também a obrigatoriedade legal
    camada_legal_simples: bool = False
    # configurada pela curadoria automática sem concordância entre as leituras (ADR 0026): as
    # regras entram `incerta` (atenção no validador, nunca rejeição) até alguém conferir
    incerta: bool = False

    @property
    def identificador(self) -> str:
        return f"NT {self.numero}"


@dataclass(frozen=True)
class VersaoNT:
    versao: str
    publicacao: date | None
    url: str
    conteudo: bytes


@dataclass
class NTProcessada:
    versao: VersaoNT
    regras: list[RegraNT]
    cronograma: list[LinhaCronograma]
    hash: str
    leiaute: list[CampoNT] = field(default_factory=list)
    secoes: list[SecaoNT] = field(default_factory=list)
    producao: date | None = None
    producao_fonte: str = ""


@dataclass
class ResumoNT:
    versoes_novas: list[str] = field(default_factory=list)
    extensoes_desfeitas: list[str] = field(default_factory=list)
    versoes_existentes: list[str] = field(default_factory=list)
    diferencas: dict[str, dict[str, int]] = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------------------------
# parsing com cache (≈40 s por PDF)


NOTA_LEGAL_SIMPLES = (
    "NT do Simples Nacional: toda resposta sobre estas regras mostra também a obrigatoriedade "
    "legal (obrigatoriedade_emissao, CRT 1, 2, 4: NF-e/NFC-e a partir de 01/03/2027, Ato "
    "Conjunto RFB/CGIBS 4/2026, art. 1º, § 1º, II)"
)

# Variantes "a" com a coluna Modelo vazia: modelo DERIVADO da regra base (mesmo campo, sem o "a").
# Confirmado pelo especialista em 29/11/2026 (docs/relatorios/revisao-modelo-incerto.md).
MODELO_PELA_REGRA_BASE = {
    "UB88a-10": "UB88-10",
    "UB93a-10": "UB93-10",
    "UB98a-10": "UB98-10",
    "UB103a-10": "UB103-10",
}


def _modelo_pela_regra_base(regras: list[RegraNT]) -> None:
    por_codigo = {r.codigo: r for r in regras}
    for r in regras:
        base = por_codigo.get(MODELO_PELA_REGRA_BASE.get(r.codigo, ""))
        if not r.modelos and base is not None and base.modelos:
            r.modelos = base.modelos
            r.modelos_fonte = (
                f"derivada: regra base {base.codigo} (coluna Modelo vazia no PDF; confirmado pelo "
                "especialista em 29/11/2026)"
            )


def processar_pdf(
    conteudo: bytes, dir_cache: Path = DIR_CACHE
) -> tuple[list[RegraNT], list[LinhaCronograma], list[CampoNT]]:
    """Regras, cronograma e leiaute de um PDF de NT. Cache por hash do PDF + versão do parser."""
    sha = hashlib.sha256(conteudo + PARSER_VERSAO.encode()).hexdigest()
    arq = dir_cache / f"{sha}.json"
    if arq.exists():
        bruto = json.loads(arq.read_text(encoding="utf-8"))
        regras = [RegraNT(**{**r, "modelos": tuple(r["modelos"])}) for r in bruto["regras"]]
        cron = [
            LinhaCronograma(
                **{
                    **c,
                    "teste": [DataNT(**d) for d in c["teste"]],
                    "producao": [DataNT(**d) for d in c["producao"]],
                }
            )
            for c in bruto["cronograma"]
        ]
        return regras, cron, [CampoNT(**c) for c in bruto.get("leiaute", [])]
    nt = extrair_regras(conteudo)
    cron = extrair_cronograma(conteudo)
    leiaute = extrair_leiaute(conteudo)
    dir_cache.mkdir(parents=True, exist_ok=True)
    arq.write_text(
        json.dumps(
            {
                "regras": [asdict(r) for r in nt.regras],
                "cronograma": [asdict(c) for c in cron],
                "leiaute": [asdict(c) for c in leiaute],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return nt.regras, cron, leiaute


def data_producao_da_versao(p: NTProcessada) -> tuple[date | None, str]:
    proprias = [
        d.inicio
        for linha in p.cronograma
        if chave_versao(linha.versao) == chave_versao(p.versao.versao)
        for d in linha.producao
        if d.inicio
    ]
    if proprias:
        return date.fromisoformat(max(proprias)), "cronograma"
    return p.versao.publicacao, "publicacao (versão sem data de produção no próprio cronograma)"


def _assinatura(r: RegraNT) -> str:
    return " ".join(f"{r.texto} {r.msg} {r.descricao_erro} {r.modelos}".split())


def diferencas(anterior: list[RegraNT], nova: list[RegraNT]) -> dict[str, str]:
    a = {r.codigo: r for r in anterior}
    n = {r.codigo: r for r in nova}
    out = {c: "criada" for c in n.keys() - a.keys()}
    out.update({c: "removida" for c in a.keys() - n.keys()})
    out.update(
        {c: "alterada" for c in n.keys() & a.keys() if _assinatura(a[c]) != _assinatura(n[c])}
    )
    return out


# ---------------------------------------------------------------------------------------------
# banco


def _texto_trecho(numero: str, r: RegraNT) -> str:
    modelos = "/".join(str(m) for m in r.modelos) or "?"
    return (
        f"Regra {r.codigo} (modelo {modelos}) — {r.aplicacao}\n{r.texto}\n"
        f"Mensagem {r.msg}: {r.descricao_erro}"
    )


NOTA_CURADORIA_INCERTA = (
    "NT configurada pela curadoria automática sem concordância entre as duas leituras (ou com "
    "fato que não está no texto da NT): situação incerta até a conferência; data lida: {data}"
)


def _linha_vigencia(
    fonte: FonteNT, regra_id: int, crt: int, mod: int, x: Vig, trecho_id: int
) -> dict[str, Any]:
    linha = {
        "r": regra_id,
        "crt": crt,
        "mod": mod,
        "s": x.situacao,
        "vi": x.inicio,
        "p": x.precisao,
        "h": x.homologacao,
        "f": x.fonte,
        "n": x.nota,
        "t": trecho_id,
    }
    if fonte.incerta and x.situacao in ("definida", "implementacao_futura"):
        nota = NOTA_CURADORIA_INCERTA.format(data=x.inicio or "nenhuma")
        linha |= {
            "s": "incerta",
            "vi": None,
            "p": None,
            "n": " | ".join(filter(None, [x.nota, nota])),
        }
    return linha


def _gravar_versao(
    conn: Connection,
    fonte: FonteNT,
    p: NTProcessada,
    fim_trecho: date | None,
    vigencias: dict[str, VigenciaRegra],
    ativa: bool,
) -> int:
    v = p.versao
    doc_id = int(
        conn.execute(
            text("""
        INSERT INTO documento_fonte (tipo, identificador, escopo, versao, titulo, orgao,
            url_oficial, data_publicacao, vigencia_inicio, vigencia_fim, hash_conteudo, status,
            metadados)
        VALUES ('nt', :i, :e, :v, :t, :o, :u, :p, :vi, :vf, :h, :s, CAST(:m AS jsonb)) RETURNING id
        """),
            {
                "i": fonte.identificador,
                "e": fonte.escopo,
                "v": v.versao,
                "t": f"Nota Técnica {fonte.numero} v{v.versao}",
                "o": ORGAO,
                "u": v.url,
                "p": v.publicacao,
                "vi": p.producao,
                "vf": None,
                "h": p.hash,
                "s": "ativo" if ativa else "substituido",
                "m": json.dumps(
                    {
                        "producao_fonte": p.producao_fonte,
                        "regras": len(p.regras),
                        **(
                            {
                                "obrigatoriedade_legal": "simples",
                                "nota_legal": NOTA_LEGAL_SIMPLES,
                            }
                            if fonte.camada_legal_simples
                            else {}
                        ),
                        "cronograma": [asdict(c) for c in p.cronograma],
                    },
                    ensure_ascii=False,
                ),
            },
        ).scalar_one()
    )
    if p.leiaute:
        conn.execute(
            text("""
            INSERT INTO nt_campo (documento_id, id_campo, numero, campo, descricao, elemento, pai,
                tipo, ocorrencia, tamanho, observacao, pagina, xpath)
            VALUES (:d, :id, :n, :c, :de, :e, :p, :t, :o, :ta, :ob, :pg, :x)
            ON CONFLICT (documento_id, id_campo) DO NOTHING
            """),
            [
                {
                    "d": doc_id,
                    "id": c.id,
                    "n": c.numero,
                    "c": c.campo,
                    "de": c.descricao,
                    "e": c.elemento,
                    "p": c.pai,
                    "t": c.tipo,
                    "o": c.ocorrencia,
                    "ta": c.tamanho,
                    "ob": c.observacao,
                    "pg": c.pagina,
                    "x": c.xpath,
                }
                for c in p.leiaute
            ],
        )
    xpaths = {c.id: c.xpath for c in p.leiaute}
    inicio_trecho = v.publicacao or p.producao or date.today()
    for r in p.regras:
        trecho_id = conn.execute(
            text("""
            INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico, tipo_trecho,
                ordem, contexto, texto, vigencia_inicio, vigencia_fim, metadados)
            VALUES (:d, :c, :cam, 'regra_validacao', :o, :ctx, :t, :vi, :vf, CAST(:m AS jsonb))
            RETURNING id
            """),
            {
                "d": doc_id,
                "c": f"regra:{r.codigo}",
                "cam": f"{fonte.identificador} > regra {r.codigo}",
                "o": r.pagina_inicio,
                "ctx": f"{fonte.identificador} v{v.versao} — regras de validação",
                "t": _texto_trecho(fonte.numero, r),
                "vi": inicio_trecho,
                "vf": fim_trecho if fim_trecho and fim_trecho > inicio_trecho else None,
                "m": json.dumps(
                    {
                        "paginas": [r.pagina_inicio, r.pagina_fim],
                        "modelos": list(r.modelos),
                        "msg": r.msg,
                        "efeito": r.efeito,
                        "versao": v.versao,
                    },
                    ensure_ascii=False,
                ),
            },
        ).scalar_one()
        vig = vigencias[r.codigo]
        base = vig.producao_crt3
        regra_id = conn.execute(
            text("""
            INSERT INTO regra_validacao (nt_id, trecho_id, codigo, campo_xpath, descricao,
                efeito, rejeicao_codigo, vigencia_inicio, precisao, implementada, metadados)
            VALUES (:n, :t, :c, :x, :d, :e, :msg, :vi, :p, false, CAST(:m AS jsonb)) RETURNING id
            """),
            {
                "n": doc_id,
                "t": trecho_id,
                "c": r.codigo,
                "x": xpaths.get(campo_da_regra(r)),
                "d": r.descricao_erro or r.texto[:500],
                "e": r.efeito,
                "msg": r.msg or None,
                "vi": base.inicio,
                "p": base.precisao,
                "m": json.dumps(
                    {
                        "producao_crt3": asdict(base),
                        "descartadas": vig.descartadas,
                        "aplicacao": r.aplicacao,
                        "modelos": list(r.modelos),
                        "modelos_fonte": r.modelos_fonte or "coluna Modelo",
                    },
                    ensure_ascii=False,
                ),
            },
        ).scalar_one()
        conn.execute(
            text("""
            INSERT INTO regra_vigencia (regra_validacao_id, crt, modelo, situacao, vigencia_inicio,
                precisao, homologacao_inicio, fonte, nota, trecho_id)
            VALUES (:r, :crt, :mod, :s, :vi, :p, :h, :f, :n, :t)
            """),
            [
                _linha_vigencia(fonte, regra_id, crt, mod, x, trecho_id)
                for (crt, mod), x in vig.por_crt_modelo.items()
            ],
        )
    if p.cronograma:
        # cronograma citável: a data de produção de uma alteração precisa de fonte (ex.: NT
        # 2026.010, sem regras: "a partir de quando?"); a regra_vigencia guarda a data por regra
        linhas_c = [
            f"v{c.versao}: {c.descricao or '(sem descrição)'}"
            + (f" — regras: {', '.join(c.regras)}" if c.regras else "")
            + (f" — teste: {', '.join(d.valor for d in c.teste)}" if c.teste else "")
            + (f" — produção: {', '.join(d.valor for d in c.producao)}" if c.producao else "")
            for c in p.cronograma
            if c.descricao or c.producao
        ]
        conn.execute(
            text("""
            INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico, tipo_trecho,
                ordem, contexto, texto, vigencia_inicio, vigencia_fim, metadados)
            VALUES (:d, 'cronograma', :cam, 'secao', -1, :ctx, :t, :vi, :vf, CAST(:m AS jsonb))
            """),
            {
                "d": doc_id,
                "cam": f"{fonte.identificador} > histórico de alterações / cronograma",
                "ctx": f"{fonte.identificador} v{v.versao} — cronograma de implantação",
                "t": f"Histórico de alterações / cronograma da {fonte.identificador} v{v.versao}\n"
                + "\n".join(linhas_c),
                "vi": inicio_trecho,
                "vf": fim_trecho if fim_trecho and fim_trecho > inicio_trecho else None,
                "m": json.dumps({"versao": v.versao, "linhas": len(linhas_c)}, ensure_ascii=False),
            },
        )
        conn.execute(text(CRONOGRAMA_SQL), {"d": doc_id})
    chaves_secao: set[str] = set()
    for i, sec in enumerate(p.secoes):
        chave_s = f"secao:{sec.numero}"
        k = 2
        while chave_s in chaves_secao:  # numeração repetida na NT (2026.005: dois "4.2")
            chave_s = f"secao:{sec.numero}~{k}"
            k += 1
        chaves_secao.add(chave_s)
        conn.execute(
            text("""
            INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico, tipo_trecho,
                ordem, contexto, texto, vigencia_inicio, vigencia_fim, metadados)
            VALUES (:d, :c, :cam, 'secao', :o, :ctx, :t, :vi, :vf, CAST(:m AS jsonb))
            """),
            {
                "d": doc_id,
                "c": chave_s,
                "cam": f"{fonte.identificador} > {sec.numero} {sec.titulo}",
                "o": i,
                "ctx": f"{fonte.identificador} v{v.versao} — {sec.numero} {sec.titulo}",
                "t": f"{sec.numero} {sec.titulo}\n{sec.texto}".strip(),
                "vi": inicio_trecho,
                "vf": fim_trecho if fim_trecho and fim_trecho > inicio_trecho else None,
                "m": json.dumps(
                    {"paginas": [sec.pagina_inicio, sec.pagina_fim], "versao": v.versao},
                    ensure_ascii=False,
                ),
            },
        )
    return doc_id


# Data de produção por regra x modelo decidida pelo especialista (a data de uma linha do
# cronograma vale para a alteração que ela introduz). W16-40, modelo 65: a linha da v1.00 "Alteração
# da regra W16-40 que permite que cada UF defina o valor limite para emissão de NFC-e (mod. 65)…".
_CANDIDATAS_W16 = (
    "datas candidatas: 03/08/2026 (cronograma v1.00, linha 'Atualização de domínio em campos "
    "da NF-e/NFC-e (schema) e de regras de validação') e 05/10/2026 (cronograma v1.10, linha "
    "'Criação da regra BA02-35 e VC02-40…'); caso residual: incerta (especialista, 29/11/2026)"
)
# Valor: (data AAAA-MM-DD | None = incerta, fonte/nota).
DATAS_POR_MODELO_CONFIRMADAS: dict[str, dict[tuple[str, int], tuple[str | None, str]]] = {
    "2026.002": {
        ("W16-40", 65): (
            "2026-06-15",
            "cronograma v1.00, linha 'Alteração da regra W16-40 que permite que cada UF defina o "
            "valor limite para emissão de NFC-e (mod. 65)' (especialista, 29/11/2026)",
        ),
        ("W16-40", 55): (None, _CANDIDATAS_W16),
        ("W16-50", 55): (None, _CANDIDATAS_W16),
        ("W16-60", 55): (None, _CANDIDATAS_W16),
        ("W16-50", 65): (None, _CANDIDATAS_W16),
        ("W16-60", 65): (None, _CANDIDATAS_W16),
    },
}


def _historia_modelos(proc: list[NTProcessada]) -> dict[str, list[tuple[str, tuple[int, ...]]]]:
    """História dos modelos de cada regra, versão a versão. Versão em que a regra NÃO existe entra
    como lacuna `()` (ex.: UB63-10 removida na v1.01 e recriada na v1.40 só com o 55: é recriação,
    não retirada do 65). Regra presente sem modelo identificado não entra (não interrompe a
    história).
    """
    hist: dict[str, list[tuple[str, tuple[int, ...]]]] = {}
    for p in proc:
        presentes = {r.codigo for r in p.regras}
        for r in p.regras:
            if r.modelos and "~" not in r.codigo:
                hist.setdefault(r.codigo, []).append((p.versao.versao, r.modelos))
        for codigo, h in hist.items():
            if codigo not in presentes:
                h.append((p.versao.versao, ()))
    return hist


def _desfazer_extensoes(
    conn: Connection,
    proc: list[NTProcessada],
    ids: dict[str, int],
    resumo: ResumoNT,
) -> None:
    """ "Estende e desfaz": modelo acrescentado à regra numa versão e retirado numa versão posterior
    (a regra continua existindo). A janela da extensão termina na PUBLICAÇÃO da versão que retirou o
    modelo; linha que começaria nessa data ou depois, ou que nunca teve data, vira sem_efeitos
    (especialista, 29/11/2026). Vale para todas as versões da sequência em que o modelo existiu."""
    hist = _historia_modelos(proc)
    pub = {p.versao.versao: p.versao.publicacao for p in proc}
    prod = {p.versao.versao: p.producao for p in proc}
    prod_fonte = {p.versao.versao: p.producao_fonte for p in proc}
    for codigo, h in hist.items():
        for (v_ant, m_ant), (v_nov, m_nov) in itertools.pairwise(h):
            retirados = set(m_ant) - set(m_nov)
            if not retirados or not set(m_nov):
                continue
            # "estende e desfaz" (o modelo entrou por extensão): publicação da versão que desfez.
            # Modelo retirado sem extensão anterior: PRODUÇÃO da versão que o retirou; sem data de
            # produção própria, o modelo antigo continua valendo (especialista, 29/11/2026).
            _intro, ext = _extensoes([x for x in h if chave_versao(x[0]) <= chave_versao(v_ant)])
            for m in retirados:
                if any(m in e for e in ext.values()):
                    fim, como = pub.get(v_nov), "publicada em"
                elif prod_fonte.get(v_nov) == "cronograma":
                    fim, como = prod.get(v_nov), "produção em"
                else:
                    resumo.extensoes_desfeitas.append(
                        f"{codigo} mod {m}: retirado na v{v_nov}, sem data de produção própria; "
                        "o modelo antigo continua valendo"
                    )
                    _anotar_modelo(
                        conn,
                        ids,
                        h,
                        v_ant,
                        codigo,
                        m,
                        f"modelo {m} retirado na v{v_nov}, versão sem data de produção no próprio "
                        "cronograma: o modelo antigo continua valendo",
                    )
                    continue
                if fim is None:
                    continue
                # versões da sequência contínua em que m existiu, até v_ant
                seq: list[str] = []
                for v, mods in h:
                    if chave_versao(v) > chave_versao(v_ant):
                        break
                    seq = [*seq, v] if m in mods else []
                nota = f"modelo {m} retirado na v{v_nov} ({como} {fim}): vigência encerrada"
                for v in seq:
                    linhas = conn.execute(
                        text("""SELECT r.id, rv.crt, rv.situacao, rv.vigencia_inicio,
                        rv.vigencia_fim
                        FROM regra_vigencia rv JOIN regra_validacao r
                          ON r.id = rv.regra_validacao_id
                        WHERE r.nt_id = :d AND r.codigo = :c AND rv.modelo = :m"""),
                        {"d": ids[v], "c": codigo, "m": m},
                    ).all()
                    for x in linhas:
                        if x.situacao == "definida" and x.vigencia_inicio < fim:
                            if x.vigencia_fim is None or x.vigencia_fim > fim:
                                conn.execute(
                                    text("""UPDATE regra_vigencia SET vigencia_fim = :f,
                                    nota = concat_ws(' | ', nota, CAST(:n AS text))
                                    WHERE regra_validacao_id = :r AND crt = :c AND modelo = :m"""),
                                    {"f": fim, "n": nota, "r": x.id, "c": x.crt, "m": m},
                                )
                                resumo.extensoes_desfeitas.append(
                                    f"{codigo} v{v} CRT {x.crt} mod {m}: encerrada em {fim}"
                                )
                        elif x.situacao == "incerta":
                            # datas candidatas: se produziu efeitos, terminou em `fim`
                            conn.execute(
                                text("""UPDATE regra_vigencia SET
                                nota = concat_ws(' | ', nota, CAST(:n AS text))
                                WHERE regra_validacao_id = :r AND crt = :c AND modelo = :m
                                  AND coalesce(nota, '') NOT LIKE '%retirado na%'"""),
                                {
                                    "n": nota + " (se produziu efeitos, terminou nessa data)",
                                    "r": x.id,
                                    "c": x.crt,
                                    "m": m,
                                },
                            )
                        elif x.situacao in ("definida", "implementacao_futura"):
                            prevista = (
                                f"; produção prevista {x.vigencia_inicio}"
                                if x.vigencia_inicio
                                else f"; era {x.situacao}"
                            )
                            conn.execute(
                                text("""UPDATE regra_vigencia SET situacao = 'sem_efeitos',
                                vigencia_inicio = NULL, vigencia_fim = NULL, precisao = NULL,
                                nota = concat_ws(' | ', nota, CAST(:n AS text))
                                WHERE regra_validacao_id = :r AND crt = :c AND modelo = :m"""),
                                {
                                    "n": nota + prevista + ": não produziu efeitos",
                                    "r": x.id,
                                    "c": x.crt,
                                    "m": m,
                                },
                            )
                            resumo.extensoes_desfeitas.append(
                                f"{codigo} v{v} CRT {x.crt} mod {m}: sem_efeitos"
                            )


def _anotar_modelo(
    conn: Connection,
    ids: dict[str, int],
    h: list[tuple[str, tuple[int, ...]]],
    v_ant: str,
    codigo: str,
    m: int,
    nota: str,
) -> None:
    seq: list[str] = []  # só a sequência contínua em que o modelo existiu até v_ant
    for v, mods in h:
        if chave_versao(v) > chave_versao(v_ant):
            break
        seq = [*seq, v] if m in mods else []
    for v in seq:
        conn.execute(
            text("""UPDATE regra_vigencia rv
            SET nota = concat_ws(' | ', rv.nota, CAST(:n AS text))
            FROM regra_validacao r WHERE rv.regra_validacao_id = r.id AND r.nt_id = :d
              AND r.codigo = :c AND rv.modelo = :m
              AND coalesce(rv.nota, '') NOT LIKE '%' || CAST(:n AS text) || '%'"""),
            {"n": nota, "d": ids[v], "c": codigo, "m": m},
        )


def vincular_secao_mei(engine: Engine) -> int:
    """Linhas CRT 4 `nao_aplicavel` do grupo IBSCBS apontam para o trecho citável da NT 2026.005,
    seção 2.3 ("o MEI (CRT = 4) não deve informar o grupo IBSCBS"), versão ativa (ADR 0006)."""
    with engine.begin() as conn:
        alvo = conn.execute(
            text("""SELECT t.id FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
            WHERE d.identificador = 'NT 2026.005' AND d.status = 'ativo'
              AND t.chave_dispositivo = 'secao:2.3'""")
        ).scalar()
        if alvo is None:
            return 0
        return conn.execute(
            text("""UPDATE regra_vigencia SET trecho_id = :t
            WHERE fonte = :f AND trecho_id IS DISTINCT FROM :t"""),
            {"t": alvo, "f": FONTE_IBSCBS},
        ).rowcount


def ingerir_nt(
    engine: Engine,
    fonte: FonteNT,
    versoes: list[VersaoNT],
    *,
    origem: str = "manual",
    dir_cache: Path = DIR_CACHE,
) -> ResumoNT:
    resumo = ResumoNT()
    with engine.begin() as conn:
        log_id = int(
            conn.execute(
                text(
                    "INSERT INTO ingestao_log (origem, fonte, url) VALUES (:o, :f, :u) RETURNING id"
                ),
                {
                    "o": origem,
                    "f": f"portal_nfe:nt{fonte.numero}:{fonte.escopo}",
                    "u": versoes[-1].url if versoes else None,
                },
            ).scalar_one()
        )
    try:
        proc: list[NTProcessada] = []
        for v in sorted(versoes, key=lambda x: chave_versao(x.versao)):
            regras, cron, leiaute = processar_pdf(v.conteudo, dir_cache)
            p = NTProcessada(v, regras, cron, hashlib.sha256(v.conteudo).hexdigest(), leiaute)
            if fonte.secoes:
                p.secoes = extrair_secoes(v.conteudo)
            _modelo_pela_regra_base(p.regras)
            p.producao, p.producao_fonte = data_producao_da_versao(p)
            proc.append(p)
        with engine.begin() as conn:
            mei_sem_ibscbs = bool(
                conn.execute(
                    text(
                        "SELECT 1 FROM documento_fonte"
                        " WHERE identificador = 'NT 2026.005' AND escopo = :e"
                    ),
                    {"e": fonte.escopo},
                ).first()
            )
            ids: dict[str, int] = {}
            for i, p in enumerate(proc):
                ja = conn.execute(
                    text("""SELECT id FROM documento_fonte
                    WHERE identificador = :i AND escopo = :e AND versao = :v"""),
                    {"i": fonte.identificador, "e": fonte.escopo, "v": p.versao.versao},
                ).first()
                if ja:
                    ids[p.versao.versao] = int(ja.id)
                    resumo.versoes_existentes.append(p.versao.versao)
                    continue
                proxima = proc[i + 1].versao.publicacao if i + 1 < len(proc) else None
                vig = calcular(
                    p.regras,
                    p.cronograma,
                    crts_definidos_pela_nt=fonte.crts_definidos,
                    nt_mei_sem_ibscbs=mei_sem_ibscbs,
                    xpaths={c.id: c.xpath for c in p.leiaute},
                    historico=fonte.historico,
                    nota_derivada=(
                        NOTA_DERIVADA if fonte.numero == "2025.002" else NOTA_DERIVADA_GENERICA
                    ),
                    historia_modelos=_historia_modelos(proc[: i + 1]),
                    datas_confirmadas=DATAS_POR_MODELO_CONFIRMADAS.get(fonte.numero, {}),
                )
                ids[p.versao.versao] = _gravar_versao(
                    conn, fonte, p, proxima, vig, ativa=(i == len(proc) - 1)
                )
                resumo.versoes_novas.append(p.versao.versao)
            # só a mais recente fica ativa
            conn.execute(
                text("""UPDATE documento_fonte SET status = CASE WHEN id = :a THEN 'ativo'
                ELSE 'substituido' END WHERE identificador = :i AND escopo = :e AND tipo = 'nt'"""),
                {"a": ids[proc[-1].versao.versao], "i": fonte.identificador, "e": fonte.escopo},
            )
            # diferenças e encerramento das regras removidas
            for ant, nov in itertools.pairwise(proc):
                difs = diferencas(ant.regras, nov.regras)
                id_nov, id_ant = ids[nov.versao.versao], ids[ant.versao.versao]
                conn.execute(
                    text("DELETE FROM nt_diferenca WHERE documento_id = :d"), {"d": id_nov}
                )
                if difs:
                    conn.execute(
                        text("""INSERT INTO nt_diferenca (documento_id, documento_anterior_id,
                        codigo, tipo) VALUES (:d, :a, :c, :t)"""),
                        [
                            {"d": id_nov, "a": id_ant, "c": c, "t": t}
                            for c, t in sorted(difs.items())
                        ],
                    )
                resumo.diferencas[nov.versao.versao] = {
                    t: sum(1 for x in difs.values() if x == t)
                    for t in ("criada", "alterada", "removida")
                }
                removidas = [c for c, t in difs.items() if t == "removida"]
                if removidas and nov.producao:
                    _encerrar(conn, id_ant, removidas, nov.producao, nov.versao.versao, resumo)
            _desfazer_extensoes(conn, proc, ids, resumo)
        with engine.begin() as conn:
            conn.execute(
                text("""UPDATE ingestao_log SET status = 'sucesso', finalizado_em = now(),
                detalhes = CAST(:d AS jsonb), documento_id = :doc WHERE id = :id"""),
                {
                    "id": log_id,
                    "doc": ids[proc[-1].versao.versao],
                    "d": json.dumps(asdict(resumo), ensure_ascii=False, default=str),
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


def _encerrar(
    conn: Connection, doc_ant: int, codigos: list[str], fim: date, versao: str, resumo: ResumoNT
) -> None:
    """Regra removida em `versao` (produção `fim`).

    - Linha 'definida' com início < fim: vigência encerrada em `fim`.
    - Linha 'definida' com início >= fim: removida ANTES de produzir efeitos -> situação
      'sem_efeitos', sem datas; a produção prevista vai para a nota (decisão do especialista em
      28/11/2026, mesmo tratamento do art. 544 da LC 214).
    - Se nenhuma linha da regra produziu efeitos (nem 'definida' com efeito, nem 'incerta'), a regra
      não fica como trecho com vigência: o trecho é apagado e o texto vai para
      `regra_validacao.metadados.sem_efeitos`.
    """
    nota = f"removida na v{versao}; vigência encerrada na produção dessa versão ({fim.isoformat()})"
    conn.execute(
        text("""UPDATE regra_validacao SET vigencia_fim = :f,
        metadados = metadados || jsonb_build_object('removida_em', CAST(:v AS text))
        WHERE nt_id = :d AND codigo = ANY(:c)
          AND (vigencia_inicio IS NULL OR vigencia_inicio < :f)"""),
        {"f": fim, "v": versao, "d": doc_ant, "c": codigos},
    )
    conn.execute(
        text("""UPDATE regra_vigencia rv SET vigencia_fim = :f,
        nota = concat_ws(' | ', rv.nota, CAST(:n AS text))
        FROM regra_validacao r
        WHERE rv.regra_validacao_id = r.id AND r.nt_id = :d AND r.codigo = ANY(:c)
          AND rv.situacao = 'definida' AND rv.vigencia_inicio < :f"""),
        {"f": fim, "n": nota, "d": doc_ant, "c": codigos},
    )
    sem_efeito = conn.execute(
        text("""UPDATE regra_vigencia rv SET situacao = 'sem_efeitos',
            nota = concat_ws(' | ', rv.nota, 'produção prevista ' || rv.vigencia_inicio
                || ' (' || rv.fonte || '); removida na v' || CAST(:v AS text)
                || ', produção ' || CAST(:f AS text) || ': não produziu efeitos'),
            vigencia_inicio = NULL, vigencia_fim = NULL, precisao = NULL
        FROM regra_validacao r
        WHERE rv.regra_validacao_id = r.id AND r.nt_id = :d AND r.codigo = ANY(:c)
          AND rv.situacao = 'definida' AND rv.vigencia_inicio >= :f
        RETURNING r.codigo"""),
        {"f": fim, "v": versao, "d": doc_ant, "c": codigos},
    ).all()
    if not sem_efeito:
        return
    resumo.avisos.append(
        f"v{versao}: {len(sem_efeito)} linhas de vigência removidas antes de produzir efeitos"
        f" ({len({x.codigo for x in sem_efeito})} regras): situação sem_efeitos"
    )
    # regras inteiras sem efeito: texto para metadados, sem trecho
    regras = conn.execute(
        text("""SELECT r.id, r.codigo, r.trecho_id, t.texto, r.vigencia_inicio, r.precisao
        FROM regra_validacao r JOIN trecho t ON t.id = r.trecho_id
        WHERE r.nt_id = :d AND r.codigo = ANY(:c)
          AND EXISTS (SELECT 1 FROM regra_vigencia x
                      WHERE x.regra_validacao_id = r.id AND x.situacao = 'sem_efeitos')
          AND NOT EXISTS (SELECT 1 FROM regra_vigencia x WHERE x.regra_validacao_id = r.id
                          AND x.situacao IN ('definida', 'incerta'))"""),
        {"d": doc_ant, "c": sorted({x.codigo for x in sem_efeito})},
    ).all()
    for r in regras:
        conn.execute(
            text("""UPDATE regra_validacao SET trecho_id = NULL, vigencia_inicio = NULL,
                precisao = NULL, metadados = metadados || jsonb_build_object('sem_efeitos',
                    jsonb_build_object('removida_em', CAST(:v AS text),
                        'producao_da_remocao', CAST(:f AS text),
                        'producao_prevista', CAST(:vi AS text), 'precisao', CAST(:p AS text),
                        'texto', CAST(:t AS text)))
            WHERE id = :id"""),
            {
                "id": r.id,
                "v": versao,
                "f": fim,
                "vi": r.vigencia_inicio,
                "p": r.precisao,
                "t": r.texto,
            },
        )
        conn.execute(
            text("UPDATE regra_vigencia SET trecho_id = NULL WHERE regra_validacao_id = :id"),
            {"id": r.id},
        )
        conn.execute(text("DELETE FROM trecho WHERE id = :t"), {"t": r.trecho_id})
    if regras:
        resumo.avisos.append(
            f"v{versao}: {len(regras)} regras sem efeito saíram dos trechos (texto em metadados):"
            f" {', '.join(r.codigo for r in regras)}"
        )
