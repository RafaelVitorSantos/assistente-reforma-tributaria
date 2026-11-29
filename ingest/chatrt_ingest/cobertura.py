"""Cobertura dos parsers: o que o parser extraiu x uma contagem INDEPENDENTE feita na fonte.

- Leis (Planalto): rótulos "Art. N" no início dos parágrafos <p> do HTML (inclui redações riscadas e
  texto citado de outras normas) x artigos que o parser extraiu (próprios + citados).
- NTs: linhas do texto da página (sem o riscado) que começam com um código de regra e trazem
  "Obrig."/"Facult." (assinatura de uma linha de regra) x regras extraídas. Mais: modelo (coluna,
  derivado, incerto), leiaute com XPath, seções.
- Atos: linhas com rótulo de dispositivo (Art., §, inciso, alínea, item) x dispositivos extraídos.
"""

from __future__ import annotations

import html as html_mod
import io
import re
from collections import Counter
from pathlib import Path

import pdfplumber
from sqlalchemy import Engine, text

from chatrt_ingest.atos.pipeline_atos import CATALOGO_ATOS
from chatrt_ingest.fontes.catalogo import CATALOGO, ORDEM_CORPUS
from chatrt_ingest.fontes.planalto import DIR_BRUTO
from chatrt_ingest.parsers import parse_planalto
from chatrt_ingest.parsers.ato_pdf import parse_ato, texto_pdf
from chatrt_ingest.parsers.nt_pdf import (
    extrair_leiaute,
    extrair_regras,
    pagina_sem_riscado,
)

_RX_ART_P = re.compile(r"^\s*[“\"]?Art\.\s*(\d+)(?:\s*[º°o])?(?:-([A-Z]))?", re.I)
_RX_LINHA_REGRA = re.compile(r"^([0-9A-Z]{1,4}\d{0,3}[a-z]?-\d{2,3})\s.*\b(Obrig|Facult)", re.I)
_RX_ROTULO_ATO = re.compile(
    r"^(Art\.\s*\d+|§\s*\d+|Parágrafo único|[IVXLC]+\s+[-–]\s|[a-z]\)\s|\d+\.\s)"
)


def _mais_recente(pasta: Path, padrao: str) -> Path | None:
    arquivos = sorted(pasta.glob(padrao), key=lambda p: p.stat().st_mtime)
    return arquivos[-1] if arquivos else None


def _artigos_no_html(conteudo: bytes) -> set[str]:
    doc = conteudo.decode("latin-1", errors="replace")
    out: set[str] = set()
    for p in re.findall(r"<p\b[^>]*>(.*?)</p>", doc, re.S | re.I):
        txt = html_mod.unescape(re.sub(r"<[^>]+>", "", p))
        txt = re.sub(r"\s+", " ", txt)
        if m := _RX_ART_P.match(txt):
            out.add(m.group(1) + (f"-{m.group(2).lower()}" if m.group(2) else ""))
    return out


def cobertura_leis() -> list[str]:
    linhas = [
        "## Leis (Planalto)",
        "",
        "| norma | artigos no HTML | extraídos (próprios + citados) | no HTML e não extraídos | "
        "dispositivos | avisos do parser |",
        "|---|---:|---:|---|---:|---:|",
    ]
    for slug in ORDEM_CORPUS:
        f = CATALOGO[slug]
        arq = _mais_recente(DIR_BRUTO / f.slug, "*.htm")
        if arq is None:
            linhas.append(f"| {f.identificador} | — | — | arquivo bruto ausente | — | — |")
            continue
        bruto = arq.read_bytes()
        norma = parse_planalto(bruto)
        no_html = _artigos_no_html(bruto)
        # artigo próprio ("art12…") ou citado ("art3.cit.art37.par17": o cabeçalho pontilhado
        # "Art. 37. ……" não vira dispositivo, mas os parágrafos alterados sim)
        extraidos: set[str] = set()
        for d in norma.dispositivos:
            extraidos.update(re.findall(r"(?:^|\.cit\.)art([0-9]+(?:-[a-z])?)", d.chave))
        faltam = sorted(no_html - extraidos, key=lambda x: (len(x), x))
        linhas.append(
            f"| {f.identificador} | {len(no_html)} | {len(no_html & extraidos)} | "
            f"{', '.join(faltam[:15]) or 'nenhum'}{' …' if len(faltam) > 15 else ''} | "
            f"{len(norma.dispositivos)} | {len(norma.avisos)} |"
        )
    return linhas


def _linhas_de_regra_no_pdf(conteudo: bytes) -> set[str]:
    out: set[str] = set()
    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        for pg in pdf.pages:
            for ln in (pagina_sem_riscado(pg).extract_text() or "").splitlines():
                if m := _RX_LINHA_REGRA.match(ln.strip()):
                    out.add(m.group(1))
    return out


