"""Conferência determinística: o trecho citado sustenta a afirmação (texto ou situação da regra)."""

from datetime import date

from app.chat.conferencia import LinhaVigencia, conferir, fatos_da_afirmacao, sem_citacao

CAPUT_343 = (
    "Art. 343. Em relação aos fatos geradores ocorridos de 1º de janeiro a 31 de dezembro de "
    "2026, o IBS será cobrado mediante aplicação da alíquota estadual de 0,1% (um décimo)."
)
INCISO_343 = "II - compor o Fundo de Compensação de Benefícios Fiscais ou Financeiro-Fiscais."
ART_346 = (
    "Art. 346. (...) a CBS será cobrada mediante aplicação da alíquota de 0,9% (nove décimos)."
)
UB56 = "Regra UB56-10 (modelo 55/65) — pCBS deve ser igual a 0,9% em 2025 e 2026."
D = date(2026, 10, 5)
VIG_UB56 = [
    LinhaVigencia(crt, modelo, sit, D if sit == "definida" else None, None)
    for modelo in (55, 65)
    for crt, sit in [
        (1, "implementacao_futura"),
        (2, "implementacao_futura"),
        (3, "definida"),
        (4, "nao_aplicavel"),
    ]
]
HOJE = date(2026, 11, 29)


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


def test_linha_de_tabela_e_marcadores_seguidos() -> None:
    resposta = (
        "| LC 214/2025 | art. 346 | 0,9% em 2026 [[fonte:3]] |\nX 0,1% [[fonte:1]][[fonte:2]]"
    )
    c = conferir(resposta, {1: CAPUT_343, 2: INCISO_343, 3: ART_346})
    assert c[0].afirmacao == "LC 214/2025 | art. 346 | 0,9% em 2026"
    assert c[0].veredito == "sustenta"
    # marcadores seguidos sustentam juntos: o caput tem os 0,1%
    assert [x.veredito for x in c[1:]] == ["sustenta", "sustenta"]


def test_marcador_no_fim_do_item_responde_pelas_frases_do_item() -> None:
    caput_125 = "Art. 125. Em 2026, o IBS à alíquota estadual de 0,1%, e a CBS à alíquota de 0,9%"
    resposta = "- Em 2026 a CBS é de 0,9%. No mesmo artigo, o IBS é de 0,1% [[fonte:1]]."
    (c,) = conferir(resposta, {1: caput_125})
    assert c.fatos == ("0,9", "0,1") and c.veredito == "sustenta"
    (c,) = conferir(resposta, {1: "§ 4º dispensa do recolhimento, nos termos de lei complementar"})
    assert c.ausentes == ("0,9", "0,1")


def test_data_por_extenso() -> None:
    resposta = (
        "De 1º/1 a 31/12/2026, a CBS é de 0,9% [[fonte:1]]; Simples em 01/03/2027 [[fonte:2]]."
    )
    textos = {
        1: "fatos geradores de 1º de janeiro a 31 de dezembro de 2026, alíquota de 0,9%",
        2: "II - a partir de 1º de março de 2027, para os optantes",
    }
    assert [x.veredito for x in conferir(resposta, textos)] == ["sustenta", "sustenta"]


def test_tabela_de_situacao_citando_a_regra() -> None:
    resposta = (
        "| CRT | Situação |\n|---|---|\n"
        "| 3 (regime normal) | **Definida**, desde 05/10/2026 [[fonte:9]] |\n"
        "| 1 e 2 (Simples Nacional) | **Implementação futura** [[fonte:9]] |\n"
        "| 4 | **Não aplicável** [[fonte:9]] |\n"
        "Para o CRT 1, a UB56-10 está definida desde 05/10/2026 [[fonte:9]]."
    )
    c = conferir(resposta, {9: UB56}, {9: VIG_UB56}, HOJE)
    assert [x.veredito for x in c] == ["sustenta", "sustenta", "sustenta", "nao_sustenta"]
    assert any("CRT 1/55: implementacao_futura" in a for a in c[3].ausentes)
    assert "05/10/2026" in c[3].ausentes  # a data não é a de nenhuma linha do CRT 1


def test_situacao_por_modelo_data_errada_e_linha_encerrada() -> None:
    errada = "Na NFC-e, CRT 3: definida desde 01/11/2026 [[fonte:9]]."
    (c,) = conferir(errada, {9: UB56}, {9: VIG_UB56}, HOJE)
    assert c.ausentes == ("01/11/2026",)
    encerrada = [LinhaVigencia(3, 55, "definida", D, date(2026, 11, 1))]
    (c,) = conferir("CRT 3, modelo 55: definida [[fonte:9]]", {9: UB56}, {9: encerrada}, HOJE)
    assert c.veredito == "nao_sustenta" and "encerrada" in c.ausentes[0]
    # na data de referência anterior ao encerramento, ainda vale
    (c,) = conferir(
        "CRT 3, modelo 55: definida [[fonte:9]]", {9: UB56}, {9: encerrada}, date(2026, 10, 20)
    )
    assert c.veredito == "sustenta"


