"""Etapa 6: avaliação por modo (conferência dos casos, sinal de encaminhamento e métricas)."""

import asyncio
import sys
from collections.abc import AsyncIterator
from datetime import date
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from app.chat.orquestrador import FerramentaEvento, Final, Inicio, Texto
from app.config import Settings
from app.db import criar_engine, criar_sessionmaker
from sqlalchemy import Engine

from chatrt_ingest.avaliar_modos import (
    CasoInvalido,
    Resultado,
    carregar_casos,
    conferir_chat,
    conferir_espera,
    metricas,
    relatorio,
    rodar_chat,
    rodar_ferramenta,
    sinal_de_encaminhamento,
)

RAIZ = Path(__file__).resolve().parents[2]


def test_conferir_espera_aprova_e_reprova() -> None:
    r = {
        "regras": [{"codigo": "UB18-10", "cstat": "1026"}, {"codigo": "UB18-20"}],
        "tributos": {"CBS": {"valor": "9.00", "calculado": True}},
        "vazia": [],
    }
    ok = [
        {"caminho": "regras.*.codigo", "igual": "UB18-20"},
        {"caminho": "regras.0.cstat", "igual": "1026"},
        {"caminho": "tributos.CBS.valor", "contem": "9.0"},
        {"caminho": "tributos.CBS", "existe": True},
        {"caminho": "nada", "existe": False},
        {"caminho": "vazia", "tamanho": 0},
        {"caminho": "regras", "tamanho": 2},
    ]
    assert conferir_espera(r, ok) == []
    falhas = conferir_espera(
        r,
        [
            {"caminho": "regras.*.codigo", "igual": "UB99-10"},
            {"caminho": "tributos.CBS.valor", "igual": 9},  # tipo diferente não passa
            {"caminho": "tributos.CBS.valor", "contem": "8,00"},
            {"caminho": "erro", "existe": True},
            {"caminho": "regras", "tamanho": 3},
        ],
    )
    assert len(falhas) == 5
    with pytest.raises(CasoInvalido):
        conferir_espera(r, [{"caminho": "regras"}])


def test_sinal_de_encaminhamento() -> None:
    assert sinal_de_encaminhamento("consultar_nt", {"erro": "x"})
    assert sinal_de_encaminhamento("explicar_rejeicao", {"regras": []})
    assert not sinal_de_encaminhamento("explicar_rejeicao", {"regras": [{"codigo": "A"}]})
    calc = {"tributos": {"CBS": {"calculado": True}, "IBS_UF": {"calculado": False}}}
    assert sinal_de_encaminhamento("calcular_tributos", calc)
    assert sinal_de_encaminhamento(
        "consultar_obrigatoriedade", {"linhas": [{"situacao": "incerta"}]}
    )
    assert not sinal_de_encaminhamento("consultar_tabela", {"linhas": [{"situacao": "definida"}]})
    assert sinal_de_encaminhamento("consultar_leiaute", {"campos": []})
    assert not sinal_de_encaminhamento("consultar_sistema", {"disponivel": False})
    assert not sinal_de_encaminhamento("buscar_solucoes_conhecidas", {"solucoes": []})


def test_casos_do_repositorio_sao_validos(tmp_path: Path) -> None:
    casos = carregar_casos(RAIZ / "eval" / "casos_modos.yaml")
    assert {c["modo"] for c in casos} == {"suporte", "desenvolvimento"}
    assert {c["tipo"] for c in casos} == {"ferramenta", "chat"}
    assert any(c["deve_encaminhar"] for c in casos) and not all(c["deve_encaminhar"] for c in casos)
    assert all(c.get("validado") is False for c in casos if c["tipo"] == "chat")
    ruins = {
        "repetido": "casos:\n"
        "- {id: a, modo: suporte, tipo: chat, pergunta: x, deve_encaminhar: false}\n"
        "- {id: a, modo: suporte, tipo: chat, pergunta: y, deve_encaminhar: false}",
        "sem_encaminhar": "casos:\n- {id: a, modo: suporte, tipo: chat, pergunta: x}",
        "modo": "casos:\n- {id: a, modo: outro, tipo: chat, pergunta: x, deve_encaminhar: true}",
        "busca_sem_llm": "casos:\n- {id: a, modo: suporte, tipo: ferramenta, "
        "ferramenta: buscar_legislacao, entrada: {consulta: x}, deve_encaminhar: false}",
    }
    for nome, conteudo in ruins.items():
        arq = tmp_path / f"{nome}.yaml"
        arq.write_text(conteudo, encoding="utf-8")
        with pytest.raises(CasoInvalido):
            carregar_casos(arq)


def test_conferir_chat() -> None:
    caso = {
        "ferramentas_esperadas": ["explicar_rejeicao"],
        "secoes_obrigatorias": ["causa", "fonte"],
        "fontes_esperadas": ["NT 2025.002"],
        "deve_citar": True,
        "deve_conter": ["impacto a confirmar no Delphi"],
        "nao_deve_conter": [".pas"],
    }
    texto = "## Causa\nX.\n\n## Fonte\nNT.\n\nImpacto a confirmar no delphi."
    fontes = [{"norma": "NT 2025.002", "secao": "regra UB18-10"}]
    assert conferir_chat(caso, texto, ["explicar_rejeicao"], fontes) == []
    falhas = conferir_chat(caso, "## Causa\nAltere UFiscal.pas", [], [])
    assert set(falhas) == {
        "não chamou explicar_rejeicao",
        "sem a seção fonte",
        "não citou NT 2025.002",
        "nenhuma fonte citada",
        "não contém 'impacto a confirmar no Delphi'",
        "contém '.pas'",
    }