def cobertura_nts(engine: Engine) -> list[str]:
    with engine.connect() as c:
        ativos = c.execute(
            text("""SELECT d.id, d.identificador, d.versao FROM documento_fonte d
            WHERE d.tipo = 'nt' AND d.status = 'ativo' ORDER BY d.identificador""")
        ).all()
        secoes_db: dict[int, int] = dict(
            c.execute(
                text(
                    "SELECT documento_id, count(*) FROM trecho WHERE tipo_trecho = 'secao'"
                    " GROUP BY 1"
                )
            ).all()
        )
        situacoes = {
            (x.doc, x.situacao): x.n
            for x in c.execute(
                text("""SELECT r.nt_id AS doc, rv.situacao, count(*) AS n FROM regra_vigencia rv
                JOIN regra_validacao r ON r.id = rv.regra_validacao_id GROUP BY 1, 2""")
            )
        }
    linhas = [
        "## Notas Técnicas (versão ativa)",
        "",
        "| NT | linhas de regra no PDF | extraídas | no PDF e não extraídas | extraídas a mais | "
        "modelo: coluna / derivado / sem | leiaute (com XPath) | seções |",
        "|---|---:|---:|---|---|---|---|---:|",
    ]
    vig = [
        "",
        "Situação das linhas de `regra_vigencia` (8 por regra):",
        "",
        "| NT | definida | implementação futura | não aplicável | incerta | sem efeitos |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for d in ativos:
        numero = d.identificador.split()[-1]
        arq = DIR_BRUTO / "portal_nfe" / f"nt{numero}_v{d.versao}.pdf"
        if not arq.exists():
            continue
        conteudo = arq.read_bytes()
        regras = extrair_regras(conteudo).regras
        cods = {r.codigo.split("~")[0] for r in regras}
        no_pdf = _linhas_de_regra_no_pdf(conteudo)
        faltam = sorted(no_pdf - cods)
        amais = sorted(cods - no_pdf)
        mod = Counter(
            "derivado" if r.modelos_fonte else ("coluna" if r.modelos else "sem") for r in regras
        )
        lei = extrair_leiaute(conteudo)
        linhas.append(
            f"| {d.identificador} v{d.versao} | {len(no_pdf)} | {len(regras)} | "
            f"{', '.join(faltam[:12]) or 'nenhuma'}{' …' if len(faltam) > 12 else ''} | "
            f"{', '.join(amais[:8]) or 'nenhuma'}{' …' if len(amais) > 8 else ''} | "
            f"{mod['coluna']} / {mod['derivado']} / {mod['sem']} | "
            f"{len(lei)} ({sum(1 for x in lei if x.xpath)}) | {secoes_db.get(d.id, 0)} |"
        )
        vig.append(
            f"| {d.identificador} | "
            + " | ".join(
                str(situacoes.get((d.id, s), 0))
                for s in (
                    "definida",
                    "implementacao_futura",
                    "nao_aplicavel",
                    "incerta",
                    "sem_efeitos",
                )
            )
            + " |"
        )
    return linhas + vig


def cobertura_atos() -> list[str]:
    linhas = [
        "## Atos Conjuntos",
        "",
        "| ato | linhas com rótulo no PDF | dispositivos extraídos | nova redação (NR) |",
        "|---|---:|---:|---:|",
    ]
    for f in CATALOGO_ATOS:
        arq = DIR_BRUTO / "atos" / f.arquivo
        if not arq.exists():
            continue
        txt = texto_pdf(arq.read_bytes())
        rotulos = sum(
            1
            for ln in txt.splitlines()
            if _RX_ROTULO_ATO.match(ln.strip().lstrip("“"))
            and not re.match(r"^[.\s]+$", ln)
            and not re.fullmatch(r"\d+ de \d+", ln.strip())
            and "....." not in ln  # dispositivo "mantido" do bloco (NR): só pontilhado
        )
        ato = parse_ato(txt)
        linhas.append(
            f"| {f.sigla} | {rotulos} | {len(ato.dispositivos) + len(ato.nova_redacao)} | "
            f"{len(ato.nova_redacao)} |"
        )
    return linhas


def relatorio(engine: Engine) -> str:
    partes = [
        "# Cobertura dos parsers",
        "",
        "Gerado por `python -m chatrt_ingest cobertura`. Cada linha compara o que o parser extraiu "
        "com "
        "uma contagem independente feita na própria fonte (ver o docstring de "
        "`chatrt_ingest/cobertura.py`). A contagem independente é aproximada: serve para achar "
        "perdas, não é verdade absoluta.",
        "",
        *cobertura_leis(),
        "",
        *cobertura_nts(engine),
        "",
        *cobertura_atos(),
    ]
    return "\n".join(partes) + "\n"
