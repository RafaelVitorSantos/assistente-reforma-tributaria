"""Coletor das fontes oficiais (Fase 4; PROMPT.md RF5; ADR 0023).

Um ciclo de coleta roda, nesta ordem: leis (Planalto), NTs (Portal NF-e), tabelas (IT 2025.002),
avisos (Portal DF-e) e embeddings pendentes. Cada passo grava uma linha em `ingestao_log`
(`fonte = 'coletor:<passo>'`) com o status, o que mudou e o que pede curadoria.

Novidade é detectada pelo hash do conteúdo, dentro de cada pipeline (nada é sobrescrito: conteúdo
novo cria versão nova e a anterior vira `substituido`). Aqui só se mede o efeito: se o passo criou
documentos novos, é `sucesso`; se não, `sem_novidade`.

Não fixa versões: as NTs e os informes vêm da lista atual do portal. Uma NT que o portal lista e que
não está em `FONTES_NT` aparece em "curadoria pendente": ela precisa de configuração
(CRTs, histórico) antes de entrar.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any

from app.config import arquivo_env, get_settings, recarregar_do_arquivo
from sqlalchemy import Engine, text

from chatrt_ingest import curadoria
from chatrt_ingest.fontes.portal_nfe import chave_versao

log = logging.getLogger(__name__)
BRASILIA = timezone(timedelta(hours=-3))  # sem horário de verão desde 2019
HORA_PADRAO = 4  # coleta diária às 04:00 de Brasília
DESDE = date(2025, 1, 1)  # NTs mais antigas não entram na curadoria

# NTs do Portal NF-e fora do escopo (reforma tributária do consumo), com o motivo. Conferido em
# 04/12/2026 lendo o início de cada PDF: nenhuma trata de IBS/CBS/IS (no máximo 2 menções).
# Uma NT que sair daqui precisa de entrada em FONTES_NT (CRTs, histórico). NTs novas fora daqui e
# de FONTES_NT passam pela curadoria automática (ADR 0026), que também decide o escopo.
NTS_FORA_DO_ESCOPO: dict[str, str] = {
    "2014.001": "EPEC (evento prévio de emissão em contingência)",
    "2014.002": "serviço de distribuição de DF-e",
    "2018.005": "leiaute geral NF-e/NFC-e (anterior à reforma)",
    "2019.001": "regras de validação gerais (anteriores à reforma)",
    "2020.001": "manifestação do destinatário",
    "2021.002": "Nota Fiscal Fácil",
    "2021.003": "validação de GTIN",
    "2022.002": "equiparação à exportação e outras regras gerais",
    "2023.001": "tributação monofásica sobre combustíveis (ICMS)",
    "2023.002": "emitente pessoa física com IE (NFC-e)",
    "2023.003": "regras de CFOP para NFC-e",
    "2024.003": "produtos da agricultura, pecuária e produção florestal",
    "2025.001": "QR-Code v3 da NFC-e e resposta síncrona de lote",
    "2026.001": "provedor de assinatura e autorização (PAA)",
    "2026.003": "DANFE Simplificado Tipo 2",
    "2026.004": "CNPJ alfanumérico (NF-e); a 2026.004 do valor líquido é de outros modelos",
    "2026.009": "alteração de regra de validação de CFOP",
}
MAX_SAIDA = 6000  # caracteres da saída de cada passo guardados no log


@dataclass
class ResultadoPasso:
    passo: str
    status: str  # sucesso | sem_novidade | falha
    documentos_novos: int = 0
    mensagem: str | None = None
    curadoria: list[str] = field(default_factory=list)
    saida: str = ""


def _documentos(engine: Engine) -> int:
    with engine.connect() as c:
        return int(c.execute(text("SELECT count(*) FROM documento_fonte")).scalar_one())


def _executar(
    engine: Engine, passo: str, origem: str, fn: Callable[[], list[str] | None]
) -> ResultadoPasso:
    """Roda um passo, mede o efeito e grava a linha do log. Uma falha não derruba os outros."""
    with engine.begin() as c:
        log_id = int(
            c.execute(
                text("INSERT INTO ingestao_log (origem, fonte) VALUES (:o, :f) RETURNING id"),
                {"o": origem, "f": f"coletor:{passo}"},
            ).scalar_one()
        )
    antes = _documentos(engine)
    saida = io.StringIO()
    res = ResultadoPasso(passo, "sucesso")
    try:
        with contextlib.redirect_stdout(saida):
            res.curadoria = list(fn() or [])
        res.documentos_novos = _documentos(engine) - antes
        embutidos = re.search(r"embeddings: (\d+) trechos", saida.getvalue())
        efeito = res.documentos_novos + (int(embutidos.group(1)) if embutidos else 0)
        res.status = "sucesso" if efeito > 0 else "sem_novidade"
    except BaseException as exc:  # SystemExit dos comandos também é falha do passo
        res.status = "falha"
        res.mensagem = f"{type(exc).__name__}: {exc}"[:1500]
        log.exception("passo %s falhou", passo)
    res.saida = saida.getvalue()[-MAX_SAIDA:]
    with engine.begin() as c:
        c.execute(
            text("""UPDATE ingestao_log SET status = :s, finalizado_em = now(), mensagem = :m,
                    detalhes = CAST(:d AS jsonb) WHERE id = :i"""),
            {
                "s": res.status,
                "m": res.mensagem,
                "i": log_id,
                "d": json.dumps(
                    {
                        "documentos_novos": res.documentos_novos,
                        "curadoria_pendente": res.curadoria,
                        "saida": res.saida,
                    },
                    ensure_ascii=False,
                ),
            },
        )
    return res


# ---------------------------------------------------------------- passos


def _passo_leis(origem: str) -> list[str] | None:
    from chatrt_ingest.__main__ import cmd_ingerir

    cmd_ingerir(argparse.Namespace(fonte=None, arquivo=None, origem=origem))
    return None


def _passo_nts(origem: str) -> list[str]:
    from chatrt_ingest.__main__ import _engine, cmd_ingerir_nt, todas_fontes_nt
    from chatrt_ingest.fontes.portal_nfe import PortalNFe

    engine = _engine()
    portal = PortalNFe()
    itens = portal.listar()
    # só NTs publicadas desde 2025 (o escopo é a reforma tributária): as antigas do portal não
    # são novidade nem pedem decisão
    recentes = {i.numero for i in itens if i.vigente and i.publicacao and i.publicacao >= DESDE}
    fora = set(NTS_FORA_DO_ESCOPO) | curadoria.fora_do_escopo(engine)
    novas = sorted(recentes - set(todas_fontes_nt(engine)) - fora)
    pendentes = [p for n in novas if (p := _curar_nt(engine, portal, itens, n))]
    cmd_ingerir_nt(argparse.Namespace(nt=None, origem=origem))  # já com as NTs curadas agora
    return pendentes


def _curar_nt(engine: Engine, portal: Any, itens: list[Any], numero: str) -> str | None:
    """Curadoria automática da NT nova (ADR 0026). Devolve o item de curadoria pendente, ou None
    quando ela foi resolvida (aceita, incerta ou fora do escopo)."""
    pendente = (
        f"NT {numero} está no Portal NF-e e não está configurada em FONTES_NT (CRTs, histórico): "
        "avaliar antes de ingerir"
    )
    if curadoria.desfeita(engine, "nt", numero):
        return f"{pendente} (curadoria automática desfeita na tela)"
    versoes = sorted((i for i in itens if i.numero == numero), key=lambda i: chave_versao(i.versao))
    if not versoes:
        return pendente
    try:
        v = curadoria.curar_nt(engine, numero, portal.baixar_pdf(versoes[-1].url))
    except Exception as exc:  # sem credencial, LLM ou portal fora do ar: fica pendente
        log.warning("curadoria automática da NT %s indisponível: %s", numero, exc)
        return f"{pendente} (curadoria automática indisponível: {type(exc).__name__})"
    log.info("curadoria automática da NT %s: %s %s", numero, v.veredito, v.motivo or "")
    return None


def _passo_atos(_origem: str) -> list[str] | None:
    from chatrt_ingest.__main__ import cmd_ingerir_atos

    cmd_ingerir_atos(argparse.Namespace(forcar=False))
    return None


def _passo_tabelas(_origem: str) -> list[str] | None:
    from chatrt_ingest.__main__ import cmd_ingerir_tabelas

    cmd_ingerir_tabelas(argparse.Namespace(forcar=False))
    return None


def _passo_avisos(_origem: str) -> list[str]:
    from chatrt_ingest.__main__ import cmd_ingerir_avisos

    cmd_ingerir_avisos(argparse.Namespace(arquivo=None))
    # a curadoria pendente sai na saída do comando ("curadoria pendente (…): …")
    return []


def _passo_embeddings(_origem: str) -> list[str] | None:
    from chatrt_ingest.__main__ import cmd_embutir

    cmd_embutir(argparse.Namespace(lote=256, semear_cache=False))
    return None


PASSOS: list[tuple[str, Callable[[str], list[str] | None]]] = [
    ("leis", _passo_leis),
    ("nts", _passo_nts),
    ("tabelas", _passo_tabelas),
    ("avisos", _passo_avisos),
    ("embeddings", _passo_embeddings),
]


# Corpus inicial (base vazia): a ordem importa. Os atos entram antes das NTs (a NT 2026.005 liga a
# camada legal do Simples), e as tabelas depois das leis (as linhas apontam para a LC 214).
CORPUS_INICIAL: list[tuple[str, Callable[[str], list[str] | None]]] = [
    ("leis", _passo_leis),
    ("atos", _passo_atos),
    ("tabelas", _passo_tabelas),
    ("nts", _passo_nts),
    ("avisos", _passo_avisos),
    ("embeddings", _passo_embeddings),
]


def _curadoria_da_saida(res: ResultadoPasso) -> list[str]:
    return [
        linha.strip().removeprefix("curadoria pendente (efeito na vigência?): ")
        for linha in res.saida.splitlines()
        if "curadoria pendente" in linha
    ]


def coletar(
    engine: Engine,
    origem: str = "agendada",
    passos: list[tuple[str, Callable[[str], list[str] | None]]] | None = None,
) -> list[ResultadoPasso]:
    """Um ciclo completo. Cada passo é independente: se as leis falham, as NTs ainda rodam."""
    resultados = []
    for nome, fn in PASSOS if passos is None else passos:
        res = _executar(engine, nome, origem, lambda fn=fn: fn(origem))  # type: ignore[misc]
        if nome == "avisos" and not res.curadoria:
            res.curadoria = _curadoria_da_saida(res)
        resultados.append(res)
        log.info("coleta %s: %s (%d novos)", nome, res.status, res.documentos_novos)
    return resultados


# ---------------------------------------------------------------- agendamento


def agora() -> datetime:
    return datetime.now(BRASILIA)


def devida(engine: Engine, hora: int, momento: datetime | None = None) -> bool:
    """A coleta diária é devida se já passou da hora e ainda não houve ciclo agendado hoje."""
    momento = momento or agora()
    if momento.hour < hora:
        return False
    inicio_do_dia = momento.replace(hour=0, minute=0, second=0, microsecond=0)
    with engine.connect() as c:
        return (
            c.execute(
                text("""SELECT 1 FROM ingestao_log WHERE fonte = 'coletor:leis'
                        AND origem = 'agendada' AND iniciado_em >= :d LIMIT 1"""),
                {"d": inicio_do_dia},
            ).first()
            is None
        )


def pedido_pendente(engine: Engine) -> int | None:
    with engine.begin() as c:
        linha = c.execute(
            text("""UPDATE coleta_pedido SET status = 'em_andamento', iniciado_em = now()
                    WHERE id = (SELECT id FROM coleta_pedido WHERE status = 'pendente'
                                ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED)
                    RETURNING id""")
        ).first()
    return int(linha.id) if linha else None


def concluir_pedido(engine: Engine, pedido_id: int, resultados: list[ResultadoPasso]) -> None:
    falhou = any(r.status == "falha" for r in resultados)
    with engine.begin() as c:
        c.execute(
            text("""UPDATE coleta_pedido SET status = :s, finalizado_em = now() WHERE id = :i"""),
            {"s": "falha" if falhou else "concluido", "i": pedido_id},
        )


def _agora_no_banco(engine: Engine) -> datetime:
    with engine.connect() as c:
        return c.execute(text("SELECT now()")).scalar_one()  # type: ignore[no-any-return]


def atender_pedidos_do_ciclo(
    engine: Engine, inicio: datetime, resultados: list[ResultadoPasso]
) -> int:
    """Pedido manual feito durante um ciclo é atendido por ele, em vez de rodar outro ciclo inteiro
    logo depois. Os passos que o ciclo já tinha feito antes do pedido não são refeitos: o ciclo
    começou poucos minutos antes, e a próxima coleta diária os confere de novo."""
    falhou = any(r.status == "falha" for r in resultados)
    with engine.begin() as c:
        return c.execute(
            text("""UPDATE coleta_pedido SET status = :s, iniciado_em = :i, finalizado_em = now()
                    WHERE status = 'pendente' AND pedido_em >= :i"""),
            {"s": "falha" if falhou else "concluido", "i": inicio},
        ).rowcount


def agendador(engine: Engine, hora: int = HORA_PADRAO, intervalo: float = 60.0) -> None:
    """Laço do contêiner `coletor`: pedido manual (a cada minuto) e coleta diária."""
    log.info("agendador no ar: coleta diária às %02d:00 (Brasília)", hora)
    # pedidos que ficaram em andamento num desligamento voltam para a fila
    with engine.begin() as c:
        c.execute(
            text("UPDATE coleta_pedido SET status = 'pendente' WHERE status = 'em_andamento'")
        )
    while True:
        try:
            hora = _hora_configurada(hora)
            pedido = pedido_pendente(engine)
            if pedido is not None:
                inicio = _agora_no_banco(engine)
                resultados = coletar(engine, "manual")
                concluir_pedido(engine, pedido, resultados)
                atender_pedidos_do_ciclo(engine, inicio, resultados)
            elif devida(engine, hora):
                inicio = _agora_no_banco(engine)
                atender_pedidos_do_ciclo(engine, inicio, coletar(engine, "agendada"))
        except Exception:
            log.exception("ciclo do agendador falhou")
        time.sleep(intervalo)


def _hora_configurada(atual: int) -> int:
    """A hora da coleta pode ser trocada na tela Configurações sem reiniciar o coletor."""
    if arquivo_env() is None:
        return atual
    recarregar_do_arquivo()
    nova = get_settings().coletor_hora
    if nova != atual:
        log.info("hora da coleta diária mudou para %02d:00 (Brasília)", nova)
    return nova


def proxima_execucao(hora: int = HORA_PADRAO, momento: datetime | None = None) -> date:
    momento = momento or agora()
    return momento.date() if momento.hour < hora else (momento + timedelta(days=1)).date()
