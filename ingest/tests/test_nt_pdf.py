"""Extrator de regras de NT contra recortes reais da NT 2025.002 (v1.53 e v1.52)."""

import io
from pathlib import Path

import pdfplumber
import pytest

from chatrt_ingest.parsers.nt_pdf import (
    LinhaCronograma,
    NTParseada,
    extrair_cronograma,
    extrair_leiaute,
    extrair_regras,
    extrair_secoes,
    pagina_sem_riscado,
    titulo_nt,
)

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


# ---- cronograma ("Histórico de Alterações / Cronograma"), recorte das p. 4-6 da v1.53 ----


@pytest.fixture(scope="module")
def cronograma() -> list[LinhaCronograma]:
    return extrair_cronograma((FIXTURES / "nt2025002_v153_cronograma.pdf").read_bytes())


def _linha(linhas: list[LinhaCronograma], versao: str, trecho: str) -> LinhaCronograma:
    return next(x for x in linhas if x.versao == versao and trecho in x.descricao)


def test_cronograma_regras_e_datas_por_linha(cronograma: list[LinhaCronograma]) -> None:
    excecoes = _linha(cronograma, "1.30", "Entrada das seguintes Regras de Validação")
    assert len(excecoes.regras) == 35 and "B10a-10" in excecoes.regras
    assert [d.inicio for d in excecoes.producao] == ["2026-02-02"]
    assert excecoes.teste[0].ate and excecoes.teste[0].inicio == "2025-11-24"


def test_cronograma_implementacao_futura(cronograma: list[LinhaCronograma]) -> None:
    ub12 = _linha(cronograma, "1.30", "Início da obrigatoriedade")
    assert ub12.regras == ["UB12-10"]
    assert ub12.producao[0].futura and ub12.producao[0].precisao is None


def test_cronograma_codigo_quebrado_em_duas_linhas(cronograma: list[LinhaCronograma]) -> None:
    v153 = _linha(cronograma, "1.53", "Nas operações de devolução")
    assert "3BA02-54" in v153.regras  # "3BA02-" no fim de uma linha e "54" na seguinte


def test_cronograma_data_riscada_fica_separada(cronograma: list[LinhaCronograma]) -> None:
    aplicacao = _linha(cronograma, "1.01", "Aplicação das Regras de Validação")
    assert aplicacao.producao == []
    assert aplicacao.producao_riscada == ["01/2026"]  # removida (vermelho riscado) na v1.53


# ---- leiaute ----


def test_leiaute_xpath_pela_cadeia_de_pais() -> None:
    campos = {
        c.id: c for c in extrair_leiaute((FIXTURES / "nt2025002_v153_leiaute.pdf").read_bytes())
    }
    assert campos["UB12"].xpath == "/NFe/infNFe/det/imposto/IBSCBS"
    assert campos["UB13"].xpath == "/NFe/infNFe/det/imposto/IBSCBS/CST"
    assert campos["UB13"].pai == "UB12"
    # "-x-" (escolha) não é elemento: some do caminho e não tem XPath próprio
    assert campos["UB05"].xpath == "/NFe/infNFe/det/imposto/IS/vBCIS"
    assert campos["UB04"].xpath is None
    # pai do MOC geral (I01 = prod) resolvido pela tabela de raízes
    assert campos["I17c"].xpath == "/NFe/infNFe/det/prod/indBemMovelUsado"
    assert "..." not in campos


# ---- colunas pela geometria ----


def test_cabecalho_com_cerquilha_e_coluna_efeito() -> None:
    # NT 2026.002: "#" no lugar de "Campo", coluna "Efeito", cabeçalho mesclado que desloca o índice
    nt = extrair_regras((FIXTURES / "nt2026002_v111_regras.pdf").read_bytes())
    r = {x.codigo: x for x in nt.regras}
    assert (r["B09-20"].modelos, r["B09-20"].aplicacao, r["B09-20"].msg) == ((55,), "Obrig.", "228")
    assert r["B09-20"].descricao_erro.startswith("Rejeição:")
    assert r["5E17-65"].efeito == "alerta"  # "Efeito" fica de fora; o efeito sai da descrição


