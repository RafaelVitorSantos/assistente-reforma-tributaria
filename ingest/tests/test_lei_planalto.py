"""Parser do Planalto contra recortes reais (tests/fixtures/README.md explica a origem)."""

import os
import re
from datetime import date
from pathlib import Path

import pytest

from chatrt_ingest.parsers import NormaParseada, parse_planalto

FIXTURES = Path(__file__).parent / "fixtures"
CORPUS = os.environ.get("CHATRT_CORPUS_DIR")
corpus_real_skip = pytest.mark.skipif(
    not CORPUS, reason="defina CHATRT_CORPUS_DIR com os HTMLs completos"
)


@pytest.fixture(scope="module")
def lc214() -> NormaParseada:
    return parse_planalto((FIXTURES / "lc214_recorte.html").read_bytes())


@pytest.fixture(scope="module")
def ec132() -> NormaParseada:
    return parse_planalto((FIXTURES / "ec132_recorte.html").read_bytes())


# ---- cabeçalho ----


def test_cabecalho(lc214: NormaParseada, ec132: NormaParseada) -> None:
    assert (lc214.tipo, lc214.numero, lc214.data) == ("lc", "214", date(2025, 1, 16))
    assert lc214.ementa is not None and lc214.ementa.startswith("Institui o Imposto sobre Bens")
    assert (ec132.tipo, ec132.numero, ec132.data) == ("ec", "132", date(2023, 12, 20))
    assert ec132.ementa == "Altera o Sistema Tributário Nacional."


@pytest.mark.corpus_real
@corpus_real_skip
@pytest.mark.parametrize(
    ("arquivo", "publicacao"),
    [
        ("lcp214.htm", date(2025, 1, 16)),
        ("lcp227.htm", date(2026, 1, 14)),
        ("emc132.htm", date(2023, 12, 21)),
    ],
)
def test_data_de_publicacao_no_dou(arquivo: str, publicacao: date) -> None:
    n = parse_planalto((Path(str(CORPUS)) / arquivo).read_bytes())
    assert n.data_publicacao == publicacao


def test_recortes_nao_geram_avisos(lc214: NormaParseada, ec132: NormaParseada) -> None:
    # O recorte pula artigos de propósito (4 -> 33 -> 81-A...): só "salto de numeração" é esperado.
    assert [a for a in lc214.avisos if not a.startswith("salto de numeração")] == []
    assert ec132.avisos == []


# ---- hierarquia ----


def test_hierarquia_artigo_inciso_alinea(lc214: NormaParseada) -> None:
    d = lc214.por_chave()
    assert d["art3.inc2.alc"].caminho == "art. 3º > inciso II > alínea c"
    assert d["art3.inc2.alc"].texto == "c) prestação ou disponibilização de serviço;"
    # contexto = caput do artigo › texto do inciso (regra de chunking do PROMPT)
    assert d["art3.inc2.alc"].contexto == (
        "Art. 3º Para fins desta Lei Complementar, consideram-se: › II - fornecimento:"
    )
    assert d["art3"].contexto is None


def test_incisos_de_paragrafo_ficam_sob_o_paragrafo(lc214: NormaParseada) -> None:
    d = lc214.por_chave()
    assert "art4.par2.inc8" in d
    assert "art4.inc8" not in d
    assert d["art343.parunico.inc2"].caminho == "art. 343 > parágrafo único > inciso II"


def test_rotulo_com_espaco_antes_do_ponto_e_sufixo(lc214: NormaParseada) -> None:
    d = lc214.por_chave()
    assert d["art2"].texto.startswith("Art. 2º O IBS e a CBS são informados")  # "Art . 2º" no HTML
    assert d["art81-a"].caminho == "art. 81-A"
    assert d["art33.par2-a"].caminho == "art. 33 > § 2º-A"


def test_chaves_unicas_e_ordem_crescente(lc214: NormaParseada) -> None:
    chaves = [x.chave for x in lc214.dispositivos]
    assert len(chaves) == len(set(chaves))
    ordens = [x.ordem for x in lc214.dispositivos]
    assert ordens == sorted(ordens)


def test_alvo_do_eval_art_346(lc214: NormaParseada) -> None:
    d = lc214.por_chave()
    assert "a CBS será cobrada mediante aplicação da alíquota de 0,9%" in d["art346"].texto
    assert "o IBS será cobrado mediante aplicação da alíquota estadual de 0,1%" in d["art343"].texto


# ---- redação anterior, anotações e revogação ----


def test_redacao_anterior_riscada_e_anotacao_com_link(lc214: NormaParseada) -> None:
    par4 = lc214.por_chave()["art4.par4"]
    assert par4.texto.endswith("atividade econômica não habitual.")
    assert len(par4.redacoes_anteriores) == 1
    assert "observado o disposto no § 4º do art. 57" in par4.redacoes_anteriores[0]
    (anot,) = par4.anotacoes
    assert (anot.tipo, anot.norma, anot.href) == (
        "redacao_dada",
        "LC 227/2026",
        "Lcp227.htm#art174",
    )
    assert "Redação dada" not in par4.texto  # anotação sai do texto
    assert par4.ancora == "art4§4"


def test_incisos_do_paragrafo_antigo_viram_revogados(lc214: NormaParseada) -> None:
    d = lc214.por_chave()
    for chave in ("art33.par4.inc1", "art33.par4.inc2"):
        assert d[chave].revogado and d[chave].texto == ""
        assert d[chave].redacoes_anteriores
    assert not d["art33.par4"].revogado
    assert d["art33.par4"].texto.startswith("§ 4º O Comitê Gestor do IBS (CGIBS)")


