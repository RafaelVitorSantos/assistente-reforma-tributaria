"""Precedência ENTRE NTs para o mesmo código de regra (ADR 0012; especialista, 29/11/2026).

- Prevalece o documento publicado mais recentemente que TRATA a regra: a data que conta é a da
  versão em que cada NT criou ou alterou a regra pela última vez (repetir a regra sem mudança numa
  versão nova não é "tratar"). EMPATE (mesma data): não se desempata; as linhas das NTs
  empatadas ficam `incerta`, com as datas previstas na nota (especialista, 29/11/2026).
- A partir da vigência da regra que prevalece (por CRT x modelo), a anterior fica encerrada nessa
  data, com histórico na nota. Se a anterior começaria na mesma data ou depois, ela vira
  `sem_efeitos`. Se a que prevalece não tem data (implementação futura / incerta), a anterior
  continua valendo e a nota registra isso.
- Remoção por outra NT ("Regras de validação removidas: UB16-10" no histórico da NT 2026.008):
  encerra a vigência na data de produção da linha que remove.

Só as versões ATIVAS entram. Idempotente: linha já marcada com MARCA não é mexida de novo.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import Connection, Engine, text

MARCA = "[precedência]"
_RX_REMOVIDAS = re.compile(r"[Rr]egras?\s+de\s+valida[çc][ãa]o\s+removidas?\s*:\s*([^.;]*)")
_RX_COD = re.compile(r"\b[0-9A-Z]{1,4}\d{0,3}[a-z]?-\d{2,3}\b")


@dataclass
class Mudanca:
    codigo: str
    perdedora: str  # "NT 2025.002 v1.53"
    vencedora: str
    crt: int
    modelo: int
    antes: str  # "definida desde 2026-08-03"
    depois: str
    motivo: str


@dataclass
class ResumoPrecedencia:
    vencedoras: dict[str, str] = field(default_factory=dict)  # código -> NT que prevalece
    mudancas: list[Mudanca] = field(default_factory=list)
    sem_mudanca: list[str] = field(default_factory=list)


def _rotulo(identificador: str, versao: str) -> str:
    return f"{identificador} v{versao}"


def _ativos(conn: Connection) -> dict[str, list[dict[str, Any]]]:
    linhas = conn.execute(
        text("""
        SELECT r.id, r.codigo, d.id AS doc_id, d.identificador, d.escopo, d.versao,
               d.data_publicacao AS pub,
               (SELECT max(dd.data_publicacao) FROM nt_diferenca nd
                  JOIN documento_fonte dd ON dd.id = nd.documento_id
                 WHERE nd.codigo = r.codigo AND nd.tipo IN ('criada', 'alterada')
                   AND dd.identificador = d.identificador AND dd.escopo = d.escopo) AS alterada,
               (SELECT min(dd.data_publicacao) FROM regra_validacao rr
                  JOIN documento_fonte dd ON dd.id = rr.nt_id
                 WHERE rr.codigo = r.codigo AND dd.identificador = d.identificador
                   AND dd.escopo = d.escopo) AS criada
        FROM regra_validacao r JOIN documento_fonte d ON d.id = r.nt_id
        WHERE d.tipo = 'nt' AND d.status = 'ativo'
        """)
    ).mappings()
    por_codigo: dict[str, list[dict[str, Any]]] = {}
    for x in linhas:
        y = dict(x)
        y["trata"] = max(d for d in (y["alterada"], y["criada"]) if d is not None)
        por_codigo.setdefault(f"{y['escopo']}|{y['codigo']}", []).append(y)
    return por_codigo


def _vigencias(conn: Connection, regra_id: int) -> dict[tuple[int, int], dict[str, Any]]:
    return {
        (x["crt"], x["modelo"]): dict(x)
        for x in conn.execute(
            text("""SELECT crt, modelo, situacao, vigencia_inicio, vigencia_fim, nota, fonte
            FROM regra_vigencia WHERE regra_validacao_id = :r"""),
            {"r": regra_id},
        ).mappings()
    }


def _desc(v: dict[str, Any]) -> str:
    if v["situacao"] == "definida":
        fim = f" até {v['vigencia_fim']}" if v["vigencia_fim"] else ""
        return f"definida desde {v['vigencia_inicio']}{fim}"
    return str(v["situacao"])


def _encerrar_linha(
    conn: Connection,
    regra_id: int,
    crt: int,
    modelo: int,
    v: dict[str, Any],
    data: date,
    nota: str,
) -> str | None:
    """Encerra a linha `definida` em `data`. Devolve a descrição nova, ou None se nada mudou."""
    if v["situacao"] != "definida" or MARCA in (v["nota"] or ""):
        return None
    if v["vigencia_fim"] is not None and v["vigencia_fim"] <= data:
        return None  # já termina antes
    if v["vigencia_inicio"] < data:
        conn.execute(
            text("""UPDATE regra_vigencia SET vigencia_fim = :f,
                nota = concat_ws(' | ', nota, CAST(:n AS text))
                WHERE regra_validacao_id = :r AND crt = :c AND modelo = :m"""),
            {"f": data, "n": f"{MARCA} {nota}", "r": regra_id, "c": crt, "m": modelo},
        )
        return f"definida desde {v['vigencia_inicio']} até {data}"
    conn.execute(
        text("""UPDATE regra_vigencia SET situacao = 'sem_efeitos',
            nota = concat_ws(' | ', nota, CAST(:n AS text)),
            vigencia_inicio = NULL, vigencia_fim = NULL, precisao = NULL
            WHERE regra_validacao_id = :r AND crt = :c AND modelo = :m"""),
        {
            "n": f"{MARCA} {nota}; produção prevista {v['vigencia_inicio']}: não produziu efeitos",
            "r": regra_id,
            "c": crt,
            "m": modelo,
        },
    )
    return "sem_efeitos"


def _anotar(conn: Connection, regra_id: int, crt: int, modelo: int, nota: str) -> None:
    conn.execute(
        text("""UPDATE regra_vigencia SET nota = concat_ws(' | ', nota, CAST(:n AS text))
            WHERE regra_validacao_id = :r AND crt = :c AND modelo = :m
              AND coalesce(nota, '') NOT LIKE '%' || :marca || '%'"""),
        {"n": f"{MARCA} {nota}", "r": regra_id, "c": crt, "m": modelo, "marca": MARCA},
    )


def aplicar(engine: Engine) -> ResumoPrecedencia:
    resumo = ResumoPrecedencia()
    with engine.begin() as conn:
        for chave, docs in sorted(_ativos(conn).items()):
            if len({d["identificador"] for d in docs}) < 2:
                continue
            codigo = chave.split("|", 1)[1]
            docs = sorted(docs, key=lambda d: (d["trata"], d["identificador"]))
            empatados = [d for d in docs if d["trata"] == docs[-1]["trata"]]
            if len(empatados) > 1:
                _empate(conn, codigo, empatados, resumo)
                continue
            venc = docs[-1]
            rot_v = _rotulo(venc["identificador"], venc["versao"])
            resumo.vencedoras[codigo] = rot_v
            vig_v = _vigencias(conn, venc["id"])
            houve = False
            for perd in docs[:-1]:
                rot_p = _rotulo(perd["identificador"], perd["versao"])
                for (crt, modelo), v in sorted(_vigencias(conn, perd["id"]).items()):
                    w = vig_v.get((crt, modelo))
                    if w is None:
                        continue
                    if w["situacao"] == "definida":
                        nota = (
                            f"prevalece {rot_v} (trata a regra desde {venc['trata']}) a partir de "
                            f"{w['vigencia_inicio']}"
                        )
                        depois = _encerrar_linha(
                            conn, perd["id"], crt, modelo, v, w["vigencia_inicio"], nota
                        )
                        if depois is not None:
                            houve = True
                            resumo.mudancas.append(
                                Mudanca(codigo, rot_p, rot_v, crt, modelo, _desc(v), depois, nota)
                            )
                        else:
                            _anotar(conn, perd["id"], crt, modelo, nota)
                    else:
                        _anotar(
                            conn,
                            perd["id"],
                            crt,
                            modelo,
                            f"{rot_v} trata a regra, mas sem data de produção para este CRT x "
                            f"modelo ({w['situacao']}): esta linha continua valendo",
                        )
                conn.execute(
                    text("""UPDATE regra_validacao SET metadados = metadados ||
                        jsonb_build_object('precedencia', CAST(:m AS jsonb)) WHERE id = :r"""),
                    {
                        "m": json.dumps({"prevalece": rot_v, "trata_desde": str(venc["trata"])}),
                        "r": perd["id"],
                    },
                )
            conn.execute(
                text("""UPDATE regra_validacao SET metadados = metadados ||
                    jsonb_build_object('precedencia', CAST(:m AS jsonb)) WHERE id = :r"""),
                {
                    "m": json.dumps(
                        {
                            "prevalece_sobre": [
                                _rotulo(d["identificador"], d["versao"]) for d in docs[:-1]
                            ]
                        }
                    ),
                    "r": venc["id"],
                },
            )
            if not houve:
                resumo.sem_mudanca.append(codigo)
        _remocoes_cruzadas(conn, resumo)
    return resumo


def _empate(
    conn: Connection, codigo: str, empatados: list[dict[str, Any]], resumo: ResumoPrecedencia
) -> None:
    rotulos = [_rotulo(d["identificador"], d["versao"]) for d in empatados]
    resumo.vencedoras[codigo] = f"incerta (empate em {empatados[0]['trata']}: {', '.join(rotulos)})"
    for d in empatados:
        for (crt, modelo), v in sorted(_vigencias(conn, d["id"]).items()):
            if MARCA in (v["nota"] or "") or v["situacao"] not in ("definida",):
                if v["situacao"] != "definida":
                    _anotar(conn, d["id"], crt, modelo, f"empate entre {', '.join(rotulos)}")
                continue
            nota = (
                f"{MARCA} empate: {', '.join(rotulos)} trataram a regra na mesma data "
                f"({d['trata']}); não se desempata; produção prevista nesta NT "
                f"{v['vigencia_inicio']}"
            )
            conn.execute(
                text("""UPDATE regra_vigencia SET situacao = 'incerta', vigencia_inicio = NULL,
                    vigencia_fim = NULL, precisao = NULL,
                    nota = concat_ws(' | ', nota, CAST(:n AS text))
                    WHERE regra_validacao_id = :r AND crt = :c AND modelo = :m"""),
                {"n": nota, "r": d["id"], "c": crt, "m": modelo},
            )
            resumo.mudancas.append(
                Mudanca(
                    codigo,
                    _rotulo(d["identificador"], d["versao"]),
                    "empate",
                    crt,
                    modelo,
                    _desc(v),
                    "incerta",
                    nota,
                )
            )


ALERTA = "[alerta-adiamento]"
TEXTO_ALERTA = (
    "há notícia oficial do CGIBS (06/08/2026) sobre adiamento de validações sem ato que liste as "
    "regras; confirme na SEFAZ"
)


def marcar_alerta_adiamento(engine: Engine, data: date = date(2026, 8, 3)) -> int:
    """Linhas `definida` com produção em 03/08/2026 nas versões ativas: alerta na nota e em
    `regra_validacao.metadados.alertas` (ADR 0012, item 2). Os ATCs 1 a 10/2026 não listam regras
    adiadas. Idempotente."""
    with engine.begin() as conn:
        conn.execute(
            text("""UPDATE regra_vigencia rv SET nota = concat_ws(' | ', rv.nota, CAST(:t AS text))
            FROM regra_validacao r JOIN documento_fonte d ON d.id = r.nt_id
            WHERE rv.regra_validacao_id = r.id AND d.status = 'ativo' AND d.tipo = 'nt'
              AND rv.situacao = 'definida' AND rv.vigencia_inicio = :d
              AND coalesce(rv.nota, '') NOT LIKE '%' || :a || '%'"""),
            {"t": f"{ALERTA} ⚠️ {TEXTO_ALERTA}", "d": data, "a": ALERTA},
        )
        conn.execute(
            text("""UPDATE regra_validacao r SET metadados = r.metadados ||
                jsonb_build_object('alertas', jsonb_build_array(CAST(:t AS text)))
            FROM documento_fonte d
            WHERE d.id = r.nt_id AND d.status = 'ativo' AND d.tipo = 'nt'
              AND EXISTS (SELECT 1 FROM regra_vigencia rv WHERE rv.regra_validacao_id = r.id
                          AND rv.nota LIKE '%' || :a || '%')"""),
            {"t": f"⚠️ {TEXTO_ALERTA}", "a": ALERTA},
        )
        total = conn.execute(
            text("""SELECT count(*) FROM regra_vigencia WHERE nota LIKE '%' || :a || '%'"""),
            {"a": ALERTA},
        ).scalar_one()
    return int(total)


def _remocoes_cruzadas(conn: Connection, resumo: ResumoPrecedencia) -> None:
    """'Regras de validação removidas: X' no histórico de uma NT, para regra de OUTRA NT."""
    docs = conn.execute(
        text("""SELECT d.id, d.identificador, d.escopo, d.versao, d.metadados->'cronograma' AS cron
        FROM documento_fonte d WHERE d.tipo = 'nt' AND d.status = 'ativo'""")
    ).mappings()
    for d in docs:
        for linha in d["cron"] or []:
            m = _RX_REMOVIDAS.search(linha.get("descricao", ""))
            if not m:
                continue
            datas = [x for x in linha.get("producao", []) if x.get("inicio")]
            data = max((x["inicio"] for x in datas), default=None)
            rot = f"{d['identificador']} (histórico v{linha['versao']})"
            for codigo in _RX_COD.findall(m.group(1)):
                alvos = conn.execute(
                    text("""SELECT r.id, dd.identificador, dd.versao FROM regra_validacao r
                    JOIN documento_fonte dd ON dd.id = r.nt_id
                    WHERE r.codigo = :c AND dd.status = 'ativo' AND dd.tipo = 'nt'
                      AND dd.escopo = :e AND dd.identificador <> :i"""),
                    {"c": codigo, "e": d["escopo"], "i": d["identificador"]},
                ).mappings()
                for alvo in alvos:
                    rot_p = _rotulo(alvo["identificador"], alvo["versao"])
                    for (crt, modelo), v in sorted(_vigencias(conn, alvo["id"]).items()):
                        if data is None:
                            _anotar(conn, alvo["id"], crt, modelo, f"removida por {rot}, sem data")
                            continue
                        nota = f"removida por {rot}, produção {data}"
                        if v["situacao"] in ("implementacao_futura", "incerta") and MARCA not in (
                            v["nota"] or ""
                        ):
                            # nunca teve data e foi removida: não vai produzir efeitos
                            conn.execute(
                                text("""UPDATE regra_vigencia SET situacao = 'sem_efeitos',
                                    nota = concat_ws(' | ', nota, CAST(:n AS text))
                                    WHERE regra_validacao_id = :r AND crt = :c AND modelo = :m"""),
                                {
                                    "n": f"{MARCA} {nota}; era {v['situacao']}: não produziu "
                                    "efeitos",
                                    "r": alvo["id"],
                                    "c": crt,
                                    "m": modelo,
                                },
                            )
                            resumo.mudancas.append(
                                Mudanca(
                                    codigo, rot_p, rot, crt, modelo, _desc(v), "sem_efeitos", nota
                                )
                            )
                            continue
                        depois = _encerrar_linha(
                            conn, alvo["id"], crt, modelo, v, date.fromisoformat(data), nota
                        )
                        if depois is not None:
                            resumo.mudancas.append(
                                Mudanca(codigo, rot_p, rot, crt, modelo, _desc(v), depois, nota)
                            )
                    conn.execute(
                        text("""UPDATE regra_validacao SET metadados = metadados ||
                            jsonb_build_object('removida_por', CAST(:m AS text)) WHERE id = :r"""),
                        {"m": rot, "r": alvo["id"]},
                    )


def relatorio(engine: Engine, resumo: ResumoPrecedencia) -> str:
    """Estado ATUAL da base (linhas marcadas com MARCA), e não só o que esta execução mudou."""
    with engine.connect() as c:
        linhas = c.execute(
            text("""SELECT r.codigo, d.identificador, d.versao, rv.crt, rv.modelo, rv.situacao,
                rv.vigencia_inicio, rv.vigencia_fim, rv.nota
            FROM regra_vigencia rv JOIN regra_validacao r ON r.id = rv.regra_validacao_id
            JOIN documento_fonte d ON d.id = r.nt_id
            WHERE d.status = 'ativo' AND rv.nota LIKE '%' || :m || '%'
              AND (rv.situacao = 'sem_efeitos' OR rv.vigencia_fim IS NOT NULL)
            ORDER BY r.codigo, rv.modelo, rv.crt"""),
            {"m": MARCA},
        ).all()

    def motivo(nota: str) -> str:
        return nota[nota.index(MARCA) + len(MARCA) :].split(" | ")[0].strip()

    out = [
        "# Precedência entre NTs para o mesmo código de regra",
        "",
        "Gerado por `python -m chatrt_ingest precedencia-nt` (ADR 0012). Prevalece a NT que "
        "**tratou** a regra por último (versão em que a criou ou alterou). A anterior é encerrada "
        "na data de produção da que prevalece, por CRT x modelo. Remoção por outra NT encerra a "
        "vigência; regra removida que nunca teve data vira `sem_efeitos`.",
        "",
        "| código | prevalece |",
        "|---|---|",
        *[f"| {c} | {v} |" for c, v in sorted(resumo.vencedoras.items())],
        "",
        f"## Linhas de regra_vigencia alteradas pela precedência ({len(linhas)})",
        "",
        "| código | linha | CRT | modelo | situação atual | vigência | motivo |",
        "|---|---|---:|---:|---|---|---|",
        *[
            f"| {x.codigo} | {x.identificador} v{x.versao} | {x.crt} | {x.modelo} | {x.situacao} | "
            + (f"{x.vigencia_inicio} até {x.vigencia_fim}" if x.vigencia_inicio else "—")
            + f" | {motivo(x.nota)} |"
            for x in linhas
        ],
    ]
    return "\n".join(out) + "\n"
