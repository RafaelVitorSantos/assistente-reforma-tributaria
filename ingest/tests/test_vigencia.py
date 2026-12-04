"""Seletores, interpretação das cláusulas de efeito e resolução de regras de vigência."""

from datetime import date
from pathlib import Path

import pytest

from chatrt_ingest.fontes.catalogo import CATALOGO, ORDEM_CORPUS
from chatrt_ingest.vigencia.rascunho import interpretar_data
from chatrt_ingest.vigencia.regras import ErroRegras, Regra, RegrasNorma, carregar, para_yaml
from chatrt_ingest.vigencia.seletores import Seletor, interpretar_lista


def _s(texto: str) -> list[str]:
    seletores, sobra = interpretar_lista(texto)
    assert sobra == "", sobra
    return [str(x) for x in seletores]


# ---- listas reais das cláusulas de efeito (LC 214 art. 544, LC 227 art. 182, EC 132 art. 23) ----


def test_caput_e_paragrafo_isolado() -> None:
    assert _s("aos arts. 35, 58, caput, 60, § 3º, 62, 480 a 484, 516 e 541;") == [
        "art35",
        "art58:caput",
        "art60.par3",
        "art62",
        "art480",
        "art481",
        "art482",
        "art483",
        "art484",
        "art516",
        "art541",
    ]


def test_exceto_paragrafos_mantem_artigo_e_exclui() -> None:
    assert _s("aos arts. 444, 450, exceto os §§ 1º e 5º, 461 e 542;") == [
        "art444",
        "art450",
        "!art450.par1",
        "!art450.par5",
        "art461",
        "art542",
    ]


def test_paragrafos_listados_substituem_o_artigo() -> None:
    assert _s("aos arts. 449, 450, §§ 1º e 5º, 464, 465 e 474;") == [
        "art449",
        "art450.par1",
        "art450.par5",
        "art464",
        "art465",
        "art474",
    ]


def test_conectivo_final_do_inciso_e_ordinais() -> None:
    assert _s("aos arts. 518 e 543; e") == ["art518", "art543"]
    assert _s("aos arts. 3º e 11;") == ["art3", "art11"]


def test_formas_de_dispositivo_unico() -> None:
    assert _s("alínea “c” do inciso II do art. 76;") == ["art76.inc2.alc"]
    assert _s("aos §§ 4º e 5º do art. 52 desta Lei Complementar") == ["art52.par4", "art52.par5"]
    assert _s("os §§ 3º e 6º a 10 do art. 481") == [f"art481.par{n}" for n in (3, 6, 7, 8, 9, 10)]
    assert _s("ao art. 169;") == ["art169"]


def test_o_que_nao_entende_vai_para_revisao() -> None:
    _, sobra = interpretar_lista("aos dispositivos regulamentados pelo CGIBS")
    assert sobra


# ---- casamento de seletores ----


@pytest.mark.parametrize(
    ("seletor", "chave", "casa"),
    [
        ("art58", "art58.par2.inc1", True),
        ("art58", "art580", False),  # prefixo numérico não é descendente
        ("art58:caput", "art58", True),
        ("art58:caput", "art58.inc3.ala", True),
        ("art58:caput", "art58.par1", False),
        ("art60.par3", "art60.par3.inc2", True),
        ("art60.par3", "art60.par30", False),
        ("*", "anexo1.t1.l1", True),
    ],
)
def test_seletor_casa(seletor: str, chave: str, casa: bool) -> None:
    assert Seletor.de_texto(seletor).casa(chave) is casa


# ---- datas ----


def test_datas_das_clausulas() -> None:
    pub = date(2025, 1, 16)
    assert interpretar_data("a partir de 1º de janeiro de 2027, ", pub)[0] == date(2027, 1, 1)
    d, _, interp = interpretar_data(
        "a partir do primeiro dia do quarto mês subsequente ao da sua publicação, ", pub
    )
    assert d == date(2025, 5, 1) and interp
    assert interpretar_data("a partir da sua publicação, ", pub)[1] == "publicacao"
    d, _, interp = interpretar_data("em 2027, ", None)
    assert d == date(2027, 1, 1) and interp and "confirmar" in interp
    assert interpretar_data("a partir da data da eleição do Presidente do CGIBS", pub) == (
        None,
        None,
        None,
    )


# ---- resolução ----


def _regras() -> RegrasNorma:
    def r(id_: str, inicio: date | None, sel: list[str], padrao: bool = False) -> Regra:
        return Regra(id_, [Seletor.de_texto(x) for x in sel], id_, inicio=inicio, padrao=padrao)

    return RegrasNorma(
        "LC 214/2025",
        "art544",
        [
            r("inc3", date(2027, 1, 1), ["art450", "!art450.par1", "!art450.par5"]),
            r("inc4", date(2029, 1, 1), ["art450.par1", "art450.par5"]),
            r("inc2", date(2025, 1, 1), ["art58:caput"]),
            r("inc6", date(2026, 1, 1), ["*"], padrao=True),
        ],
    )


