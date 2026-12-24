"""Uma regra, um teste: cada mutação do XML modelo dispara a regra da NT 2025.002 e só ela."""

import re
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.analise import regras as r
from app.analise.leitura import ErroXml, ler, mascarar_documento
from app.analise.xsd import validar

MODELO = (Path(__file__).parent / "fixtures" / "nfe_modelo.xml").read_text(encoding="utf-8")


def _cst(**verdadeiros: bool) -> dict[str, bool]:
    """Indicadores do CST: tudo falso, menos o que o teste liga."""
    base = dict.fromkeys(
        (
            "IndDiferimento",
            "IndReducaoAliq",
            "IndExigeTrib",
            "IndMonofasica",
            "IndTransferenciaCred",
            "IndAjusteCompet",
            "IndCredPresIbsZfm",
        ),
        False,
    )
    return base | verdadeiros


TABELAS = r.Tabelas(
    cst={
        "000": _cst(IndExigeTrib=True),
        "400": _cst(),
        "510": _cst(IndExigeTrib=True, IndDiferimento=True, IndReducaoAliq=True),
        "620": _cst(IndMonofasica=True),
        "800": _cst(IndTransferenciaCred=True),
        "810": _cst(IndCredPresIbsZfm=True),
        "811": _cst(IndAjusteCompet=True),
    },
    cclasstrib={"000001": {}, "200022": {"IndTribRegular": True}},
    # dados de teste no formato da tabela aliquota_tributo (os valores da carga da migration 0017)
    aliquotas=[
        r.Aliquota("IBS_UF", "producao", date(2025, 1, 1), date(2027, 1, 1), Decimal("0.1")),
        r.Aliquota("IBS_UF", "producao", date(2027, 1, 1), date(2029, 1, 1), Decimal("0.05")),
        r.Aliquota("IBS_MUN", "producao", date(2025, 1, 1), date(2027, 1, 1), Decimal("0")),
        r.Aliquota("IBS_MUN", "producao", date(2027, 1, 1), date(2029, 1, 1), Decimal("0.05")),
        r.Aliquota("CBS", "producao", date(2025, 1, 1), date(2027, 1, 1), Decimal("0.9")),
        r.Aliquota("IBS_UF", "homologacao", date(2026, 1, 1), date(2027, 1, 1), Decimal("0.05")),
    ],
)


def codigos(xml: str) -> set[str]:
    return {a.codigo for a in r.aplicar(ler(xml.encode()), TABELAS)}


def troca(antigo: str, novo: str) -> str:
    assert antigo in MODELO, antigo
    return MODELO.replace(antigo, novo, 1)


def test_documento_limpo_nao_acusa_nada() -> None:
    assert codigos(MODELO) == set()
    assert len(r.CODIGOS) == 30 and len(set(r.CODIGOS)) == 30


