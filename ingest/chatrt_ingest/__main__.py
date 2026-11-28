"""CLI de ingestão.

    python -m chatrt_ingest rascunho-vigencia [--fonte lc214 ...] [--sobrescrever]
    python -m chatrt_ingest ingerir [--fonte lc214 ...] [--arquivo pagina.htm]
    python -m chatrt_ingest embutir [--lote 256]
    python -m chatrt_ingest corpus            # ingere o corpus inicial na ordem certa e embute
    python -m chatrt_ingest ingerir-nt [--nt 2025.002 ...]  # todas as versões, do Portal NF-e

Lê DATABASE_URL / EMBEDDING_* / VOYAGE_API_KEY do .env (app.config).
"""

from __future__ import annotations

import argparse
import logging
import sys
from datetime import date
from pathlib import Path

from app.config import get_settings
from app.db import url_sync
from app.embeddings import criar_provider
from app.logging_config import configurar_logging
from sqlalchemy import Engine, create_engine

from chatrt_ingest.embutir import embutir_pendentes
from chatrt_ingest.fontes.catalogo import CATALOGO, DIR_VIGENCIA, ORDEM_CORPUS, FonteLei
from chatrt_ingest.fontes.planalto import DIR_BRUTO, baixar, salvar_bruto
from chatrt_ingest.fontes.portal_nfe import PortalNFe, chave_versao
from chatrt_ingest.nt.pipeline_nt import FonteNT, VersaoNT, ingerir_nt
from chatrt_ingest.nt.relatorio import relatorio_diferencas
from chatrt_ingest.parsers import parse_planalto
from chatrt_ingest.pipeline import ingerir_lei
from chatrt_ingest.vigencia.rascunho import gerar_rascunho
from chatrt_ingest.vigencia.regras import carregar, para_yaml

log = logging.getLogger("chatrt_ingest")


def _fontes(slugs: list[str] | None) -> list[FonteLei]:
    slugs = slugs or ORDEM_CORPUS
    desconhecidas = [s for s in slugs if s not in CATALOGO]
    if desconhecidas:
        sys.exit(f"fonte(s) desconhecida(s): {desconhecidas}. Opções: {sorted(CATALOGO)}")
    return [CATALOGO[s] for s in sorted(slugs, key=ORDEM_CORPUS.index)]


def cmd_rascunho(args: argparse.Namespace) -> None:
    DIR_VIGENCIA.mkdir(parents=True, exist_ok=True)
    for f in _fontes(args.fonte):
        destino = f.arquivo_vigencia
        if destino.exists() and not args.sobrescrever:
            existente = carregar(destino)
            if any(r.validado for r in existente.regras):
                print(f"{destino.name}: tem regras validadas; use --sobrescrever para regerar")
                continue
        norma = parse_planalto(baixar(f.url))
        regras = gerar_rascunho(norma, f.identificador, f.clausula_efeitos)
        cab = (
            f"# RASCUNHO gerado em {date.today():%d/%m/%Y} a partir de {f.url}\n"
            f"# (cláusula de efeitos: {f.clausula_efeitos}).\n"
            "# Nada aqui vale como verdade até o especialista revisar e marcar `validado: true`.\n"
            "# Seletores: art58 (artigo inteiro) | art58:caput | art60.par3 | !exclusão |\n"
            "#            * (demais dispositivos).\n"
            "# inicio: data AAAA-MM-DD ou 'publicacao' (data da publicação no DOU).\n"
        )
        destino.write_text(para_yaml(regras, cab), encoding="utf-8")
        pendentes = sum(1 for r in regras.regras if r.nao_interpretado)
        print(
            f"{destino.name}: {len(regras.regras)} regras ({pendentes} com trecho não interpretado)"
        )


def _engine() -> Engine:
    return create_engine(url_sync(get_settings().database_url))


def cmd_ingerir(args: argparse.Namespace) -> None:
    engine = _engine()
    fontes = _fontes(args.fonte)
    if args.arquivo and len(fontes) != 1:
        sys.exit("--arquivo exige exatamente uma --fonte")
    for f in fontes:
        conteudo = Path(args.arquivo).read_bytes() if args.arquivo else baixar(f.url)
        salvar_bruto(f.slug, conteudo)
        compilado = baixar(f.url_compilado) if (f.url_compilado and not args.arquivo) else None
        r = ingerir_lei(engine, f, conteudo, origem="manual", conteudo_compilado=compilado)
        print(
            f"{f.identificador}: {r.status} | documento {r.documento_id} | {r.trechos} trechos | "
            f"{len(r.avisos)} avisos | log {r.log_id}"
        )
        for a in r.avisos[:10]:
            print(f"   aviso: {a}")