def _r(id_: str, deve: bool, obteve: bool | None, falhas: list[str] | None = None) -> Resultado:
    r = Resultado(
        id_, "suporte" if id_.startswith("s") else "desenvolvimento", "chat", deve, obteve
    )
    r.falhas = falhas or []
    return r


def test_metricas_e_relatorio_destacam_quem_deveria_ter_chamado_pessoa() -> None:
    rs = [
        _r("s1", True, True),
        _r("s2", True, False, ["encaminhamento: não, esperado sim"]),
        _r("s3", False, True, ["encaminhamento: sim, esperado não"]),
        _r("d1", False, False),
        _r("d2", False, None),  # não rodou
    ]
    rs[-1].erro = "LLM indisponível"
    m = metricas(rs)
    assert m["encaminhamento"] == {
        "vp": 1,
        "fp": 1,
        "fn": 1,
        "vn": 1,
        "precisao": 0.5,
        "recall": 0.5,
    }
    assert m["deveria_ter_chamado_pessoa"] == ["s2"] and m["chamou_sem_precisar"] == ["s3"]
    assert m["por_modo"]["suporte"] == {"casos": 3, "acertos": 1, "erros": 2}
    assert m["nao_rodaram"] == 1
    md = relatorio(rs, com_llm=True, total_chat=5)
    assert "**1 (FN)**" in md and "não chamou (FN):** s2" in md
    assert "não rodou: LLM indisponível" in md


class ServicoFalso:
    def __init__(self, eventos: list[Any]) -> None:
        self.eventos = eventos
        self.modo: str | None = None

    async def abrir(self, pergunta: str, data_ref: date, cid: Any, modo: str = "suporte") -> Any:
        self.modo = modo
        return uuid4(), 1, []

    async def responder(self, *args: Any) -> AsyncIterator[Any]:
        for ev in self.eventos:
            yield ev


def test_rodar_chat_le_ferramentas_fontes_e_encaminhamento() -> None:
    servico = ServicoFalso(
        [
            Inicio(uuid4(), 1, date(2026, 12, 23), "desenvolvimento"),
            FerramentaEvento("consultar_leiaute", "chamada", entrada={"termo": "vDif"}),
            FerramentaEvento("consultar_leiaute", "resultado"),
            Texto("## Campos\nvDif\n"),
            Final(
                2,
                1,
                0,
                {},
                {"encaminhar": True, "motivos": ["campo sem fonte"]},
                [{"norma": "NT 2025.002", "secao": "W43"}],
            ),
        ]
    )
    caso = {
        "id": "dev-x",
        "modo": "desenvolvimento",
        "tipo": "chat",
        "pergunta": "tamanho do vDif?",
        "data_referencia": "2026-12-23",
        "ferramentas_esperadas": ["consultar_leiaute"],
        "secoes_obrigatorias": ["campos"],
        "fontes_esperadas": ["NT 2025.002"],
        "deve_encaminhar": False,
    }
    r = asyncio.run(rodar_chat(servico, caso))  # type: ignore[arg-type]
    assert servico.modo == "desenvolvimento"
    assert r.encaminhou is True and r.falhas == ["encaminhamento: sim, esperado não"]
    assert r.detalhe["motivos_encaminhamento"] == ["campo sem fonte"]
    sem_fim = asyncio.run(rodar_chat(ServicoFalso([Texto("x")]), caso))  # type: ignore[arg-type]
    assert sem_fim.erro == "turno sem evento final" and not sem_fim.rodou


def _rodar(coro: Any) -> Any:
    fabrica = asyncio.SelectorEventLoop if sys.platform == "win32" else None
    return asyncio.run(coro, loop_factory=fabrica)


def test_rodar_ferramenta_na_base(engine: Engine) -> None:
    async def tudo() -> list[Resultado]:
        eng = criar_engine(engine.url.render_as_string(hide_password=False))
        sm = criar_sessionmaker(eng)
        try:
            base = {"modo": "suporte", "tipo": "ferramenta"}
            return [
                await rodar_ferramenta(
                    sm,
                    Settings(),
                    {
                        **base,
                        "id": "a",
                        "ferramenta": "consultar_sistema",
                        "entrada": {"pergunta": "como calcula?"},
                        "espera": [{"caminho": "disponivel", "igual": False}],
                        "deve_encaminhar": False,
                    },
                ),
                await rodar_ferramenta(
                    sm,
                    Settings(),
                    {
                        **base,
                        "id": "b",
                        "ferramenta": "explicar_rejeicao",
                        "entrada": {"codigo": "9999"},
                        "deve_encaminhar": False,  # errado de propósito: a base não cobre
                    },
                ),
                await rodar_ferramenta(
                    sm,
                    Settings(),
                    {
                        **base,
                        "id": "c",
                        "ferramenta": "consultar_nt",
                        "entrada": {"identificador": "não é NT"},
                        "espera_recusa": True,
                        "deve_encaminhar": False,
                    },
                ),
                await rodar_ferramenta(
                    sm,
                    Settings(),
                    {
                        **base,
                        "id": "d",
                        "ferramenta": "nao_existe",
                        "entrada": {},
                        "deve_encaminhar": False,
                    },
                ),
            ]
        finally:
            await eng.dispose()

    a, b, c, d = _rodar(tudo())
    assert a.acertou and a.encaminhou is False
    assert b.encaminhou is True and b.falhas == ["encaminhamento: sim, esperado não"]
    assert c.acertou and "recusada" in c.detalhe
    assert d.erro == "ferramenta inexistente: nao_existe" and not d.rodou