# (código da regra, XML mutado)
CASOS = [
    ("UB12-10", re.sub(r"<IBSCBS>.*?</IBSCBS>", "", MODELO)),
    ("UB13-10", troca("<CST>000</CST><cClassTrib>", "<CST>999</CST><cClassTrib>")),
    # CST sem tributação (400) com o grupo gIBSCBS presente
    ("UB13-20", troca("<CST>000</CST><cClassTrib>", "<CST>400</CST><cClassTrib>")),
    ("UB13-30", re.sub(r"<gIBSCBS>.*?</gIBSCBS>", "", MODELO)),
    (
        "UB13-39",
        troca(
            "</gIBSCBS></IBSCBS>",
            "</gIBSCBS><gIBSCBSMono><qBCMono>1.0000</qBCMono></gIBSCBSMono></IBSCBS>",
        ),
    ),
    ("UB13-40", troca("<CST>000</CST><cClassTrib>", "<CST>620</CST><cClassTrib>")),
    (
        "UB13-44",
        troca(
            "</gIBSCBS></IBSCBS>", "</gIBSCBS><gTransfCred><vIBS>1.00</vIBS></gTransfCred></IBSCBS>"
        ),
    ),
    ("UB13-45", troca("<CST>000</CST><cClassTrib>", "<CST>800</CST><cClassTrib>")),
    (
        "UB112-10",
        troca(
            "</gIBSCBS></IBSCBS>",
            "</gIBSCBS><gAjusteCompet><vIBS>1.00</vIBS></gAjusteCompet></IBSCBS>",
        ),
    ),
    ("UB112-20", troca("<CST>000</CST><cClassTrib>", "<CST>811</CST><cClassTrib>")),
    (
        "UB131-20",
        troca(
            "</gIBSCBS></IBSCBS>",
            "</gIBSCBS><gCredPresIBSZFM><vCredPresIBSZFM>1.00</vCredPresIBSZFM></gCredPresIBSZFM></IBSCBS>",
        ),
    ),
    ("UB131-30", troca("<CST>000</CST><cClassTrib>", "<CST>810</CST><cClassTrib>")),
    ("UB14-10", troca("<cClassTrib>000001</cClassTrib>", "<cClassTrib>999999</cClassTrib>")),
    ("UB18-10", troca("<pIBSUF>0.1000</pIBSUF>", "<pIBSUF>0.2000</pIBSUF>")),
    ("UB37-10", troca("<pIBSMun>0.0000</pIBSMun>", "<pIBSMun>0.0500</pIBSMun>")),
    ("UB56-10", troca("<pCBS>0.9000</pCBS>", "<pCBS>1.0000</pCBS>")),
    (
        "UB35-10",
        troca(
            "<vIBSUF>1.00</vIBSUF></gIBSUF><gIBSMun><pIBSMun>",
            "<vIBSUF>5.00</vIBSUF></gIBSUF><gIBSMun><pIBSMun>",
        ),
    ),
    ("UB67-10", troca("<vCBS>9.00</vCBS></gCBS></gIBSCBS>", "<vCBS>8.00</vCBS></gCBS></gIBSCBS>")),
    (
        "UB22-10",
        troca(
            "<pIBSUF>0.1000</pIBSUF>",
            "<pIBSUF>0.1000</pIBSUF><gDif><pDif>10</pDif><vDif>0.10</vDif></gDif>",
        ),
    ),
    ("UB22-20", troca("<CST>000</CST><cClassTrib>", "<CST>510</CST><cClassTrib>")),
    (
        "UB26-10",
        troca(
            "<pIBSUF>0.1000</pIBSUF>",
            "<pIBSUF>0.1000</pIBSUF><gRed><pRedAliq>10</pRedAliq><pAliqEfet>0.09</pAliqEfet></gRed>",
        ),
    ),
    ("UB26-20", troca("<CST>000</CST><cClassTrib>", "<CST>510</CST><cClassTrib>")),
    (
        "UB45-10",
        troca(
            "<pIBSMun>0.0000</pIBSMun>",
            "<pIBSMun>0.0000</pIBSMun><gRed><pRedAliq>10</pRedAliq><pAliqEfet>0.00</pAliqEfet></gRed>",
        ),
    ),
    (
        "W34-10",
        re.sub(r"<IBSCBS>.*?</IBSCBS>", "", MODELO),
    ),
    ("W35-10", troca("<vBCIBSCBS>1000.00</vBCIBSCBS>", "<vBCIBSCBS>999.00</vBCIBSCBS>")),
    ("W38-10", troca("<gIBSUF><vDif>0.00</vDif>", "<gIBSUF><vDif>5.00</vDif>")),
    (
        "W41-10",
        troca(
            "<vIBSUF>1.00</vIBSUF></gIBSUF><gIBSMun><vDif>",
            "<vIBSUF>5.00</vIBSUF></gIBSUF><gIBSMun><vDif>",
        ),
    ),
    (
        "W46-10",
        troca(
            "<vIBSMun>0.00</vIBSMun></gIBSMun><vIBS>1.00</vIBS><vCredPres>",
            "<vIBSMun>5.00</vIBSMun></gIBSMun><vIBS>1.00</vIBS><vCredPres>",
        ),
    ),
    (
        "W47-10",
        troca("</gIBSMun><vIBS>1.00</vIBS><vCredPres>", "</gIBSMun><vIBS>5.00</vIBS><vCredPres>"),
    ),
    ("W53-10", troca("<gCBS><vDif>0.00</vDif>", "<gCBS><vDif>5.00</vDif>")),
]