def test_tabela_de_regras_de_evento_sem_coluna_modelo() -> None:
    nt = extrair_regras((FIXTURES / "nt2025002_v153_eventos.pdf").read_bytes())
    r = {x.codigo: x for x in nt.regras}
    # sem coluna Modelo: vale o "Modelo:" da descrição do evento (8.4, p. 78), como derivada
    assert r["2P21-10"].modelos == (55,)
    assert r["2P21-10"].modelos_fonte.startswith(
        "derivada: descrição do evento 'Solicitação de Apropriação de crédito presumido'"
    )
    assert r["2P21-10"].texto.startswith("Se tpAutor=2-Empresa Destinatário")
    assert (r["2P21-10"].aplicacao, r["2P21-10"].msg) == ("Obrig.", "575")


# ---- NTs 2026.006/.007/.008/.010 ----


def test_titulo_em_linhas_separadas() -> None:
    capa = (FIXTURES / "nt2026007_v111_capa.pdf").read_bytes()
    assert extrair_regras(capa).numero == "2026.007"
    assert titulo_nt(
        "Nota Técnica 2026.010\nDANFE Reforma Tributária\nVersão 1.00 – Outubro 2026"
    ) == (
        "2026.010",
        "1.00",
    )
    assert titulo_nt("Nota Técnica 2025.002 - Versão 1.53") == ("2025.002", "1.53")


def test_historico_com_homologacao_e_excecao() -> None:
    cron = extrair_cronograma((FIXTURES / "nt2026008_v101_historico.pdf").read_bytes())
    geral = next(c for c in cron if c.versao == "1.01" and c.excecoes)
    assert geral.regras == [] and geral.excecoes == ["NB01-30"]
    assert [d.valor for d in geral.producao] == ["16/11/2026"]
    nb = next(c for c in cron if c.regras == ["NB01-30"])
    assert [d.valor for d in nb.producao] == ["01/03/2027"]
    vb = next(c for c in cron if "VB01-10" in c.regras and c.versao == "1.01")
    assert vb.producao[0].futura


def test_secoes_por_titulo_em_negrito() -> None:
    secoes = extrair_secoes((FIXTURES / "nt2026010_v100_secoes.pdf").read_bytes())
    assert [s.numero for s in secoes][:4] == ["1", "2", "3", "4"]
    assert secoes[0].titulo == "Resumo"
    # item de lista numerado ("1. CBS …") não vira seção
    visao = next(s for s in secoes if s.numero == "2")
    assert "1. CBS" in visao.texto
    assert all("Página" not in s.texto for s in secoes)


def test_risco_pelo_centro_e_celula_partida() -> None:
    # NT 2026.002 v1.11, W16-40/50/60: "55/" riscado (o "6" vizinho fica) -> modelo 65; a célula da
    # regra sai partida pelo detector (só "Se") e é lida por recorte da coluna
    nt = extrair_regras((FIXTURES / "nt2026002_v111_w16.pdf").read_bytes())
    r = {x.codigo: x for x in nt.regras}
    assert [r[c].modelos for c in ("W16-40", "W16-50", "W16-60")] == [(65,), (65,), (65,)]
    assert r["W16-50"].texto.startswith("Se NFC-e com valor total superior a R$ 10.000,00")
    assert "Nome do Destinatário não informado" in r["W16-50"].texto
    assert r["W16-50"].texto.count("Nome do Destinatário") == 1


def test_continuacao_sem_cabecalho_em_outra_grade() -> None:
    # NT 2026.002 v1.11, p. 9-11: a tabela continua na página seguinte sem repetir o cabeçalho
    r = {
        x.codigo: x
        for x in extrair_regras((FIXTURES / "nt2026002_v111_continuacao.pdf").read_bytes()).regras
    }
    assert {"BA10-30", "BA10-40", "BA10-50", "BA20-30"} <= set(r)
    assert (r["BA10-30"].modelos, r["BA10-30"].msg) == ((55,), "319")
    assert (r["BA20-30"].aplicacao, r["BA20-30"].msg) == ("Obrig", "924")  # subcélulas repetidas


def test_cabecalho_sem_celula_modelo() -> None:
    # NT 2026.007 v1.11, p. 11: o cabeçalho sai sem a célula "Modelo"; "1P10-30 55/65" é separado
    r = {
        x.codigo: x
        for x in extrair_regras((FIXTURES / "nt2026007_v111_eventos.pdf").read_bytes()).regras
    }
    assert (r["1P10-30"].modelos, r["1P10-30"].msg) == ((55, 65), "187")
    assert r["1P10-40"].modelos == (55,)
