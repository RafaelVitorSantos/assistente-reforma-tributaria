"""Ementa e estrutura das normas como trechos (visão geral) e data da norma por extenso."""

from datetime import date

from chatrt_ingest.parsers.lei_planalto import Dispositivo, NormaParseada
from chatrt_ingest.visao_geral import (
    data_por_extenso,
    ler_data_extenso,
    texto_estrutura,
    titulo_formal,
    trechos_de_visao_geral,
)


def _art(n: int, estrutura: dict[str, str], citado: str | None = None) -> Dispositivo:
    return Dispositivo(
        chave=f"art{n}",
        caminho=f"art. {n}",
        tipo="artigo",
        ordem=n,
        rotulo=f"art. {n}º" if n < 10 else f"art. {n}",
        texto="…",
        citado_de=citado,
        estrutura=estrutura,
    )


L1 = "LIVRO I – DO CGIBS"
T1 = "TÍTULO I – DO COMITÊ GESTOR"
T2 = "TÍTULO II – DO PROCESSO ADMINISTRATIVO"


def test_datas() -> None:
    assert data_por_extenso(date(2026, 1, 13)) == "13 de janeiro de 2026"
    assert data_por_extenso(date(2027, 3, 1)) == "1º de março de 2027"
    assert ler_data_extenso("30 DE JULHO DE 2026") == date(2026, 7, 30)
    assert ler_data_extenso("1º de março de 2027") == date(2027, 3, 1)
    assert ler_data_extenso(None) is None
    assert titulo_formal("lc", "227", date(2026, 1, 13)) == (
        "Lei Complementar nº 227, de 13 de janeiro de 2026"
    )


def test_estrutura_com_intervalos_e_sem_texto_citado() -> None:
    arts = [
        _art(1, {"livro": L1, "titulo": T1, "capitulo": "CAPÍTULO I – DISPOSIÇÕES GERAIS"}),
        _art(2, {"livro": L1, "titulo": T1, "capitulo": "CAPÍTULO II – DAS COMPETÊNCIAS"}),
        _art(3, {"livro": L1, "titulo": T1, "capitulo": "CAPÍTULO II – DAS COMPETÊNCIAS"}),
        _art(99, {"livro": "LIVRO X – DE OUTRA LEI"}, citado="LC 214/2025"),  # texto citado
        _art(10, {"livro": L1, "titulo": T2}),
    ]
    assert texto_estrutura("LC 227/2026", arts) == "\n".join(
        [
            "Estrutura da LC 227/2026 (livros, títulos e capítulos, com os artigos):",
            "LIVRO I – DO CGIBS (arts. 1º a 10)",
            "  TÍTULO I – DO COMITÊ GESTOR (arts. 1º a 3º)",
            "    CAPÍTULO I – DISPOSIÇÕES GERAIS (art. 1º)",
            "    CAPÍTULO II – DAS COMPETÊNCIAS (arts. 2º a 3º)",
            "  TÍTULO II – DO PROCESSO ADMINISTRATIVO (art. 10)",
        ]
    )


def test_trechos_de_visao_geral() -> None:
    norma = NormaParseada(
        tipo="lc",
        numero="227",
        data=date(2026, 1, 13),
        ementa="Institui o Comitê Gestor do IBS (CGIBS)…",
        dispositivos=[_art(1, {"titulo": T1})],
        avisos=[],
        data_publicacao=date(2026, 1, 14),
    )
    ementa, estrutura = trechos_de_visao_geral(norma, "LC 227/2026", date(2026, 1, 14))
    assert (ementa.chave, ementa.tipo, ementa.texto) == ("ementa", "ementa", norma.ementa)
    assert ementa.contexto == "Lei Complementar nº 227, de 13 de janeiro de 2026"
    assert estrutura.tipo == "estrutura" and estrutura.metadados["derivado"] is True
    assert estrutura.vigencia_inicio == date(2026, 1, 14) and estrutura.ordem < 0