@pytest.mark.parametrize(("codigo", "xml"), CASOS, ids=[c for c, _ in CASOS])
def test_cada_regra_dispara(codigo: str, xml: str) -> None:
    assert codigo in codigos(xml)


def test_todas_as_regras_tem_caso() -> None:
    assert {c for c, _ in CASOS} == set(r.CODIGOS)


def test_achado_traz_encontrado_esperado_e_caminho() -> None:
    xml = dict(CASOS)["UB56-10"]
    a = next(x for x in r.aplicar(ler(xml.encode()), TABELAS) if x.codigo == "UB56-10")
    assert (a.item, a.encontrado, a.esperado) == (1, "1.0000", "0.9")
    assert a.caminho == "/NFe/infNFe/det[1]/imposto/IBSCBS/gIBSCBS/gCBS/pCBS"


def test_excecoes_e_anos() -> None:
    # tributação regular: alíquotas devem ser zero
    regular = troca("<cClassTrib>000001</cClassTrib>", "<cClassTrib>200022</cClassTrib>")
    assert {"UB18-10", "UB56-10"} <= codigos(regular)
    zerado = (
        regular.replace("<pIBSUF>0.1000</pIBSUF>", "<pIBSUF>0.0000</pIBSUF>")
        .replace("<pCBS>0.9000</pCBS>", "<pCBS>0.0000</pCBS>")
        .replace("<vIBSUF>1.00</vIBSUF>", "<vIBSUF>0.00</vIBSUF>")
        .replace("<vCBS>9.00</vCBS>", "<vCBS>0.00</vCBS>")
    )
    assert not {"UB18-10", "UB56-10"} & codigos(zerado)
    # devolução (finNFe 4) dispensa UB12 e as alíquotas
    devolucao = troca("<finNFe>1</finNFe>", "<finNFe>4</finNFe>")
    assert not {"UB18-10", "UB56-10"} & codigos(
        devolucao.replace("<pCBS>0.9000</pCBS>", "<pCBS>0.5000</pCBS>").replace(
            "<vCBS>9.00</vCBS>", "<vCBS>5.00</vCBS>"
        )
    )
    # 2027: pIBSUF 0,05 e pCBS livre (a alíquota da CBS passa a ser a da lei)
    em_2027 = troca("2026-11-20T10:00:00-03:00", "2027-02-10T10:00:00-03:00")
    assert "UB18-10" in codigos(em_2027)
    assert "UB56-10" not in codigos(em_2027.replace("<pCBS>0.9000</pCBS>", "<pCBS>8.8000</pCBS>"))


