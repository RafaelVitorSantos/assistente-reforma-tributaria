from chatrt_ingest.validar_ingestao import Relatorio


def test_relatorio_conta_falhas_e_resume() -> None:
    r = Relatorio()
    r.ok(True, "leis conferidas")
    assert r.falhas == [] and r.texto().endswith("TUDO CONFERIDO")
    r.ok(False, "NT 2026.099: portal v1.00 x banco vNone")
    assert r.falhas == ["NT 2026.099: portal v1.00 x banco vNone"]
    assert "FALHA NT 2026.099" in r.texto() and r.texto().endswith("1 FALHA(S)")