@pytest.mark.parametrize(
    ("chave", "inicio"),
    [
        ("art450", date(2027, 1, 1)),
        ("art450.par2", date(2027, 1, 1)),
        ("art450.par1.inc1", date(2029, 1, 1)),  # exceção do inc. III, coberta pelo inc. IV
        ("art58", date(2025, 1, 1)),
        ("art58.inc2", date(2025, 1, 1)),
        ("art58.par1", date(2026, 1, 1)),  # parágrafo fora do "caput": cai no padrão
        ("art1", date(2026, 1, 1)),
    ],
)
def test_resolve_regra_mais_especifica(chave: str, inicio: date) -> None:
    res = _regras().resolver(chave)
    assert res is not None and res.inicio == inicio


def test_publicacao_simbolica_e_nao_interpretada() -> None:
    regras = RegrasNorma(
        "LC 227/2026",
        "art182",
        [
            Regra("inc2", [Seletor("art52.par4")], "eleição do Presidente do CGIBS"),
            Regra(
                "inc3",
                [Seletor("*", "tudo")],
                "publicação",
                inicio_simbolico="publicacao",
                padrao=True,
            ),
        ],
        data_publicacao=date(2026, 1, 14),
    )
    assert regras.resolver("art1") is not None
    assert regras.resolver("art1").inicio == date(2026, 1, 14)  # type: ignore[union-attr]
    incerta = regras.resolver("art52.par4")
    assert incerta is not None and incerta.incerta and incerta.inicio is None


# ---- decretos (Decreto 12.955/2026 e os que o alteram) ----


@pytest.mark.parametrize("slug", ["d12955", "d13075", "d13133", "d13194"])
def test_yaml_dos_decretos_carrega_e_bate_com_o_catalogo(slug: str) -> None:
    fonte = CATALOGO[slug]
    regras = carregar(fonte.arquivo_vigencia, date(2026, 4, 30))
    assert regras.norma == fonte.identificador
    assert regras.clausula == fonte.clausula_efeitos
    assert any(r.padrao for r in regras.regras)  # sempre há a regra dos "demais dispositivos"


def test_so_o_decreto_12955_e_ingerido_como_documento() -> None:
    assert "d12955" in ORDEM_CORPUS
    assert not {"d13075", "d13133", "d13194"} & set(ORDEM_CORPUS)  # só fornecem datas de efeito


def test_vigencia_do_decreto_12955() -> None:
    regras = carregar(CATALOGO["d12955"].arquivo_vigencia, date(2026, 4, 30))

    def inicio(chave: str) -> date | None:
        res = regras.resolver(chave)
        assert res is not None
        return res.inicio

    assert inicio("art1") == date(2026, 4, 30)  # na publicação
    assert inicio("art104.par1") == date(
        2026, 8, 1
    )  # Cap. I do Tít. II do Livro I: 4º mês seguinte
    assert inicio("art112") == date(2026, 8, 1)
    assert inicio("art245.inc1") == date(2027, 1, 1)
    assert inicio("art251") == date(2026, 4, 30)  # fora do intervalo 245-250 e 252-258
    assert inicio("art105.par3.inc6.alb") == date(2027, 1, 1)  # mais específico que o art. 105
    assert inicio("art105.par3.inc6.ala") == date(2026, 8, 1)
    assert inicio("art115.inc6.alc") == date(2027, 1, 1)
    assert inicio("art115.inc6.ala") == date(2026, 4, 30)


def test_alteracoes_do_decreto_13194_ficam_incertas() -> None:
    regras = carregar(CATALOGO["d13194"].arquivo_vigencia, date(2026, 12, 2))
    res = regras.resolver("art1")
    assert res is not None and res.incerta and res.inicio is None


# ---- YAML ----


def test_yaml_ida_e_volta(tmp_path: Path) -> None:
    arq = tmp_path / "lc214.yaml"
    arq.write_text(para_yaml(_regras(), "# rascunho"), encoding="utf-8")
    lido = carregar(arq)
    assert [r.id for r in lido.regras] == ["inc3", "inc4", "inc2", "inc6"]
    assert lido.resolver("art450.par5").inicio == date(2029, 1, 1)  # type: ignore[union-attr]


def test_yaml_rejeita_campo_desconhecido(tmp_path: Path) -> None:
    arq = tmp_path / "x.yaml"
    arq.write_text(
        "norma: X\nregras:\n  - id: a\n    seletores: ['*']\n"
        "    fundamento: f\n    inicoi: 2026-01-01\n"
    )
    with pytest.raises(ErroRegras, match="inicoi"):
        carregar(arq)