def test_ano_sem_aliquota_na_tabela_fica_registrado_nos_limites() -> None:
    # a tabela só tem a CBS até 2026 e o IBS até 2028: depois, a regra não confere e o resultado diz
    def limites(ano: int, xml: str = MODELO) -> list[str]:
        doc = ler(xml.replace("2026-11-20T10:00:00-03:00", f"{ano}-02-10T10:00:00-03:00").encode())
        return r.limites_do_documento(doc, TABELAS)

    assert limites(2026) == []
    (cbs,) = limites(2027)
    assert "CBS (pCBS) não foi conferida (UB56-10)" in cbs
    assert "tabela de alíquotas aprovadas não tem valor" in cbs and "10/02/2027" in cbs
    regras = [re.search(r"\((UB[\d-]+)\)", x).group(1) for x in limites(2029)]  # type: ignore[union-attr]
    assert regras == ["UB56-10", "UB18-10", "UB37-10"]
    # devolução dispensa as regras de alíquota: nada a registrar
    assert limites(2027, troca("<finNFe>1</finNFe>", "<finNFe>4</finNFe>")) == []
    # tabela vazia (nada aprovado): nenhuma alíquota é conferida, e as três ficam registradas
    vazia = r.Tabelas(cst=TABELAS.cst, cclasstrib=TABELAS.cclasstrib)
    assert len(r.limites_do_documento(ler(MODELO.encode()), vazia)) == 3
    assert not {"UB18-10", "UB56-10"} & {
        a.codigo
        for a in r.aplicar(
            ler(MODELO.replace("<pCBS>0.9000</pCBS>", "<pCBS>0.5000</pCBS>").encode()), vazia
        )
    }


def test_homologacao_aceita_tambem_o_valor_registrado_para_ela() -> None:
    # o XML modelo é de homologação (tpAmb 2)
    homologacao = troca("<pIBSUF>0.1000</pIBSUF>", "<pIBSUF>0.0500</pIBSUF>")
    assert "UB18-10" not in codigos(homologacao)
    producao = homologacao.replace("<tpAmb>2</tpAmb>", "<tpAmb>1</tpAmb>")
    assert "UB18-10" in codigos(producao)  # em produção só 0,1

    def esperado(xml: str) -> str | None:
        doc = ler(xml.replace("<pIBSUF>0.0500", "<pIBSUF>0.0700").encode())
        return next(a.esperado for a in r.aplicar(doc, TABELAS) if a.codigo == "UB18-10")

    assert esperado(producao) == "0.1"
    assert esperado(homologacao) == "0.05 ou 0.1"
    assert ler(producao.encode()).ambiente == "producao"
    assert ler(homologacao.encode()).ambiente == "homologacao"


def test_grupos_por_cst_e_excecao_da_perda_em_estoque() -> None:
    sem_grupo = re.sub(r"<gIBSCBS>.*?</gIBSCBS>", "", MODELO)
    assert "UB13-30" in codigos(sem_grupo)
    # nota de débito de perda em estoque (tpNFDebito 07) dispensa "grupo não informado"
    perda = sem_grupo.replace("<finNFe>1</finNFe>", "<finNFe>1</finNFe><tpNFDebito>07</tpNFDebito>")
    assert "UB13-30" not in codigos(perda)
    mono = troca("<CST>000</CST><cClassTrib>", "<CST>620</CST><cClassTrib>")
    assert {"UB13-20", "UB13-40"} <= codigos(mono)
    assert "UB13-40" not in codigos(
        mono.replace("<finNFe>1</finNFe>", "<finNFe>1</finNFe><tpNFDebito>07</tpNFDebito>")
    )
    # tabela sem os indicadores (versão antiga): a regra não julga
    antiga = r.Tabelas(cst={"000": {}}, cclasstrib=TABELAS.cclasstrib)
    assert not {
        c
        for c in (a.codigo for a in r.aplicar(ler(MODELO.encode()), antiga))
        if c.startswith("UB13-")
    }


def test_tolerancia_de_um_centavo() -> None:
    assert "UB35-10" not in codigos(
        MODELO.replace(
            "<vIBSUF>1.00</vIBSUF></gIBSUF><gIBSMun><pIBSMun>",
            "<vIBSUF>1.01</vIBSUF></gIBSUF><gIBSMun><pIBSMun>",
        )
    )
    assert "UB35-10" in codigos(
        MODELO.replace(
            "<vIBSUF>1.00</vIBSUF></gIBSUF><gIBSMun><pIBSMun>",
            "<vIBSUF>1.02</vIBSUF></gIBSUF><gIBSMun><pIBSMun>",
        )
    )


