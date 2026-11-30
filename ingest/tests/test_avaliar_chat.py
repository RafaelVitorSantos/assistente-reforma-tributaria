"""Eval do LLM: detecção de abstenção e relatório (sem chamar o LLM)."""

from datetime import datetime

from chatrt_ingest.avaliar_chat import ResultadoLLM, absteve, relatorio


def test_absteve() -> None:
    assert absteve("O RICMS de Santa Catarina não está na base. Consulte a SEF/SC.")
    assert absteve("Essa obrigação acessória fica fora da base consultada.")
    assert absteve("Não encontrei na base nada sobre o ISS de São Paulo.")
    assert not absteve("A CBS é de 0,9% em 2026 [[fonte:1]].")


def test_relatorio_marca_alucinacao_e_metricas() -> None:
    ok = ResultadoLLM("rt-001", "CBS?", False, esperados=[1], recuperados=[1, 2], citados=[1])
    ok.sustenta = 2
    ruim = ResultadoLLM("rt-002", "RICMS?", True, citacoes_invalidas=1, absteve=False)
    md = relatorio([ok, ruim], "modelo-x", datetime(2026, 11, 30, 12, 0))
    assert "| **citações alucinadas (precisa ser 0)** | **1** |" in md
    assert "| abstenção correta | 0.50 (1/2) |" in md
    assert "| recuperação (fonte esperada devolvida pelas ferramentas) | 1.00 (1/1) |" in md
    assert "**rt-002**" in md
