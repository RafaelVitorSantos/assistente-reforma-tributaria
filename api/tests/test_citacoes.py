"""Filtro de citações no streaming: marcador partido, ID não recuperado, validação no instante."""

import random

from app.chat.citacoes import FiltroCitacoes


def _rodar(pedacos: list[str], recuperados: set[int]) -> tuple[str, FiltroCitacoes, list[int]]:
    f = FiltroCitacoes(lambda i: i in recuperados)
    saida, chips = [], []
    for p in pedacos:
        t, novas = f.alimentar(p)
        saida.append(t)
        chips += [c.trecho_id for c in novas if c.trecho_id is not None]
    t, novas = f.finalizar()
    saida.append(t)
    chips += [c.trecho_id for c in novas if c.trecho_id is not None]
    return "".join(saida), f, chips


def test_marcador_partido_e_valido() -> None:
    texto, f, chips = _rodar(["A CBS é 0,9% [[fon", "te:12", "]] em 2026."], {12})
    assert texto == "A CBS é 0,9% [[fonte:12]] em 2026."
    assert chips == [12] and f.invalidas == 0


def test_id_nao_recuperado_sai_do_texto() -> None:
    texto, f, chips = _rodar(["Ver [[fonte:12]] e [[fonte:99]]."], {12})
    assert texto == "Ver [[fonte:12]] e ."
    assert chips == [12] and f.invalidas == 1
    assert f.avaliadas["fonte:99"].valida is False
    assert f.removidas_novas() == ["fonte:99"] and f.removidas_novas() == []


def test_conteudo_nao_numerico_e_varios_ids() -> None:
    texto, f, chips = _rodar(["X [[ Fonte : 12, 13 ]] Y [[fonte:art. 346]] Z"], {12, 13})
    assert texto == "X [[fonte:12]][[fonte:13]] Y  Z"
    assert chips == [12, 13]
    assert f.avaliadas["fonte:art."].trecho_id is None and f.invalidas == 2


def test_colchetes_comuns_passam() -> None:
    texto, f, _ = _rodar(["Veja [o portal](https://x) e [[nota]] e lista[0", "] fim ["], set())
    assert texto == "Veja [o portal](https://x) e [[nota]] e lista[0] fim ["
    assert f.avaliadas == {}


def test_valida_no_instante_da_emissao() -> None:
    recuperados: set[int] = set()
    f = FiltroCitacoes(lambda i: i in recuperados)
    antes, _ = f.alimentar("cedo [[fonte:7]] ")
    recuperados.add(7)  # a ferramenta só devolveu o 7 depois
    depois, novas = f.alimentar("tarde [[fonte:7]]")
    assert antes == "cedo  " and depois == "tarde [[fonte:7]]"
    assert novas == []  # a falha prevalece: o marcador já foi registrado como inválido
    assert f.avaliadas["fonte:7"].valida is False and f.invalidas == 1


def test_marcador_aberto_no_fim_nao_vira_texto() -> None:
    texto, f, _ = _rodar(["fim [[fonte:12"], {12})
    assert texto == "fim " and f.avaliadas["fonte:12"].valida is False


def test_qualquer_particao_da_o_mesmo_resultado() -> None:
    inteiro = "Em 2026 [[fonte:1]] a CBS [[fonte:2]] tem [link](u) e [[fonte:3]] [x] fim."
    esperado, _, chips_esperados = _rodar([inteiro], {1, 3})
    rnd = random.Random(42)  # noqa: S311 (partições reproduzíveis, não é criptografia)
    for _ in range(200):
        cortes = sorted(rnd.sample(range(1, len(inteiro)), rnd.randint(1, 12)))
        pedacos = [inteiro[a:b] for a, b in zip([0, *cortes], [*cortes, len(inteiro)], strict=True)]
        texto, _, chips = _rodar(pedacos, {1, 3})
        assert (texto, chips) == (esperado, chips_esperados)
    assert esperado == "Em 2026 [[fonte:1]] a CBS  tem [link](u) e [[fonte:3]] [x] fim."


def test_citacao_de_documento() -> None:
    f = FiltroCitacoes(lambda i: i == 12, lambda d: d == 5)
    a, novas_a = f.alimentar("Publicada em 30/10/2026 [[do")
    b, novas_b = f.alimentar("c:5]] e texto [[fonte:12]] e [[doc:12]].")
    assert a + b == "Publicada em 30/10/2026 [[doc:5]] e texto [[fonte:12]] e ."
    assert [(c.tipo, c.documento_id, c.trecho_id) for c in novas_a + novas_b] == [
        ("doc", 5, None),
        ("fonte", None, 12),
    ]
    assert f.avaliadas["doc:12"].valida is False  # trecho 12 recuperado não vale como documento