def test_paragrafo_revogado_funde_as_duas_linhas_do_planalto(lc214: NormaParseada) -> None:
    par5 = lc214.por_chave()["art33.par5"]
    assert par5.revogado and par5.texto == ""
    assert "será irretratável" in par5.redacoes_anteriores[0]
    assert any(a.tipo == "revogado" and a.norma == "LC 227/2026" for a in par5.anotacoes)
    assert "art33.par5~2" not in lc214.por_chave()


def test_incluido_por_lc_227(lc214: NormaParseada) -> None:
    (anot,) = lc214.por_chave()["art81-a"].anotacoes
    assert (anot.tipo, anot.norma) == ("incluido", "LC 227/2026")


# ---- texto citado ----


def test_texto_citado_nao_vira_artigo_proprio(lc214: NormaParseada) -> None:
    d = lc214.por_chave()
    assert "art9" not in d and "art44" not in d
    citado = d["art496.cit.art9.inc4.alb"]
    assert citado.caminho == "art. 496 > texto citado > art. 9º > inciso IV > alínea b"
    assert citado.citado_de == "Lei 5.172/1966"
    assert not citado.texto.endswith(("”", "(NR)"))
    assert d["art497.cit.art44.parunico"].citado_de == "DL 37/1966"


def test_linhas_de_reticencias_nao_geram_trecho(lc214: NormaParseada) -> None:
    assert not any(
        re.fullmatch(r"[\s.…”\"]*", x.texto) and not x.revogado for x in lc214.dispositivos
    )


def test_citacao_termina_no_proximo_artigo_proprio(lc214: NormaParseada) -> None:
    d = lc214.por_chave()
    assert d["art497"].texto.startswith("Art. 497. O Decreto-Lei nº 37")
    assert d["art498"].texto.startswith("Art. 498. A Lei nº 10.931")


def test_ec132_conteudo_e_a_cf_citada(ec132: NormaParseada) -> None:
    d = ec132.por_chave()
    proprios = [x.chave for x in ec132.dispositivos if x.tipo == "artigo" and ".cit" not in x.chave]
    assert proprios == ["art1", "art2"]
    art156a = d["art1.cit.art156-a"]
    assert art156a.citado_de == "CF"
    assert art156a.texto.startswith("Art. 156-A. Lei complementar instituirá imposto sobre bens")
    assert d["art1.cit.art156-a.par1.inc3"].caminho == (
        "art. 1º > texto citado > art. 156-A > § 1º > inciso III"
    )
    assert d["art2.cit.art76-a"].citado_de == "ADCT"


# ---- anexos ----


def test_anexo_vira_linhas_de_tabela_com_contexto(lc214: NormaParseada) -> None:
    d = lc214.por_chave()
    arroz = d["anexo1.t1.l1"]
    assert arroz.tipo == "tabela_linha"
    assert arroz.texto.startswith("1 | Arroz das subposições 1006.20")
    assert arroz.contexto is not None and "REDUÇÃO A ZERO" in arroz.contexto
    assert "ITEM" in arroz.contexto  # cabeçalho da tabela


def test_assinatura_encerra_artigos(lc214: NormaParseada) -> None:
    assert not any("LULA DA SILVA" in x.texto for x in lc214.dispositivos)


# ---- documentos completos (opcional) ----

corpus_real = corpus_real_skip


def _artigos_proprios(n: NormaParseada) -> list[int]:
    return sorted(
        {
            int(m.group(1))
            for x in n.dispositivos
            if x.tipo == "artigo"
            and ".cit" not in x.chave
            and (m := re.match(r"art(\d+)", x.chave))
        }
    )


@pytest.mark.corpus_real
@corpus_real
@pytest.mark.parametrize(
    ("arquivo", "ultimo"), [("lcp214.htm", 544), ("lcp227.htm", 182), ("emc132.htm", 23)]
)
def test_numeracao_continua_nos_documentos_completos(arquivo: str, ultimo: int) -> None:
    n = parse_planalto((Path(str(CORPUS)) / arquivo).read_bytes())
    assert _artigos_proprios(n) == list(range(1, ultimo + 1))
    assert all(a.startswith("chave duplicada") for a in n.avisos)  # só erros da própria fonte


@pytest.mark.corpus_real
@corpus_real
def test_multivigente_bate_com_compilado() -> None:
    base = Path(str(CORPUS))
    mv = parse_planalto((base / "lcp214.htm").read_bytes()).por_chave()
    cp = parse_planalto((base / "lcp214compilado.htm").read_bytes()).por_chave()
    proprios = [
        k for k, x in mv.items() if ".cit" not in k and not k.startswith("anexo") and not x.revogado
    ]
    assert len(proprios) > 4000
    assert [k for k in proprios if k not in cp or cp[k].texto != mv[k].texto] == []


def test_tabela_de_uma_coluna_categoria_e_codigos() -> None:
    # LC 214, Anexo XVII: a categoria e os NCMs vêm em linhas alternadas de uma tabela de 1 coluna
    from chatrt_ingest.parsers.lei_planalto import pares_titulo_codigos

    linhas = [
        ("Veículos", False),
        ("87.03; 8704.21", False),
        ("Bebidas açucaradas", False),
        ("2202.10.00", False),
        ("Concursos de prognósticos", False),
    ]
    assert pares_titulo_codigos(linhas) == [
        ("Veículos: 87.03; 8704.21", False),
        ("Bebidas açucaradas: 2202.10.00", False),
        ("Concursos de prognósticos", False),
    ]
    # tabela comum (com colunas ou cabeçalho numérico) fica como antes
    assert pares_titulo_codigos([("Item | NCM", False), ("1 | 1006.20", False)]) is None
    assert pares_titulo_codigos([("Descrição", False), ("Arroz", False)]) is None
