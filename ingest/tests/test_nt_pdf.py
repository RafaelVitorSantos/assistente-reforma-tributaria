"""Extrator de regras de NT contra recortes reais da NT 2025.002 (v1.53 e v1.52)."""

import io
from pathlib import Path

import pdfplumber
import pytest

from chatrt_ingest.parsers.nt_pdf import NTParseada, extrair_regras, pagina_sem_riscado

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def v153() -> NTParseada:
    return extrair_regras((FIXTURES / "nt2025002_v153_recorte.pdf").read_bytes())


@pytest.fixture(scope="module")
def v152() -> NTParseada:
    return extrair_regras((FIXTURES / "nt2025002_v152_recorte.pdf").read_bytes())


def test_numero_e_versao_da_capa(v153: NTParseada, v152: NTParseada) -> None:
    assert (v153.numero, v153.versao) == ("2025.002", "1.53")
    assert (v152.numero, v152.versao) == ("2025.002", "1.52")


def test_regra_completa_com_colunas(v153: NTParseada) -> None:
    r = v153.por_codigo()["UB12-10"]
    assert r.modelos == (55, 65)
    assert (r.aplicacao, r.msg, r.efeito) == ("Obrig.", "1115", "rejeicao")
    assert r.descricao_erro.startswith("Rejeição: Grupo IBSCBS não informado")
    assert r.texto.startswith(
        "Não informado grupo de imposto IBS e CBS (grupo: det/imposto/IBSCBS)"
    )
    assert "Observação 2: implementação futura para produção." in r.texto


def test_nota_separada_pelo_detector_volta_para_a_regra_na_ordem(v153: NTParseada) -> None:
    t = v153.por_codigo()["UB12-10"].texto
    assert (
        t.index("Exceção 1") < t.index("Nota: No caso de NF-e de Devolução") < t.index("Exceção 2")
    )


def test_regra_que_continua_na_pagina_seguinte(v153: NTParseada) -> None:
    r = v153.por_codigo()["UB05-10"]
    assert (r.pagina_inicio, r.pagina_fim) == (2, 3)
    assert "Exceção 2" in r.texto  # pedaço que está na página seguinte


def test_modelo_com_hifen_ou_barra(v153: NTParseada) -> None:
    assert v153.por_codigo()["UB07-10"].modelos == (55, 65)  # "55-65" no PDF


def test_texto_riscado_em_vermelho_e_descartado(v152: NTParseada) -> None:
    # Na v1.52 as observações com 03/08/2026 e 04/01/2027 estão riscadas (removidas nesta versão)
    t = v152.por_codigo()["UB12-10"].texto
    assert "04/01/2027" not in t
    assert "03/08/2026" not in t
    assert "anterior a 2027" in t and "2026 2027" not in t
    assert "Observação 2: implementação futura para produção." in t


def test_tabela_com_colunas_extras_e_mapeada_pelo_cabecalho(v152: NTParseada) -> None:
    # na v1.52 a tabela sai com 10 colunas (linhas verticais extras); o mapa vem do cabeçalho
    r = v152.por_codigo()["UB12-10"]
    assert (r.modelos, r.aplicacao, r.msg) == ((55, 65), "Obrig.", "1115")


def test_pagina_sem_riscado_remove_caracteres() -> None:
    with pdfplumber.open(io.BytesIO((FIXTURES / "nt2025002_v152_recorte.pdf").read_bytes())) as pdf:
        pagina = pdf.pages[1]
        assert len(pagina_sem_riscado(pagina).chars) < len(pagina.chars)
    with pdfplumber.open(io.BytesIO((FIXTURES / "nt2025002_v153_recorte.pdf").read_bytes())) as pdf:
        pagina = pdf.pages[2]  # página sem risco: nada removido
        assert len(pagina_sem_riscado(pagina).chars) == len(pagina.chars)
