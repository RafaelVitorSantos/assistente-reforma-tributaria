"""Avisos do Portal DF-e: parser, ingestão citável e efeito na vigência (camada mais alta)."""

from datetime import date

import pytest
from sqlalchemy import Connection, Engine, text

from chatrt_ingest.avisos.parser import parse_avisos
from chatrt_ingest.avisos.pipeline import (
    Efeito,
    aplicar_avisos,
    ingerir_avisos,
    versao_em_que_a_data_surgiu,
    versao_na_fonte,
)

CORPO_CP1252 = (
    "écnicas terão suas datas de implantação em produção postergadas de 16-nov PARA 14-DEZ:"
).encode("cp1252")
# página real reduzida: título em entidades HTML, corpo em Windows-1252 (como o portal serve)
PAGINA = (
    b"""<html><head><meta charset="utf-8"></head><body><section>
<article class="conteudo-lista__item clearfix"><header>
<ul class="lista-categoria"><li><a class="label" href="#">Comit&#234; Gestor do IBS e Receita
Federal do Brasil</a></li></ul>
<time class="conteudo-lista__item__datahora" datetime="12/11/2026">12/11/2026</time>
<h2 class="conteudo-lista__item__titulo"><a id="#3022" href="#">AVISO: Altera&#231;&#227;o em
datas de implanta&#231;&#227;o de Notas T&#233;cnicas</a></h2></header>
<p><p><span>Informamos que as seguintes Notas T"""
    + CORPO_CP1252
    + b"""</span></p><p><span>- NFe NT_2026.008_v1.01_RTC_ValorLiquidoProduto</span></p>
<p><span><br></span></p></p></article>
<article class="conteudo-lista__item clearfix"><header>
<ul class="lista-categoria"><li><a class="label" href="#">SEFAZ Virtual RS</a></li></ul>
<time datetime="22/05/2019">22/05/2019</time>
<h2><a id="#1500" href="#">Manuten\xe7\xe3o programada</a></h2></header>
<p>Ambiente indispon\xedvel.</p></article>
</section></body></html>"""
)


def test_parser_le_avisos_com_corpo_em_cp1252() -> None:
    a, b = parse_avisos(PAGINA)
    assert (a.id, a.data, b.id, b.data) == ("3022", date(2026, 11, 12), "1500", date(2019, 5, 22))
    assert a.autor == "Comitê Gestor do IBS e Receita Federal do Brasil"
    assert a.titulo == "AVISO: Alteração em datas de implantação de Notas Técnicas"
    assert a.texto.splitlines() == [
        a.titulo,
        "Informamos que as seguintes Notas Técnicas terão suas datas de implantação em produção "
        "postergadas de 16-nov PARA 14-DEZ:",
        "- NFe NT_2026.008_v1.01_RTC_ValorLiquidoProduto",
    ]
    assert a.url == "https://dfe-portal.svrs.rs.gov.br/Nfe/Avisos/3022"
    assert b.texto.endswith("Ambiente indisponível.")


def test_versao_de_origem() -> None:
    assert versao_na_fonte("histórico de versões v1.01, linha 'x'") == "1.01"
    assert versao_na_fonte("derivada: linha da v1.10a ('y')") == "1.10a"
    assert versao_na_fonte("observacao") is None
    d1, d2 = date(2026, 8, 3), date(2026, 11, 3)
    # observação herdada sem mudança desde a v1.40: não é da v1.50
    seq = [("1.40", "definida", d1), ("1.50", "definida", d1), ("1.51", "definida", d2)]
    assert versao_em_que_a_data_surgiu(seq, "1.50") == "1.40"
    # a data mudou na v1.51: é da v1.51
    assert versao_em_que_a_data_surgiu(seq, "1.51") == "1.51"


def _nt(c: Connection, ident: str, versao: str, status: str, h: str) -> int:
    return int(
        c.execute(
            text("""INSERT INTO documento_fonte (tipo, identificador, versao, orgao, url_oficial,
                hash_conteudo, status, data_publicacao, vigencia_inicio, escopo)
                VALUES ('nt', :i, :v, 'ENCAT', 'https://x', :h, :s, '2026-10-01', '2026-11-16',
                'nfe') RETURNING id"""),
            {"i": ident, "v": versao, "h": h * 64, "s": status},
        ).scalar_one()
    )


