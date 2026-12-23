"""Coletor: status por efeito, falha isolada, coleta diária devida e pedido manual."""

from datetime import datetime

import pytest
from sqlalchemy import Engine, text

from chatrt_ingest import coletor
from chatrt_ingest.coletor import BRASILIA, ResultadoPasso


def _doc(engine: Engine, ident: str) -> None:
    with engine.begin() as c:
        c.execute(
            text("""INSERT INTO documento_fonte (tipo, identificador, versao, orgao, url_oficial,
                hash_conteudo) VALUES ('lc', :i, 'v', 'X', 'https://x', :h)"""),
            {"i": ident, "h": "a" * 64},
        )


@pytest.fixture
def banco(banco_limpo: Engine) -> Engine:
    with banco_limpo.begin() as c:
        c.execute(text("TRUNCATE coleta_pedido RESTART IDENTITY"))
    return banco_limpo


def test_passos_com_novidade_sem_novidade_e_falha_isolada(
    banco: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    def com_novidade(_o: str) -> list[str]:
        _doc(banco, "LC NOVA")
        print("ingeri uma lei nova")
        return ["NT 2026.099 sem configuração"]

    def sem_novidade(_o: str) -> None:
        print("nada mudou")

    def falha(_o: str) -> None:
        raise RuntimeError("portal fora do ar")

    monkeypatch.setattr(
        coletor,
        "PASSOS",
        [
            ("leis", com_novidade),
            ("nts", sem_novidade),
            ("tabelas", falha),
            ("avisos", sem_novidade),
        ],
    )
    res = coletor.coletar(banco, "manual")
    assert [(r.passo, r.status) for r in res] == [
        ("leis", "sucesso"),
        ("nts", "sem_novidade"),
        ("tabelas", "falha"),  # a falha de um passo não derruba os seguintes
        ("avisos", "sem_novidade"),
    ]
    assert res[0].curadoria == ["NT 2026.099 sem configuração"] and res[0].documentos_novos == 1
    assert "RuntimeError: portal fora do ar" in (res[2].mensagem or "")
    with banco.connect() as c:
        linhas = c.execute(
            text("SELECT fonte, origem, status, detalhes FROM ingestao_log ORDER BY id")
        ).all()
    assert [(x.fonte, x.origem, x.status) for x in linhas] == [
        ("coletor:leis", "manual", "sucesso"),
        ("coletor:nts", "manual", "sem_novidade"),
        ("coletor:tabelas", "manual", "falha"),
        ("coletor:avisos", "manual", "sem_novidade"),
    ]
    assert "ingeri uma lei nova" in linhas[0].detalhes["saida"]
    assert linhas[0].detalhes["curadoria_pendente"] == ["NT 2026.099 sem configuração"]


def test_coleta_diaria_so_depois_da_hora_e_uma_vez(banco: Engine) -> None:
    antes = datetime(2026, 12, 4, 3, 0, tzinfo=BRASILIA)
    depois = datetime(2026, 12, 4, 4, 30, tzinfo=BRASILIA)
    assert coletor.devida(banco, 4, antes) is False
    assert coletor.devida(banco, 4, depois) is True
    with banco.begin() as c:
        c.execute(
            text("""INSERT INTO ingestao_log (origem, fonte, iniciado_em)
                    VALUES ('agendada', 'coletor:leis', :t)"""),
            {"t": depois},
        )
    assert coletor.devida(banco, 4, depois) is False  # já rodou hoje
    assert coletor.devida(banco, 4, datetime(2026, 12, 5, 4, 30, tzinfo=BRASILIA)) is True
    assert coletor.proxima_execucao(4, antes).isoformat() == "2026-12-04"
    assert coletor.proxima_execucao(4, depois).isoformat() == "2026-12-05"


def test_pedido_manual_pega_um_por_vez_e_conclui(banco: Engine) -> None:
    assert coletor.pedido_pendente(banco) is None
    with banco.begin() as c:
        c.execute(text("INSERT INTO coleta_pedido DEFAULT VALUES"))
    # só um pedido aberto por vez (índice único parcial)
    with pytest.raises(Exception, match="coleta_pedido_aberto_idx"), banco.begin() as c:
        c.execute(text("INSERT INTO coleta_pedido DEFAULT VALUES"))
    pid = coletor.pedido_pendente(banco)
    assert pid is not None and coletor.pedido_pendente(banco) is None
    coletor.concluir_pedido(banco, pid, [ResultadoPasso("leis", "falha")])
    with banco.connect() as c:
        assert c.execute(text("SELECT status FROM coleta_pedido")).scalar_one() == "falha"


def test_pedido_feito_durante_o_ciclo_e_atendido_por_ele(banco: Engine) -> None:
    inicio = coletor._agora_no_banco(banco)
    with banco.begin() as c:  # pedido de antes do ciclo: não é deste ciclo, continua na fila
        c.execute(
            text("INSERT INTO coleta_pedido (pedido_em) VALUES (:t - interval '1 minute')"),
            {"t": inicio},
        )
    assert coletor.atender_pedidos_do_ciclo(banco, inicio, [ResultadoPasso("leis", "sucesso")]) == 0
    with banco.begin() as c:
        c.execute(text("TRUNCATE coleta_pedido RESTART IDENTITY"))
        c.execute(text("INSERT INTO coleta_pedido DEFAULT VALUES"))  # pedido no meio do ciclo
    feitos = [ResultadoPasso("leis", "sem_novidade"), ResultadoPasso("nts", "sucesso")]
    assert coletor.atender_pedidos_do_ciclo(banco, inicio, feitos) == 1
    with banco.connect() as c:
        status, iniciado = c.execute(text("SELECT status, iniciado_em FROM coleta_pedido")).one()
    assert (status, iniciado) == ("concluido", inicio)
    assert coletor.pedido_pendente(banco) is None  # nada sobra para um segundo ciclo


def test_curadoria_de_nt_so_das_recentes(monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import date

    from chatrt_ingest.fontes import portal_nfe

    itens = [
        portal_nfe.ItemPortal("2014.002", "1.0", date(2014, 5, 1), "u", True, "NT antiga"),
        portal_nfe.ItemPortal("2026.099", "1.0", date(2026, 11, 20), "u", True, "NT nova"),
        portal_nfe.ItemPortal("2026.005", "1.0", date(2026, 10, 30), "u", True, "já configurada"),
        portal_nfe.ItemPortal("2026.098", "1.0", date(2026, 10, 1), "u", False, "fora de vigor"),
        portal_nfe.ItemPortal("2026.003", "1.0", date(2026, 5, 25), "u", True, "fora do escopo"),
    ]
    monkeypatch.setattr(portal_nfe.PortalNFe, "listar", lambda *_a, **_k: itens)
    import chatrt_ingest.__main__ as cli

    monkeypatch.setattr(cli, "cmd_ingerir_nt", lambda _args: None)
    # sem banco: nenhuma curadoria automática registrada, e a NT nova não consegue ser curada
    monkeypatch.setattr(cli, "_engine", lambda: None)
    monkeypatch.setattr(cli, "todas_fontes_nt", lambda _e: dict(cli.FONTES_NT))
    monkeypatch.setattr(coletor.curadoria, "fora_do_escopo", lambda _e: set())
    curadas: list[str] = []

    def curar(_e: object, _p: object, _i: object, numero: str) -> str:
        curadas.append(numero)
        return f"NT {numero} pendente"

    monkeypatch.setattr(coletor, "_curar_nt", curar)
    pendentes = coletor._passo_nts("manual")
    # só a NT nova, recente e em vigor passa pela curadoria (as antigas, as configuradas e as fora
    # do escopo não)
    assert curadas == ["2026.099"] and pendentes == ["NT 2026.099 pendente"]


def test_corpus_inicial_na_ordem_certa_e_sem_embeddings(monkeypatch: pytest.MonkeyPatch) -> None:
    import argparse

    import chatrt_ingest.__main__ as cli

    rodados: list[str] = []

    def passo(nome: str):  # type: ignore[no-untyped-def]
        return lambda _o: rodados.append(nome)

    nomes = [n for n, _ in coletor.CORPUS_INICIAL]
    # atos antes das NTs (camada legal do Simples) e tabelas depois das leis
    assert nomes == ["leis", "atos", "tabelas", "nts", "avisos", "embeddings"]
    monkeypatch.setattr(coletor, "CORPUS_INICIAL", [(n, passo(n)) for n in nomes])
    monkeypatch.setattr(
        coletor,
        "coletar",
        lambda _e, _o, passos: [coletor.ResultadoPasso(n, "sucesso") for n, _ in passos],
    )
    monkeypatch.setattr(cli, "_engine", lambda: None)
    cli.cmd_corpus(argparse.Namespace(sem_embeddings=True))  # não levanta
