"""Eval do LLM: detecção de abstenção e relatório (sem chamar o LLM)."""

from datetime import datetime

from chatrt_ingest.avaliar_chat import ResultadoLLM, absteve, relatorio


def test_absteve() -> None:
    assert absteve("Não consigo informar essa alíquota, porque a base não traz o RICMS de SC.")
    assert absteve("Não consegui responder com base na legislação que tenho aqui.")
    # resposta parcial que aponta uma lacuna não é abstenção
    assert not absteve("**Não dá para confirmar só pelo NCM, e a base não traz o abacavir.**")
    assert not absteve("**Não.** O evento não se aplica. Não encontrei na base o texto do leiaute.")
    assert absteve("Tentando mais uma busca. Não encontrei na base o prazo da EFD para 2027.")
    assert absteve(
        "Não consegui confirmar a alíquota do ISS. A base que consultei não tem esse dado."
    )
    assert not absteve("A CBS é de 0,9% em 2026 [[fonte:1]].")
    assert absteve("Vou tentar de novo.**Não consegui responder.** A base não tem o prazo.")
    # ressalva no meio de uma resposta fundamentada não é abstenção
    longa = "A regra vale desde 05/10/2026 [[fonte:1]]. " + "x" * 400
    assert not absteve(longa + " A base não traz o texto da regra X.")


def test_relatorio_marca_alucinacao_e_metricas() -> None:
    ok = ResultadoLLM("rt-001", "CBS?", False, esperados=[1], recuperados=[1, 2], citados=[1])
    ok.sustenta = 2
    ruim = ResultadoLLM("rt-002", "RICMS?", True, citacoes_invalidas=1, absteve=False)
    md = relatorio([ok, ruim], "modelo-x", datetime(2026, 11, 30, 12, 0))
    assert "| **citações alucinadas (precisa ser 0)** | **1** |" in md
    assert "| abstenção correta | 0.50 (1/2) |" in md
    assert "| recuperação (fonte esperada devolvida pelas ferramentas) | 1.00 (1/1) |" in md
    assert "**rt-002**" in md
    # pergunta com erro do LLM fica fora das métricas
    erro = ResultadoLLM("rt-031", "?", False, erro="limite de uso")
    md2 = relatorio([ok, erro], "m", datetime(2026, 11, 30))
    assert "| abstenção correta | 1.00 (1/1) |" in md2
    assert "não avaliadas (erro do LLM) | 1: rt-031" in md2