def test_frases_sem_citacao() -> None:
    resposta = (
        "**A alíquota de teste da CBS em 2026 é de 0,9%.**\n\n"
        "- Art. 346: 0,9% [[fonte:1]]. Em 2027 muda para 8,8%.\n"
        "| CRT | Situação da regra UB56-10 |\n|---|---|\n"
        "| 3 (regime normal) | **Definida**, desde 05/10/2026 |\n"
        "| 1 e 2 | Implementação futura |\n"
        "```xml\n<pCBS>0.90</pCBS>\n```\n"
        "Informe o CRT se quiser detalhes."
    )
    assert sem_citacao(resposta) == [
        "**A alíquota de teste da CBS em 2026 é de 0,9%.**",
        "Em 2027 muda para 8,8%.",
        "3 (regime normal) | **Definida**, desde 05/10/2026",
    ]


def test_aviso_com_data_abreviada_e_modelo_negado() -> None:
    aviso = "Aviso de 12/11/2026\nNTs com produção postergadas de 16-nov PARA 14-DEZ: NT 2026.008"
    (c,) = conferir("O aviso de 12/11/2026 adiou para 14/12/2026 [[fonte:1]].", {1: aviso})
    assert c.veredito == "sustenta"
    vig = [
        LinhaVigencia(1, 55, "definida", D, None),
        LinhaVigencia(1, 65, "nao_aplicavel", None, None),
    ]
    (c,) = conferir(
        "| NB01-20 | Só 55 (não se aplica ao 65) | Definida, desde 05/10/2026 [[fonte:9]] |",
        {9: "Regra NB01-20"},
        {9: vig},
        HOJE,
    )
    assert c.veredito == "sustenta"
    # a data anotada na nota da linha ("data anterior …") também sustenta
    vig_nota = [LinhaVigencia(3, 55, "definida", D, None, "data anterior 16/11/2026 (histórico)")]
    (c,) = conferir(
        "CRT 3, modelo 55: definida desde 05/10/2026 (antes 16/11/2026) [[fonte:9]]",
        {9: "Regra"},
        {9: vig_nota},
        HOJE,
    )
    assert c.veredito == "sustenta"


def test_citacao_de_documento_e_data_derivada() -> None:
    from app.chat.conferencia import MetaDocumento

    doc = MetaDocumento("NT 2026.008 1.01", frozenset({date(2026, 10, 30), date(2026, 12, 14)}))
    resposta = (
        "A v1.01 foi publicada em 30/10/2026 [[doc:3]].\n"
        "A produção foi adiada para 14/12/2026 [[doc:3]].\n"
        "Até 13/12/2026, véspera do adiamento, a regra não vale [[doc:3]].\n"
        "Até 13/12/2026 a SEFAZ não rejeita [[fonte:1]]."
    )
    c = conferir(resposta, {1: "Aviso: produção postergada para 14-DEZ"}, documentos={3: doc})
    assert [(x.tipo, x.veredito) for x in c] == [
        ("doc", "sustenta"),
        ("doc", "sustenta"),
        ("doc", "nao_sustenta"),  # data derivada não sustenta
        ("fonte", "nao_sustenta"),
    ]
    assert c[2].ausentes == ("13/12/2026",)


def test_vigencia_do_trecho_data_de_referencia_e_grupo_de_regras() -> None:
    resposta = (
        "Em 01/11/2026, a redação vigente até 13/11/2026 previa 0,1% [[fonte:1]].\n"
        "As regras W59h-20 e W59i-10 têm a mesma data [[fonte:2]][[fonte:3]]."
    )
    datas = {1: frozenset({date(2026, 7, 31), date(2026, 11, 13)})}
    textos = {1: CAPUT_343, 2: "Regra W59h-20 — x", 3: "Regra W59i-10 — y"}
    c = conferir(resposta, textos, data_referencia=date(2026, 11, 1), datas_trecho=datas)
    assert [x.veredito for x in c] == ["sustenta", "sustenta", "sustenta"]
    assert "01/11/2026" not in c[0].fatos  # a data da pergunta não é fato a conferir


def test_situacao_mencionada_primeiro() -> None:
    vig = [LinhaVigencia(1, 55, "sem_efeitos", None, None)]
    resposta = "CRT 1, modelo 55: sem efeitos; era implementação futura [[fonte:9]]."
    (c,) = conferir(resposta, {9: "Regra"}, {9: vig}, HOJE)
    assert c.veredito == "sustenta"


def test_definida_negada_e_data_iso_na_nota() -> None:
    vig = [
        LinhaVigencia(
            1, 55, "sem_efeitos", None, None, "removida; produção prevista 2026-11-16: sem efeitos"
        )
    ]
    resposta = "CRT 1, modelo 55: não há data de produção definida; sem efeitos [[fonte:9]]."
    (c,) = conferir(resposta, {9: "Regra"}, {9: vig}, HOJE)
    assert c.veredito == "sustenta"
    (c,) = conferir(
        "CRT 1, modelo 55: sem efeitos, produção em 16/11/2026 [[fonte:9]]",
        {9: "Regra"},
        {9: vig},
        HOJE,
    )
    assert c.veredito == "sustenta"
