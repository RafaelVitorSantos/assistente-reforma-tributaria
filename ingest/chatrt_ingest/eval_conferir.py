"""Confere as `fontes_esperadas` do eval contra a base, na data de referência de cada pergunta.

Formato de uma fonte (eval/README.md): "<identificador> <dispositivo>", por exemplo
"LC 214/2025 art. 544 III", "Ato Conjunto RFB/CGIBS 4/2026 art. 1º § 1º II",
"NT 2025.002 (mod 55) regra UB12-10", "NT 2026.010 seção 4.2", "LC 214/2025 Anexo XIV".
O dispositivo vira prefixo de `chave_dispositivo`; a fonte resolve se há trecho com essa chave (ou
filho dela) cuja vigência contém a data de referência.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import Engine, text

_ROMANOS = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def _romano(s: str) -> int:
    total = 0
    for i, c in enumerate(s):
        v = _ROMANOS[c]
        total += -v if i + 1 < len(s) and _ROMANOS[s[i + 1]] > v else v
    return total


def chave_da_fonte(dispositivo: str) -> str | None:
    """'art. 1º § 1º II' -> 'art1.par1.inc2'; 'regra UB12-10' -> 'regra:UB12-10'."""
    d = re.sub(r"\(mod[^)]*\)", "", dispositivo).strip()
    if m := re.match(r"regra\s+(\S+)$", d):
        return f"regra:{m.group(1)}"
    if m := re.match(r"se[çc][ãa]o\s+(\S+)$", d, re.I):
        return f"secao:{m.group(1)}"
    if m := re.match(r"Anexo\s+([IVXLC]+)$", d, re.I):
        return f"anexo{_romano(m.group(1).upper())}"
    # "art. 2º (ADCT art. 126)": texto citado dentro da norma -> "art2.cit.art126"
    d = re.sub(r"\((?:ADCT|CF)\s+(art\.\s*\d+[^)]*)\)", r" cit \1", d)
    partes: list[str] = []
    for tok in re.findall(
        r"\bcit\b|art\.\s*\d+(?:-[A-Z])?|§\s*\d+|par[áa]grafo [úu]nico|[IVXLC]+|\b[a-z]\b", d
    ):
        if tok == "cit":
            partes.append("cit")
        elif tok.startswith("art"):
            num = re.sub(r"art\.\s*", "", tok).lower()  # "81-A" -> "81-a"
            partes.append(f"art{num}")
        elif tok.startswith("§"):
            partes.append(f"par{tok[1:].strip()}")
        elif tok.lower().startswith("par"):
            partes.append("parunico")
        elif re.fullmatch(r"[IVXLC]+", tok):
            partes.append(f"inc{_romano(tok)}")
        else:
            partes.append(f"al{tok}")
    return ".".join(partes) or None


@dataclass
class Resolucao:
    fonte: str
    chave: str | None
    identificador: str | None
    trechos: list[int] = field(default_factory=list)
    detalhe: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.trechos)


def resolver(engine: Engine, fonte: str, data_ref: date) -> Resolucao:
    with engine.connect() as c:
        ids = [r[0] for r in c.execute(text("SELECT DISTINCT identificador FROM documento_fonte"))]
        ident = max((i for i in ids if fonte.startswith(i + " ")), key=len, default=None)
        if ident is None:
            return Resolucao(fonte, None, None, detalhe="identificador não está na base")
        resto = fonte[len(ident) :].strip()
        if m := re.match(r"Anexo\s+([IVXLC]+)\s+item\s+(\d+)$", resto, re.I):
            # item do anexo = 1ª coluna da linha da tabela (não é o índice: l100 = item 101)
            prefixo = f"anexo{_romano(m.group(1).upper())}"
            linhas_item = c.execute(
                text("""SELECT t.id, t.chave_dispositivo FROM trecho t
                JOIN documento_fonte d ON d.id = t.documento_id
                WHERE d.identificador = :i AND t.vigencia @> CAST(:d AS date)
                  AND (d.tipo = 'nt' OR d.status = 'ativo')
                  AND t.chave_dispositivo LIKE :p AND t.texto LIKE :item"""),
                {"i": ident, "d": data_ref, "p": prefixo + ".%", "item": f"{m.group(2)} |%"},
            ).all()
            r = Resolucao(fonte, prefixo, ident, [x.id for x in linhas_item])
            r.detalhe = (
                f"{len(linhas_item)} trecho(s): "
                + ", ".join(x.chave_dispositivo for x in linhas_item)
                if linhas_item
                else f"item {m.group(2)} não encontrado em {prefixo} vigente em {data_ref}"
            )
            return r
        chave = chave_da_fonte(resto)
        if chave is None:
            return Resolucao(fonte, None, ident, detalhe="dispositivo não reconhecido")
        linhas = c.execute(
            text("""SELECT t.id, t.chave_dispositivo, d.versao FROM trecho t
            JOIN documento_fonte d ON d.id = t.documento_id
            WHERE d.identificador = :i AND t.vigencia @> CAST(:d AS date)
                  AND (d.tipo = 'nt' OR d.status = 'ativo')
              AND (t.chave_dispositivo = :c OR t.chave_dispositivo LIKE :p)
            ORDER BY t.chave_dispositivo"""),
            {"i": ident, "d": data_ref, "c": chave, "p": chave + ".%"},
        ).all()
        r = Resolucao(fonte, chave, ident, [x.id for x in linhas])
        if not linhas:
            existe = c.execute(
                text("""SELECT min(lower(t.vigencia)), max(upper(t.vigencia)) FROM trecho t
                JOIN documento_fonte d ON d.id = t.documento_id
                WHERE d.identificador = :i AND (t.chave_dispositivo = :c
                  OR t.chave_dispositivo LIKE :p)"""),
                {"i": ident, "c": chave, "p": chave + ".%"},
            ).one()
            r.detalhe = (
                f"chave existe, mas fora da vigência em {data_ref} ({existe[0]} a {existe[1]})"
                if existe[0]
                else "chave não encontrada"
            )
        else:
            versoes = sorted({x.versao for x in linhas})
            r.detalhe = f"{len(linhas)} trecho(s), versão {', '.join(versoes)}"
        return r


def conferir(engine: Engine, arquivo: Path) -> tuple[str, int]:
    dados: dict[str, Any] = yaml.safe_load(arquivo.read_text(encoding="utf-8"))
    perguntas = dados["perguntas"]
    falhas = 0
    linhas = [
        "# Eval: fontes esperadas conferidas contra a base",
        "",
        f"Gerado por `python -m chatrt_ingest conferir-eval`. {len(perguntas)} perguntas. Uma "
        "fonte resolve quando existe trecho com a chave do dispositivo (ou filho dela) vigente na "
        "data de referência da pergunta.",
        "",
        "| id | data | abster | fonte esperada | resultado |",
        "|---|---|---|---|---|",
    ]
    for p in perguntas:
        data_ref = p["data_referencia"]
        if not p["fontes_esperadas"]:
            linhas.append(
                f"| {p['id']} | {data_ref} | {'sim' if p['deve_abster'] else 'não'} | — | "
                f"{'ok (abstenção)' if p['deve_abster'] else 'SEM FONTE'} |"
            )
            falhas += 0 if p["deve_abster"] else 1
            continue
        for f in p["fontes_esperadas"]:
            r = resolver(engine, f, data_ref)
            falhas += 0 if r.ok else 1
            linhas.append(
                f"| {p['id']} | {data_ref} | {'sim' if p['deve_abster'] else 'não'} | {f} | "
                f"{'ok' if r.ok else 'FALHA'}: `{r.chave}`, {r.detalhe} |"
            )
    linhas += ["", f"**Fontes não resolvidas: {falhas}.**"]
    return "\n".join(linhas) + "\n", falhas


def revisao(engine: Engine, arquivo: Path) -> str:
    """docs/revisao-eval.md: cada pergunta, a resposta esperada e o TEXTO INTEGRAL dos trechos-fonte
    vigentes na data de referência; perguntas de interpretação jurídica em destaque."""
    dados: dict[str, Any] = yaml.safe_load(arquivo.read_text(encoding="utf-8"))
    perguntas = sorted(dados["perguntas"], key=lambda p: p["id"])
    interp = [p for p in perguntas if p.get("interpretacao")]
    out = [
        "# Revisão do eval",
        "",
        "Gerado por `python -m chatrt_ingest revisao-eval`. Para cada pergunta: a resposta",
        "esperada e, ao lado, o texto integral dos trechos-fonte **vigentes na data de",
        "referência**, "
        "como estão na base. Marque `validado: true` em `eval/perguntas.yaml` depois de conferir.",
        "",
        f"**{len(interp)} perguntas dependem de interpretação jurídica** (⚖️): "
        + ", ".join(p["id"] for p in interp)
        + ".",
        "",
    ]
    with engine.connect() as c:
        for p in perguntas:
            marca = " ⚖️" if p.get("interpretacao") else ""
            out += [
                f"## {p['id']}{marca}: {p['pergunta'].strip()}",
                "",
                f"- **Data de referência:** {p['data_referencia']}"
                + (" · **deve abster-se**" if p["deve_abster"] else ""),
            ]
            if p.get("interpretacao"):
                out.append(f"- ⚖️ **Interpretação jurídica:** {p['interpretacao']}")
            out += ["", "**Resposta esperada**", "", p["resposta_esperada"].strip(), ""]
            if not p["fontes_esperadas"]:
                out += ["_Sem fontes: a base não cobre o assunto._", ""]
            for f in p["fontes_esperadas"]:
                r = resolver(engine, f, p["data_referencia"])
                out += [f"**Fonte: {f}** ({'ok' if r.ok else 'NÃO RESOLVIDA'}: {r.detalhe})", ""]
                if not r.ok:
                    continue
                trechos = c.execute(
                    text("""SELECT t.id, t.caminho_hierarquico, t.vigencia, t.texto, d.versao
                    FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
                    WHERE t.id = ANY(:ids) ORDER BY t.ordem, t.chave_dispositivo"""),
                    {"ids": r.trechos[:60]},
                ).all()
                for t in trechos:
                    texto = t.texto.replace("\n", " ").strip()
                    fim = t.vigencia.upper if t.vigencia.upper else "∞"
                    vig = f"[{t.vigencia.lower}, {fim})"
                    out += [f"> **[{t.id}] {t.caminho_hierarquico}** — vigência {vig}", ">"]
                    out += [f"> {texto}", ""]
                if len(r.trechos) > 60:
                    out += [f"_(+{len(r.trechos) - 60} trechos omitidos)_", ""]
                if r.chave and r.chave.startswith("regra:"):
                    sit = c.execute(
                        text("""SELECT rv.modelo, rv.crt, rv.situacao, rv.vigencia_inicio,
                            rv.vigencia_fim FROM regra_vigencia rv
                        JOIN regra_validacao rr ON rr.id = rv.regra_validacao_id
                        WHERE rr.trecho_id = ANY(:ids) ORDER BY 1, 2"""),
                        {"ids": r.trechos},
                    ).all()
                    if sit:
                        out.append(
                            "Situação (`regra_vigencia`): "
                            + "; ".join(
                                f"{x.modelo}/CRT {x.crt}: {x.situacao}"
                                + (f" desde {x.vigencia_inicio}" if x.vigencia_inicio else "")
                                + (f" até {x.vigencia_fim}" if x.vigencia_fim else "")
                                for x in sit
                            )
                        )
                        out.append("")
            out.append("---")
            out.append("")
    return "\n".join(out) + "\n"
