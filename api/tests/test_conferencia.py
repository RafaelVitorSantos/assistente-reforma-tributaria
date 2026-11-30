"""Conferência determinística: o texto do trecho citado contém o fato da afirmação."""

from app.chat.conferencia import conferir, fatos_da_afirmacao

CAPUT_343 = (
    "Art. 343. Em relação aos fatos geradores ocorridos de 1º de janeiro a 31 de dezembro de "
    "2026, o IBS será cobrado mediante aplicação da alíquota estadual de 0,1% (um décimo)."
)
INCISO_343 = (
    "II - compor o Fundo de Compensação de Benefícios Fiscais ou Financeiro-Fiscais do ICMS."
)
ART_346 = (
    "Art. 346. (...) a CBS será cobrada mediante aplicação da alíquota de 0,9% (nove décimos)."
)


def test_fatos() -> None:
    assert fatos_da_afirmacao("pCBS = 0,9 e 0,1% desde 05/10/2026 na UB56-10") == (
        "0,9",
        "0,1",
        "05/10/2026",
        "UB56-10",
    )
    assert fatos_da_afirmacao("art. 195, V, da CF; 1º/1 a 31/12/2026") == ("31/12/2026",)
    assert fatos_da_afirmacao("alíquota de 10%") == ("10",)


def test_caput_sustenta_e_inciso_nao() -> None:
    resposta = (
        "**IBS no mesmo ano:** a alíquota estadual é de 0,1% (LC 214/2025, art. 343) [[fonte:2]].\n"
        "Em 2026 a CBS é de 0,9% [[fonte:3]]. A dispensa depende de lei complementar [[fonte:3]]."
    )
    c = conferir(resposta, {1: CAPUT_343, 2: INCISO_343, 3: ART_346})
    assert [(x.trecho_id, x.veredito) for x in c] == [
        (2, "nao_sustenta"),
        (3, "sustenta"),
        (3, "nao_verificavel"),
    ]
    assert c[0].ausentes == ("0,1",)
    corrigida = conferir(resposta.replace("fonte:2", "fonte:1"), {1: CAPUT_343, 3: ART_346})
    assert corrigida[0].veredito == "sustenta"


def test_celula_de_tabela_e_marcadores_seguidos() -> None:
    resposta = (
        "| LC 214/2025 | art. 346 | 0,9% em 2026 [[fonte:3]] |\nX 0,1% [[fonte:1]][[fonte:2]]"
    )
    c = conferir(resposta, {1: CAPUT_343, 2: INCISO_343, 3: ART_346})
    assert c[0].afirmacao == "0,9% em 2026" and c[0].veredito == "sustenta"
    assert [x.veredito for x in c[1:]] == ["sustenta", "nao_sustenta"]


def test_datas_nao_conferidas_em_regra_de_nt() -> None:
    resposta = "Definida desde 05/10/2026 na UB56-10 [[fonte:9]]."
    texto = "Regra UB56-10 (modelo 55/65) — pCBS igual a 0,9%."
    assert conferir(resposta, {9: texto}, regras_nt={9})[0].veredito == "sustenta"
    assert conferir(resposta, {9: texto})[0].ausentes == ("05/10/2026",)


def test_data_por_extenso() -> None:
    resposta = (
        "De 1º/1 a 31/12/2026, a CBS é de 0,9% [[fonte:1]]; Simples em 01/03/2027 [[fonte:2]]."
    )
    textos = {
        1: "fatos geradores de 1º de janeiro a 31 de dezembro de 2026, alíquota de 0,9%",
        2: "II - a partir de 1º de março de 2027, para os optantes",
    }
    assert [x.veredito for x in conferir(resposta, textos)] == ["sustenta", "sustenta"]


def test_marcador_no_fim_do_item_responde_pelas_frases_do_item() -> None:
    caput_125 = "Art. 125. Em 2026, o IBS à alíquota estadual de 0,1%, e a CBS à alíquota de 0,9%"
    resposta = "- Em 2026 a CBS é de 0,9%. No mesmo artigo, o IBS é de 0,1% [[fonte:1]]."
    (c,) = conferir(resposta, {1: caput_125})
    assert c.fatos == ("0,9", "0,1") and c.veredito == "sustenta"
    (c,) = conferir(resposta, {1: "§ 4º dispensa do recolhimento, nos termos de lei complementar"})
    assert c.ausentes == ("0,9", "0,1")