def _regra(
    c: Connection, nt: int, codigo: str, linhas: list[tuple[int, str, str | None, str, str | None]]
) -> int:
    t = c.execute(
        text("""INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico,
            tipo_trecho, ordem, texto, vigencia_inicio)
            VALUES (:d, :c, :c, 'regra_validacao', 1, :c, '2026-10-01') RETURNING id"""),
        {"d": nt, "c": f"regra:{codigo}"},
    ).scalar_one()
    r = int(
        c.execute(
            text("""INSERT INTO regra_validacao (nt_id, trecho_id, codigo, descricao)
                VALUES (:n, :t, :c, 'x') RETURNING id"""),
            {"n": nt, "t": t, "c": codigo},
        ).scalar_one()
    )
    for crt, situacao, inicio, fonte, nota in linhas:
        c.execute(
            text("""INSERT INTO regra_vigencia (regra_validacao_id, crt, modelo, situacao,
                vigencia_inicio, precisao, fonte, nota)
                VALUES (:r, :crt, 55, :s, CAST(:i AS date),
                        CASE WHEN CAST(:i AS date) IS NULL THEN NULL ELSE 'dia' END,
                        :f, :n)"""),
            {"r": r, "crt": crt, "s": situacao, "i": inicio, "f": fonte, "n": nota},
        )
    return r


@pytest.mark.integracao
def test_aviso_adia_producao_e_encerramento_por_precedencia(banco_limpo: Engine) -> None:
    with banco_limpo.begin() as c:
        nt8 = _nt(c, "NT 2026.008", "1.01", "ativo", "a")
        nt2 = _nt(c, "NT 2025.002", "1.53", "ativo", "b")
        _regra(
            c,
            nt8,
            "AA01-10",
            [
                (3, "definida", "2026-11-16", "histórico de versões v1.01, linha 'x'", None),
                (1, "definida", "2027-03-01", "observacao", None),  # já depois: não muda
                (2, "implementacao_futura", None, "observacao", None),
            ],
        )
        # mesma regra noutra NT, encerrada pela precedência na data antiga
        _regra(
            c,
            nt2,
            "AA01-10",
            [
                (
                    3,
                    "definida",
                    "2026-10-05",
                    "cronograma v1.51, linha 'y'",
                    "[precedência] prevalece NT 2026.008 v1.01 (trata a regra desde 2026-10-30) "
                    "a partir de 2026-11-16",
                ),
            ],
        )
        c.execute(
            text("""UPDATE regra_vigencia SET vigencia_fim = '2026-11-16'
                    WHERE nota LIKE '%prevalece%'""")
        )
    efeitos = {
        "3022": [Efeito("NT 2026.008", "1.01", "adia", date(2026, 11, 16), date(2026, 12, 14))]
    }
    r = ingerir_avisos(banco_limpo, parse_avisos(PAGINA), efeitos)
    assert r.novos == ["1500", "3022"]
    res = aplicar_avisos(banco_limpo)
    assert (res.linhas_regra, res.linhas_precedencia, res.documentos_nt) == (1, 1, 1)
    with banco_limpo.connect() as c:
        linhas = {
            (x.situacao, x.vigencia_inicio, x.vigencia_fim, x.nt)
            for x in c.execute(
                text("""SELECT rv.situacao, rv.vigencia_inicio, rv.vigencia_fim,
                        d.identificador AS nt FROM regra_vigencia rv
                        JOIN regra_validacao r ON r.id = rv.regra_validacao_id
                        JOIN documento_fonte d ON d.id = r.nt_id WHERE rv.crt = 3""")
            )
        }
        assert linhas == {
            ("definida", date(2026, 12, 14), None, "NT 2026.008"),
            ("definida", date(2026, 10, 5), date(2026, 12, 14), "NT 2025.002"),
        }
        fonte, nota, aviso = c.execute(
            text("""SELECT rv.fonte, rv.nota, ae.trecho_id FROM regra_vigencia rv
                    JOIN aviso_efeito ae ON ae.id = rv.aviso_efeito_id""")
        ).one()
        assert "aviso Portal DF-e 3022 (12/11/2026)" in fonte and "16/11/2026" in nota
        trecho = c.execute(
            text("SELECT texto, contexto, tipo_trecho FROM trecho WHERE id = :t"), {"t": aviso}
        ).one()
        assert trecho.tipo_trecho == "aviso" and "postergadas" in trecho.texto
        assert "NT 2026.008 v1.01: produção adiada de 16/11/2026 para 14/12/2026" in trecho.contexto
        doc = c.execute(
            text("SELECT vigencia_inicio FROM documento_fonte WHERE identificador = 'NT 2026.008'")
        ).scalar_one()
        assert doc == date(2026, 12, 14)
    # idempotente: rodar de novo não muda nada
    assert aplicar_avisos(banco_limpo).linhas_regra == 0
    assert ingerir_avisos(banco_limpo, parse_avisos(PAGINA), efeitos).existentes == 2