FONTES_NT = {
    # a NT 2026.005 (Simples Nacional) entra ANTES: define CRT 1/2 e o MEI sem grupo IBSCBS
    "2026.005": FonteNT("2026.005", "nfe", frozenset({1, 2, 3})),
    "2025.002": FonteNT("2025.002", "nfe", frozenset({3})),
}


def cmd_ingerir_nt(args: argparse.Namespace) -> None:
    engine = _engine()
    portal = PortalNFe()
    itens = portal.listar()
    for numero in sorted(args.nt or FONTES_NT, key=list(FONTES_NT).index):
        fonte = FONTES_NT[numero]
        versoes = []
        for item in sorted(
            (i for i in itens if i.numero == numero), key=lambda i: chave_versao(i.versao)
        ):
            destino = DIR_BRUTO / "portal_nfe" / f"nt{numero}_v{item.versao}.pdf"
            if not destino.exists():
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_bytes(portal.baixar_pdf(item.url))
            versoes.append(VersaoNT(item.versao, item.publicacao, item.url, destino.read_bytes()))
        if not versoes:
            print(f"NT {numero}: nenhuma versão encontrada no portal")
            continue
        r = ingerir_nt(engine, fonte, versoes)
        print(
            f"NT {numero}: {len(versoes)} versões | novas {r.versoes_novas} | já existentes "
            f"{len(r.versoes_existentes)} | avisos {r.avisos[:5]}"
        )
        for versao, d in r.diferencas.items():
            print(f"   v{versao}: {d}")


def cmd_relatorio_nt(args: argparse.Namespace) -> None:
    fonte = FONTES_NT[args.nt]
    md = relatorio_diferencas(_engine(), fonte.identificador, fonte.escopo)
    destino = Path("docs/relatorios") / f"nt-{fonte.numero}-{fonte.escopo}-diferencas.md"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(md, encoding="utf-8")
    print(f"relatório gravado em {destino}")


def cmd_embutir(args: argparse.Namespace) -> None:
    n = embutir_pendentes(_engine(), criar_provider(get_settings()), lote=args.lote)
    print(f"embeddings gerados: {n}")


def main(argv: list[str] | None = None) -> None:
    configurar_logging(get_settings().log_level)
    p = argparse.ArgumentParser(prog="chatrt_ingest")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("rascunho-vigencia", help="gera vigencia/dados/<fonte>.yaml (rascunho)")
    r.add_argument("--fonte", action="append")
    r.add_argument("--sobrescrever", action="store_true")
    i = sub.add_parser("ingerir", help="ingere leis do catálogo")
    i.add_argument("--fonte", action="append")
    i.add_argument("--arquivo")
    e = sub.add_parser("embutir", help="gera embeddings pendentes")
    e.add_argument("--lote", type=int, default=256)
    nt = sub.add_parser("ingerir-nt", help="ingere todas as versões de NTs do Portal NF-e")
    nt.add_argument("--nt", action="append", choices=sorted(FONTES_NT))
    rel = sub.add_parser("relatorio-nt", help="relatório de diferenças por versão (Markdown)")
    rel.add_argument("--nt", default="2025.002", choices=sorted(FONTES_NT))
    c = sub.add_parser("corpus", help="ingere o corpus inicial e embute")
    c.add_argument("--lote", type=int, default=256)
    args = p.parse_args(argv)
    if args.cmd == "rascunho-vigencia":
        cmd_rascunho(args)
    elif args.cmd == "ingerir":
        cmd_ingerir(args)
    elif args.cmd == "embutir":
        cmd_embutir(args)
    elif args.cmd == "ingerir-nt":
        cmd_ingerir_nt(args)
    elif args.cmd == "relatorio-nt":
        cmd_relatorio_nt(args)
    else:
        cmd_ingerir(argparse.Namespace(fonte=None, arquivo=None))
        cmd_embutir(args)


if __name__ == "__main__":
    main()