def test_recalculo_mostra_informado_e_recalculado() -> None:
    rec = r.recalculo(ler(MODELO.encode()))
    assert rec["itens"][0]["CBS"] == {"informado": "9.00", "recalculado": "9.00"}
    assert rec["totais"]["vIBS"] == {"informado": "1.00", "soma_dos_itens": "1.00"}


# ---------------------------------------------------------------- leitura segura e XSD


def test_xsd_do_modelo_e_do_xml_quebrado() -> None:
    erros, sem_assinatura = validar(ler(MODELO.encode()).raiz)
    assert erros == [] and sem_assinatura is True
    quebrado = MODELO.replace("<CFOP>5102</CFOP>", "")
    erros, _ = validar(ler(quebrado.encode()).raiz)
    assert erros and "det" in erros[0].caminho


def test_leitura_recusa_o_que_nao_e_nfe() -> None:
    for conteudo, trecho in [
        (b"", "vazio"),
        (b"<NFe", "mal formado"),
        (b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><NFe/>', "DTD"),
        # entidade externa (XXE): recusada antes de qualquer leitura de arquivo ou rede
        (
            b'<?xml version="1.0"?><!DOCTYPE NFe [<!ENTITY x SYSTEM "file:///c:/windows/win.ini">]>'
            b"<NFe>&x;</NFe>",
            "DTD",
        ),
        (
            b'<NFe xmlns="http://www.portalfiscal.inf.br/nfe"><!ENTITY x SYSTEM "http://exemplo.invalid/">'
            b"</NFe>",
            "DTD",
        ),
        (b"<a/>", "não é uma NF-e"),
        (MODELO.replace("<mod>55</mod>", "<mod>57</mod>").encode(), "modelo 57"),
        (b"x" * (5 * 1024 * 1024 + 1), "limite"),
    ]:
        with pytest.raises(ErroXml, match=trecho):
            ler(conteudo)


def test_mascara_de_documentos() -> None:
    assert mascarar_documento("12345678000195") == "12.345.***/****-**"
    assert mascarar_documento("12345678909") == "***.456.***-**"
    d = ler(MODELO.encode())
    assert d.emitente == "12.345.***/****-**" and "98765432" not in d.destinatario


@pytest.mark.parametrize(
    "valor", ["1e308", "NaN", "Infinity", "-Infinity", "sNaN", "1e16", "abc", ""]
)
def test_valor_absurdo_ou_ilegivel_nao_derruba_a_analise(valor: str) -> None:
    xml = troca("<vBC>1000.00</vBC><gIBSUF>", f"<vBC>{valor}</vBC><gIBSUF>")
    r.aplicar(ler(xml.encode()), TABELAS)  # não levanta


def test_valor_normal_continua_lido() -> None:
    assert ler(MODELO.encode()).itens[0].ibscbs.dec("gIBSCBS/vBC") == 1000  # type: ignore[union-attr]


def test_nitem_e_numeros_ilegiveis_nao_derrubam() -> None:
    doc = ler(MODELO.replace('nItem="1"', 'nItem="x"').encode())
    assert [i.n for i in doc.itens] == [1]  # sem nItem legível, vale a ordem
    doc = ler(
        MODELO.replace("<CRT>3</CRT>", "<CRT>²</CRT>").replace("<finNFe>1", "<finNFe>٣").encode()
    )
    assert doc.crt is None


def test_estrutura_abusiva_e_recusada_antes_do_xsd() -> None:
    muitos = MODELO.replace(
        "<infNFe ", "<infNFe " + " ".join(f'a{i}="1"' for i in range(50)) + " ", 1
    )
    with pytest.raises(ErroXml, match="atributos"):
        ler(muitos.encode())
    fundo = "<a>" * 100 + "</a>" * 100
    with pytest.raises(ErroXml):
        ler(fundo.encode())
    assert ler(MODELO.encode()).modelo == 55  # o documento normal passa
