"""CLI de ingestão.

    python -m chatrt_ingest rascunho-vigencia [--fonte lc214 ...] [--sobrescrever]
    python -m chatrt_ingest ingerir [--fonte lc214 ...] [--arquivo pagina.htm]
    python -m chatrt_ingest embutir [--lote 256] [--semear-cache]
    python -m chatrt_ingest corpus [--sem-embeddings]  # corpus inicial completo, na ordem certa
    python -m chatrt_ingest ingerir-nt [--nt 2025.002 ...]  # todas as versões, do Portal NF-e
    python -m chatrt_ingest ingerir-avisos [--arquivo pagina.html]  # avisos do Portal DF-e
    python -m chatrt_ingest coletar [--origem manual]  # um ciclo de coleta (Fase 4)
    python -m chatrt_ingest agendador [--hora 4]  # laço do contêiner coletor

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
from sqlalchemy import Engine, create_engine, text

from chatrt_ingest.atos.pipeline_atos import CATALOGO_ATOS, ingerir_atos
from chatrt_ingest.avisos.parser import URL_AVISOS_NFE, Aviso, parse_avisos
from chatrt_ingest.avisos.pipeline import aplicar_avisos, ingerir_avisos
from chatrt_ingest.cobertura import relatorio as relatorio_cobertura
from chatrt_ingest.embutir import embutir_pendentes, semear_cache
from chatrt_ingest.eval_conferir import conferir as conferir_eval
from chatrt_ingest.eval_conferir import revisao as revisao_eval
from chatrt_ingest.fontes.catalogo import CATALOGO, DIR_VIGENCIA, ORDEM_CORPUS, FonteLei
from chatrt_ingest.fontes.planalto import DIR_BRUTO, baixar, salvar_bruto
from chatrt_ingest.fontes.portal_nfe import (
    LISTA_INFORMES_TECNICOS,
    RX_INFORME_TECNICO,
    PortalNFe,
    chave_versao,
)
from chatrt_ingest.nt.pipeline_nt import (
    FonteNT,
    VersaoNT,
    ingerir_nt,
    processar_pdf,
    vincular_secao_mei,
)
from chatrt_ingest.nt.precedencia import aplicar as aplicar_precedencia
from chatrt_ingest.nt.precedencia import marcar_alerta_adiamento
from chatrt_ingest.nt.precedencia import relatorio as relatorio_precedencia
from chatrt_ingest.nt.relatorio import relatorio_diferencas, relatorio_grupo_ibscbs
from chatrt_ingest.parsers import parse_planalto
from chatrt_ingest.pipeline import ingerir_lei
from chatrt_ingest.tabelas.pipeline_tabelas import (
    URL_SVRS_CLASSIFICACAO,
    URL_SVRS_CREDITO,
    ingerir_tabelas,
)
from chatrt_ingest.validar_ingestao import validar as validar_ingestao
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
        r = ingerir_lei(
            engine,
            f,
            conteudo,
            origem=getattr(args, "origem", "manual"),
            conteudo_compilado=compilado,
        )
        print(
            f"{f.identificador}: {r.status} | documento {r.documento_id} | {r.trechos} trechos | "
            f"{len(r.avisos)} avisos | log {r.log_id}"
        )
        for a in r.avisos[:10]:
            print(f"   aviso: {a}")


TODOS_CRTS = frozenset({1, 2, 3, 4})
FONTES_NT = {
    # a NT 2026.005 (Simples Nacional) entra ANTES: define CRT 1/2 e o MEI sem grupo IBSCBS
    "2026.005": FonteNT(
        "2026.005",
        "nfe",
        frozenset({1, 2, 3}),
        historico=True,
        camada_legal_simples=True,
        secoes=True,  # seção 2.3 (MEI sem grupo IBSCBS) precisa ser citável
    ),
    "2025.002": FonteNT("2025.002", "nfe", frozenset({3})),
    # NTs posteriores (especialista, 28/11/2026): a data da NT vale para TODOS os CRTs, salvo
    # restrição na própria regra; o CRT 4 no grupo IBSCBS continua nao_aplicavel (NT 2026.005)
    "2026.002": FonteNT("2026.002", "nfe", TODOS_CRTS),
    "2026.006": FonteNT("2026.006", "nfe", TODOS_CRTS, historico=True),
    "2026.007": FonteNT("2026.007", "nfe", TODOS_CRTS),
    "2026.008": FonteNT("2026.008", "nfe", TODOS_CRTS, historico=True),
    "2026.010": FonteNT("2026.010", "nfe", TODOS_CRTS, secoes=True),
}


def todas_fontes_nt(engine: Engine) -> dict[str, FonteNT]:
    """`FONTES_NT` (curadoria manual) + as NTs da curadoria automática (ADR 0026), depois delas. A
    manual prevalece para o mesmo número."""
    from chatrt_ingest.curadoria import configuracoes_nt

    todas = dict(FONTES_NT)
    for numero, cfg in configuracoes_nt(engine).items():
        todas.setdefault(
            numero,
            FonteNT(
                numero,
                cfg["escopo"],
                frozenset(cfg["crts"]),
                historico=cfg["historico"],
                secoes=cfg.get("secoes", False),
                incerta=cfg["incerta"],
            ),
        )
    return todas


def cmd_ingerir_nt(args: argparse.Namespace) -> None:
    engine = _engine()
    portal = PortalNFe()
    itens = portal.listar()
    fontes = todas_fontes_nt(engine)
    for numero in sorted(args.nt or fontes, key=list(fontes).index):
        fonte = fontes[numero]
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
        r = ingerir_nt(engine, fonte, versoes, origem=getattr(args, "origem", "manual"))
        print(
            f"NT {numero}: {len(versoes)} versões | novas {r.versoes_novas} | já existentes "
            f"{len(r.versoes_existentes)} | avisos {r.avisos[:5]}"
        )
        for versao, d in r.diferencas.items():
            print(f"   v{versao}: {d}")
    _aplicar_avisos()  # camada mais alta: antes da precedência entre NTs (ADR 0019)
    cmd_precedencia_nt(args)
    print(f"linhas do MEI ligadas à NT 2026.005 seção 2.3: {vincular_secao_mei(_engine())}")
    print(f"linhas com alerta de adiamento (03/08/2026): {marcar_alerta_adiamento(_engine())}")


def _aplicar_avisos() -> None:
    r = aplicar_avisos(_engine())
    print(
        f"avisos do Portal DF-e: {r.linhas_regra} linhas de regra_vigencia com data adiada "
        f"{r.por_nt}, {r.linhas_precedencia} encerramentos por precedência movidos, "
        f"{r.documentos_nt} versões de NT com início de vigência adiado"
    )


def cmd_ingerir_avisos(args: argparse.Namespace) -> None:
    conteudo = Path(args.arquivo).read_bytes() if args.arquivo else baixar(URL_AVISOS_NFE)
    bruto = salvar_bruto("portal_dfe_avisos", conteudo, "html")
    avisos = parse_avisos(conteudo)
    r = ingerir_avisos(_engine(), avisos)
    print(
        f"avisos do Portal DF-e ({bruto}): {len(avisos)} na página, {len(r.novos)} novos, "
        f"{r.existentes} já na base"
    )
    pendentes = {a.id: a for a in r.avisos_pendentes}
    for p in r.pendentes_curadoria:
        aviso = pendentes[p.split(" ", 1)[0]]
        resolvido = _curar_aviso(aviso)
        if resolvido:
            print(f"   curadoria automática: {p} -> {resolvido}")
        else:
            print(f"   curadoria pendente (efeito na vigência?): {p}")
    _aplicar_avisos()


def _curar_aviso(aviso: Aviso) -> str | None:
    """Curadoria automática do aviso (ADR 0026). None: fica pendente (sem credencial ou erro)."""
    from chatrt_ingest.avisos.pipeline import aplicar_efeitos_automaticos
    from chatrt_ingest.curadoria import curar_aviso, desfeita

    engine = _engine()
    if desfeita(engine, "aviso", aviso.id):
        return None  # desfeita na tela: fica para a curadoria manual
    try:
        v = curar_aviso(engine, aviso.id, aviso.data, aviso.texto)
    except Exception as exc:  # sem credencial, LLM fora do ar: a curadoria fica pendente
        print(f"   curadoria automática indisponível ({type(exc).__name__}: {exc})")
        return None
    aplicar_efeitos_automaticos(engine, aviso, v.aplicado["efeitos"])
    efeitos = ", ".join(f"{e['nt']} v{e['versao']} {e['efeito']}" for e in v.aplicado["efeitos"])
    return f"{v.veredito} ({efeitos or 'sem efeito em NF-e/NFC-e'})"


def cmd_precedencia_nt(_args: argparse.Namespace) -> None:
    r = aplicar_precedencia(_engine())
    destino = Path("docs/relatorios/precedencia-entre-nts.md")
    destino.write_text(relatorio_precedencia(_engine(), r), encoding="utf-8")
    print(f"precedência entre NTs: {len(r.vencedoras)} códigos, {len(r.mudancas)} linhas alteradas")


def cmd_relatorio_nt(args: argparse.Namespace) -> None:
    fonte = FONTES_NT[args.nt]
    md = relatorio_diferencas(_engine(), fonte.identificador, fonte.escopo)
    destino = Path("docs/relatorios") / f"nt-{fonte.numero}-{fonte.escopo}-diferencas.md"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(md, encoding="utf-8")
    print(f"relatório gravado em {destino}")


def cmd_relatorio_ibscbs(args: argparse.Namespace) -> None:
    fonte = FONTES_NT[args.nt]
    pdf = DIR_BRUTO / "portal_nfe" / f"nt{fonte.numero}_v{args.versao}.pdf"
    regras, _cron, leiaute = processar_pdf(pdf.read_bytes())
    with _engine().connect() as conn:
        anteriores = set(
            conn.execute(
                text("""SELECT DISTINCT r.codigo FROM regra_vigencia rv
                JOIN regra_validacao r ON r.id = rv.regra_validacao_id
                JOIN documento_fonte d ON d.id = r.nt_id
                WHERE d.identificador = :i AND d.escopo = :e AND d.versao = :v
                  AND rv.crt = 4 AND rv.situacao = 'nao_aplicavel'
                  AND rv.fonte LIKE 'nt:2026.005%'"""),
                {"i": fonte.identificador, "e": fonte.escopo, "v": args.versao},
            ).scalars()
        )
    md = relatorio_grupo_ibscbs(
        fonte.numero, args.versao, regras, leiaute, anteriores if args.com_base else None
    )
    destino = Path("docs/relatorios") / f"nt-{fonte.numero}-{fonte.escopo}-grupo-ibscbs.md"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(md, encoding="utf-8")
    print(f"relatório gravado em {destino}")


def cmd_ingerir_atos(args: argparse.Namespace) -> None:
    conteudos = {}
    for f in CATALOGO_ATOS:
        destino = DIR_BRUTO / "atos" / f.arquivo
        if not destino.exists():
            destino.parent.mkdir(parents=True, exist_ok=True)
            destino.write_bytes(baixar(f.url))
        conteudos[f.sigla] = destino.read_bytes()
    r = ingerir_atos(_engine(), conteudos, forcar=args.forcar)
    if r.pulado:
        print("atos já ingeridos com o mesmo conteúdo (use --forcar para regravar)")
    else:
        print(f"atos: {r.documentos} | trechos {r.trechos} | obrigatoriedades {r.obrigatoriedades}")


def cmd_cobertura(_args: argparse.Namespace) -> None:
    destino = Path("docs/relatorios/cobertura-parser.md")
    destino.write_text(relatorio_cobertura(_engine()), encoding="utf-8")
    print(f"cobertura gravada em {destino}")


def cmd_validar_ingestao(_args: argparse.Namespace) -> None:
    rel = validar_ingestao(_engine())
    print(rel.texto())
    if rel.falhas:
        raise SystemExit(1)


def cmd_revisao_eval(_args: argparse.Namespace) -> None:
    destino = Path("docs/revisao-eval.md")
    destino.write_text(revisao_eval(_engine(), Path("eval/perguntas.yaml")), encoding="utf-8")
    print(f"revisão do eval gravada em {destino}")


def cmd_conferir_eval(_args: argparse.Namespace) -> None:
    md, falhas = conferir_eval(_engine(), Path("eval/perguntas.yaml"))
    Path("docs/relatorios/eval-conferencia.md").write_text(md, encoding="utf-8")
    print(f"eval conferido: {falhas} fontes não resolvidas (docs/relatorios/eval-conferencia.md)")
    if falhas:
        raise SystemExit(1)


def cmd_ingerir_tabelas(args: argparse.Namespace) -> None:
    portal = PortalNFe()
    itens = [
        i
        for i in portal.listar(LISTA_INFORMES_TECNICOS, RX_INFORME_TECNICO)
        if i.numero == "2025.002" and i.vigente
    ]
    if not itens:
        raise SystemExit("IT 2025.002: nenhuma versão vigente no Portal NF-e")
    item = max(itens, key=lambda i: chave_versao(i.versao))
    destino = DIR_BRUTO / "portal_nfe" / f"it2025.002_v{item.versao}.pdf"
    if not destino.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)  # base vazia: a pasta ainda não existe
        destino.write_bytes(portal.baixar_pdf(item.url))
    classificacao = baixar(URL_SVRS_CLASSIFICACAO).decode("utf-8")
    credito = baixar(URL_SVRS_CREDITO).decode("utf-8")
    salvar_bruto("svrs", classificacao.encode("utf-8"), "html")
    salvar_bruto("svrs", credito.encode("utf-8"), "html")
    r = ingerir_tabelas(
        _engine(), item, destino.read_bytes(), classificacao, credito, forcar=args.forcar
    )
    print(
        f"IT 2025.002 v{r.versao}: {'já ingerido' if r.pulado else 'ingerido'} | CST {r.cst} | "
        f"cClassTrib {r.cclasstrib} ({r.ligadas_a_lei} ligadas à LC 214) | cCredPres "
        f"{r.ccredpres} | seções {r.secoes} | avisos {r.avisos[:5]}"
    )


def cmd_avaliar_busca(args: argparse.Namespace) -> None:
    from chatrt_ingest.avaliar_busca import avaliar

    destino = Path("docs/relatorios/eval-recuperacao.md")
    destino.write_text(
        avaliar(Path("eval/perguntas.yaml"), com_reranker=args.reranker, k=args.k), encoding="utf-8"
    )
    print(f"eval de recuperação gravado em {destino}")


def cmd_avaliar_modos(args: argparse.Namespace) -> None:
    from chatrt_ingest.avaliar_modos import avaliar as avaliar_modos
    from chatrt_ingest.avaliar_modos import metricas

    md, resultados = avaliar_modos(
        Path("eval/casos_modos.yaml"), com_llm=args.com_llm, ids=args.ids or None
    )
    destino = Path("docs/relatorios/eval-modos.md")
    destino.write_text(md, encoding="utf-8")
    m = metricas(resultados)
    erros = sum(v["erros"] for v in m["por_modo"].values()) + m["nao_rodaram"]
    print(
        f"avaliação por modo gravada em {destino}: {len(resultados)} caso(s), {erros} com erro, "
        f"{len(m['deveria_ter_chamado_pessoa'])} sem encaminhamento devido"
    )
    if erros:
        sys.exit(1)


def cmd_avaliar_chat(args: argparse.Namespace) -> None:
    from chatrt_ingest.avaliar_chat import avaliar as avaliar_chat

    md, resultados = avaliar_chat(
        Path("eval/perguntas.yaml"),
        args.ids or None,
        Path(args.reaproveitar) if args.reaproveitar else None,
    )
    destino = Path("docs/relatorios/eval-llm.md")
    destino.write_text(md, encoding="utf-8")
    invalidas = sum(r.citacoes_invalidas for r in resultados)
    print(f"eval do LLM gravado em {destino}: {invalidas} citação(ões) alucinada(s)")
    if invalidas:
        sys.exit(1)  # citação alucinada é falha grave (PROMPT.md)


def cmd_coletar(args: argparse.Namespace) -> None:
    from chatrt_ingest.coletor import coletar

    resultados = coletar(_engine(), args.origem)
    for r in resultados:
        print(f"{r.passo}: {r.status} ({r.documentos_novos} documentos novos) {r.mensagem or ''}")
        for c in r.curadoria:
            print(f"   curadoria pendente: {c}")
    if any(r.status == "falha" for r in resultados):
        sys.exit(1)


def cmd_corpus(args: argparse.Namespace) -> None:
    """Corpus inicial completo (base vazia). Retomável: o que já foi ingerido não se repete."""
    from chatrt_ingest.coletor import CORPUS_INICIAL, coletar

    passos = [p for p in CORPUS_INICIAL if not (args.sem_embeddings and p[0] == "embeddings")]
    resultados = coletar(_engine(), "manual", passos)
    for r in resultados:
        print(f"{r.passo}: {r.status} ({r.documentos_novos} documentos novos) {r.mensagem or ''}")
    if args.sem_embeddings:
        print("embeddings não gerados: rode `python -m chatrt_ingest embutir` (retomável)")
    if any(r.status == "falha" for r in resultados):
        sys.exit(1)


def cmd_agendador(args: argparse.Namespace) -> None:
    from chatrt_ingest.coletor import agendador

    agendador(_engine(), args.hora)


def cmd_embutir(args: argparse.Namespace) -> None:
    provider = criar_provider(get_settings())
    if getattr(args, "semear_cache", False):
        lidos = semear_cache(_engine(), provider.identificador)
        print(f"cache semeado a partir de {lidos} trechos já embutidos")
    r = embutir_pendentes(_engine(), provider, lote=getattr(args, "lote", 256))
    print(
        f"embeddings: {r.trechos} trechos, {r.calculados} textos calculados, "
        f"{r.reaproveitados} trechos do cache"
    )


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
    e.add_argument(
        "--semear-cache",
        action="store_true",
        help="antes, copia para o cache os vetores já gravados em trechos (uso único)",
    )
    nt = sub.add_parser("ingerir-nt", help="ingere todas as versões de NTs do Portal NF-e")
    nt.add_argument("--nt", action="append", choices=sorted(FONTES_NT))
    rel = sub.add_parser("relatorio-nt", help="relatório de diferenças por versão (Markdown)")
    rel.add_argument("--nt", default="2025.002", choices=sorted(FONTES_NT))
    ib = sub.add_parser("relatorio-ibscbs", help="grupo IBSCBS: heurística × leiaute (Markdown)")
    ib.add_argument("--nt", default="2025.002", choices=sorted(FONTES_NT))
    ib.add_argument("--versao", required=True)
    ib.add_argument(
        "--com-base", action="store_true", help="compara com o CRT 4 gravado na base (antes)"
    )
    av = sub.add_parser("avaliar-busca", help="eval de recuperação (acerto@k, MRR, latência)")
    av.add_argument("--reranker", action="store_true", help="mede também com o cross-encoder")
    av.add_argument("--k", type=int, default=10)
    co = sub.add_parser(
        "coletar", help="um ciclo de coleta: leis, NTs, tabelas, avisos, embeddings"
    )
    co.add_argument("--origem", choices=["agendada", "manual"], default="manual")
    ag = sub.add_parser("agendador", help="laço do coletor: coleta diária + pedidos da tela admin")
    ag.add_argument("--hora", type=int, default=4, help="hora da coleta diária (Brasília)")
    sub.add_parser("validar-ingestao", help="confere AO VIVO as fontes oficiais x o banco")
    sub.add_parser("cobertura", help="cobertura dos parsers x contagem independente na fonte")
    ac = sub.add_parser("avaliar-chat", help="eval do LLM: citação, abstenção, alucinação (custa)")
    ac.add_argument("--ids", nargs="*", help="só estas perguntas (rt-001 …)")
    ac.add_argument(
        "--reaproveitar",
        help="bruto anterior (data/eval/llm-*.json): reconfere sem chamar o LLM; refaz só os erros",
    )
    am = sub.add_parser(
        "avaliar-modos", help="casos por modo: acertos, erros e encaminhamento (sem LLM por padrão)"
    )
    am.add_argument("--com-llm", action="store_true", help="roda também os casos de chat (custa)")
    am.add_argument("--ids", nargs="*", help="só estes casos")
    sub.add_parser("revisao-eval", help="docs/revisao-eval.md: pergunta x texto integral da fonte")
    sub.add_parser("conferir-eval", help="fontes esperadas do eval x base (data de referência)")
    tb = sub.add_parser("ingerir-tabelas", help="IT 2025.002: CST, cClassTrib, cCredPres")
    tb.add_argument("--forcar", action="store_true")
    sub.add_parser("precedencia-nt", help="mesmo código de regra em mais de uma NT (ADR 0012)")
    avs = sub.add_parser("ingerir-avisos", help="avisos do Portal DF-e (SVRS) + efeito nas NTs")
    avs.add_argument("--arquivo", help="página de avisos salva (em vez de baixar)")
    at = sub.add_parser(
        "ingerir-atos", help="Atos Conjuntos RFB/CGIBS 4 e 7/2026 + obrigatoriedade"
    )
    at.add_argument("--forcar", action="store_true")
    c = sub.add_parser(
        "corpus", help="corpus inicial completo: leis, atos, tabelas, NTs, avisos e embeddings"
    )
    c.add_argument("--sem-embeddings", action="store_true", help="para depois, com `embutir`")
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
    elif args.cmd == "relatorio-ibscbs":
        cmd_relatorio_ibscbs(args)
    elif args.cmd == "avaliar-busca":
        cmd_avaliar_busca(args)
    elif args.cmd == "validar-ingestao":
        cmd_validar_ingestao(args)
    elif args.cmd == "cobertura":
        cmd_cobertura(args)
    elif args.cmd == "revisao-eval":
        cmd_revisao_eval(args)
    elif args.cmd == "conferir-eval":
        cmd_conferir_eval(args)
    elif args.cmd == "ingerir-tabelas":
        cmd_ingerir_tabelas(args)
    elif args.cmd == "precedencia-nt":
        cmd_precedencia_nt(args)
    elif args.cmd == "avaliar-chat":
        cmd_avaliar_chat(args)
    elif args.cmd == "avaliar-modos":
        cmd_avaliar_modos(args)
    elif args.cmd == "coletar":
        cmd_coletar(args)
    elif args.cmd == "agendador":
        cmd_agendador(args)
    elif args.cmd == "ingerir-avisos":
        cmd_ingerir_avisos(args)
    elif args.cmd == "ingerir-atos":
        cmd_ingerir_atos(args)
    else:
        cmd_corpus(args)


if __name__ == "__main__":
    main()
