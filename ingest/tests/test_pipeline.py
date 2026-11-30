"""Pipeline no banco real: versionamento, normas alteradoras, log e embeddings."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import Engine, text

from chatrt_ingest.embutir import embutir_pendentes, semear_cache, texto_para_embedding
from chatrt_ingest.fontes.catalogo import CATALOGO, FonteLei
from chatrt_ingest.pipeline import ErroIngestao, ingerir_lei

pytestmark = pytest.mark.integracao
FIXTURES = Path(__file__).parent / "fixtures"
LC214 = CATALOGO["lc214"]  # usa o YAML real de vigência (vigencia/dados/lc214.yaml)


def _baixar_fake(url: str) -> bytes | None:
    if url.lower().endswith("lcp227.htm"):
        return (FIXTURES / "lc227_cabecalho.html").read_bytes()
    return None


def _ingerir(engine: Engine, **kw: object) -> object:
    return ingerir_lei(
        engine,
        LC214,
        (FIXTURES / "lc214_recorte.html").read_bytes(),
        baixar_fn=_baixar_fake,
        hoje=date(2026, 11, 28),
        **kw,
    )  # type: ignore[arg-type]


def test_ingestao_completa(banco_limpo: Engine) -> None:
    r = _ingerir(banco_limpo)
    assert r.status == "sucesso" and r.trechos > 90  # type: ignore[attr-defined]
    with banco_limpo.connect() as c:
        doc = c.execute(
            text("SELECT * FROM documento_fonte WHERE identificador = 'LC 214/2025'")
        ).one()
        assert (doc.status, doc.versao, doc.data_publicacao) == (
            "ativo",
            "planalto-2026-11-28",
            date(2025, 1, 16),
        )
        alt = c.execute(
            text("SELECT * FROM documento_fonte WHERE identificador = 'LC 227/2026'")
        ).one()
        assert alt.somente_metadados and alt.hash_conteudo is None
        assert alt.data_publicacao == date(2026, 1, 14)
        assert alt.url_oficial.lower().endswith("lcp227.htm")

        linhas = c.execute(
            text("""
            SELECT vigencia_inicio, vigencia_fim, alterado_por_id, metadados->>'redacao' AS redacao
            FROM trecho WHERE chave_dispositivo = 'art4.par4' ORDER BY vigencia_inicio""")
        ).all()
        assert [(x.vigencia_inicio, x.vigencia_fim, x.redacao) for x in linhas] == [
            (date(2026, 1, 1), date(2026, 1, 14), "anterior"),
            (date(2026, 1, 14), None, "atual"),
        ]
        assert linhas[1].alterado_por_id == alt.id

        # o filtro de vigência do RAG: em 10/01/2026 vale a redação original; em 01/02/2026, a nova
        def vigente(dia: str) -> str:
            return c.execute(
                text("""SELECT metadados->>'redacao' FROM trecho
                WHERE chave_dispositivo = 'art4.par4' AND vigencia @> CAST(:d AS date)"""),
                {"d": dia},
            ).scalar_one()

        assert vigente("2026-01-10") == "anterior"
        assert vigente("2026-02-01") == "atual"

        log = c.execute(text("SELECT * FROM ingestao_log")).one()
        assert log.status == "sucesso" and log.documento_id == doc.id
        assert log.detalhes["normas_alteradoras"] == ["LC 227/2026"]


def test_reingestao_igual_e_sem_novidade_e_mudar_yaml_cria_versao(
    banco_limpo: Engine, tmp_path: Path
) -> None:
    primeira = _ingerir(banco_limpo)
    segunda = _ingerir(banco_limpo)
    assert segunda.status == "sem_novidade"  # type: ignore[attr-defined]
    assert segunda.documento_id == primeira.documento_id  # type: ignore[attr-defined]
    # especialista valida/corrige uma data no YAML => nova versão, mesmo com o texto igual
    yaml_editado = tmp_path / "lc214.yaml"
    yaml_editado.write_text(
        LC214.arquivo_vigencia.read_text(encoding="utf-8").replace(
            "validado: false", "validado: true", 1
        ),
        encoding="utf-8",
    )
    terceira = ingerir_lei(
        banco_limpo,
        replace(LC214, vigencia=yaml_editado),
        (FIXTURES / "lc214_recorte.html").read_bytes(),
        baixar_fn=_baixar_fake,
        hoje=date(2026, 11, 28),
    )
    with banco_limpo.connect() as c:
        docs = c.execute(
            text("""SELECT id, versao, status FROM documento_fonte
            WHERE identificador = 'LC 214/2025' ORDER BY id""")
        ).all()
        assert [(d.versao, d.status) for d in docs] == [
            ("planalto-2026-11-28", "substituido"),
            ("planalto-2026-11-28.2", "ativo"),
        ]
        assert docs[1].id == terceira.documento_id  # type: ignore[attr-defined]
        assert (
            c.execute(
                text("SELECT count(*) FROM documento_fonte WHERE identificador = 'LC 227/2026'")
            ).scalar()
            == 1
        )
        assert [s for (s,) in c.execute(text("SELECT status FROM ingestao_log ORDER BY id"))] == [
            "sucesso",
            "sem_novidade",
            "sucesso",
        ]


def test_falha_fica_registrada_no_log(banco_limpo: Engine) -> None:
    fonte = FonteLei("vazia", "LC 999/2026", "lc", "https://www.planalto.gov.br/x.htm", "art1")
    with pytest.raises(ErroIngestao, match="nenhum trecho"):
        ingerir_lei(
            banco_limpo,
            fonte,
            (FIXTURES / "lc227_cabecalho.html").read_bytes(),
            baixar_fn=_baixar_fake,
        )
    with banco_limpo.connect() as c:
        log = c.execute(text("SELECT status, mensagem FROM ingestao_log")).one()
        assert log.status == "falha" and "nenhum trecho" in log.mensagem
        assert c.execute(text("SELECT count(*) FROM documento_fonte")).scalar() == 0  # rollback


class ProviderFalso:
    identificador = "teste/fake@1024"
    dimensao = 1024

    def __init__(self) -> None:
        self.textos: list[str] = []

    def embutir_documentos(self, textos: Sequence[str]) -> list[list[float]]:
        self.textos += textos
        return [[0.001 * (i % 7)] * 1024 for i, _ in enumerate(textos)]

    def embutir_consulta(self, texto: str) -> list[float]:
        return [0.0] * 1024


def test_embutir_e_retomavel(banco_limpo: Engine) -> None:
    r = _ingerir(banco_limpo)
    p = ProviderFalso()
    feito = embutir_pendentes(banco_limpo, p, lote=40)
    assert feito.trechos == r.trechos  # type: ignore[attr-defined]
    assert embutir_pendentes(banco_limpo, p, lote=40).trechos == 0  # nada pendente
    assert any(t.startswith("LC 214/2025 › art. 346\n") for t in p.textos)
    with banco_limpo.connect() as c:
        assert c.execute(text("SELECT count(*) FROM trecho WHERE embedding IS NULL")).scalar() == 0
        assert (
            c.execute(text("SELECT DISTINCT embedding_modelo FROM trecho")).scalar_one()
            == "teste/fake@1024"
        )


def test_texto_para_embedding_marca_redacao_anterior() -> None:
    t = texto_para_embedding(
        "LC 214/2025", "art. 4º > § 4º", "Art. 4º O IBS…", "§ 4º …", "anterior"
    )
    assert t.splitlines() == [
        "LC 214/2025 › art. 4º > § 4º",
        "Art. 4º O IBS…",
        "§ 4º …",
        "[redação anterior, não mais vigente]",
    ]


def test_embutir_ignora_versoes_substituidas(banco_limpo: Engine, tmp_path: Path) -> None:
    _ingerir(banco_limpo)
    yaml_editado = tmp_path / "lc214.yaml"
    yaml_editado.write_text(
        LC214.arquivo_vigencia.read_text(encoding="utf-8").replace(
            "validado: false", "validado: true", 1
        ),
        encoding="utf-8",
    )
    nova = ingerir_lei(
        banco_limpo,
        replace(LC214, vigencia=yaml_editado),
        (FIXTURES / "lc214_recorte.html").read_bytes(),
        baixar_fn=_baixar_fake,
    )
    assert embutir_pendentes(banco_limpo, ProviderFalso(), lote=500).trechos == nova.trechos
    with banco_limpo.connect() as c:
        pendentes_antigos = c.execute(
            text("""SELECT count(*) FROM trecho t JOIN documento_fonte d
            ON d.id = t.documento_id WHERE d.status = 'substituido' AND t.embedding IS NULL""")
        ).scalar()
        assert pendentes_antigos > 0  # a versão antiga ficou sem vetor, de propósito


def _trechos_embutidos(engine: Engine) -> dict[str, list[float]]:
    with engine.connect() as c:
        return {
            r.chave: r.v
            for r in c.execute(
                text("SELECT chave_dispositivo AS chave, embedding::text AS v FROM trecho")
            )
        }


def test_cache_reaproveita_texto_identico_e_sobrevive_a_reingestao(banco_limpo: Engine) -> None:
    r = _ingerir(banco_limpo)
    p = ProviderFalso()
    primeiro = embutir_pendentes(banco_limpo, p, lote=40)
    # um cálculo por texto distinto, nunca dois para o mesmo texto embutido
    assert primeiro.calculados == len(set(p.textos)) == len(p.textos) <= r.trechos  # type: ignore[attr-defined]
    antes = _trechos_embutidos(banco_limpo)
    # reingestão do zero: os trechos somem, o cache fica
    with banco_limpo.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))
    _ingerir(banco_limpo)
    p2 = ProviderFalso()
    segundo = embutir_pendentes(banco_limpo, p2, lote=40)
    assert p2.textos == [] and segundo.calculados == 0
    assert segundo.reaproveitados == segundo.trechos == primeiro.trechos
    assert _trechos_embutidos(banco_limpo) == antes


def test_cache_distingue_contexto_e_modelo(banco_limpo: Engine) -> None:
    _ingerir(banco_limpo)
    embutir_pendentes(banco_limpo, ProviderFalso(), lote=500)
    with banco_limpo.begin() as c:
        # mesmo texto, contexto diferente: hash diferente, recalcula
        c.execute(
            text("""UPDATE trecho SET contexto = coalesce(contexto, '') || ' (alterado)',
                    embedding = NULL, embedding_modelo = NULL
                    WHERE id = (SELECT min(id) FROM trecho)""")
        )
    p = ProviderFalso()
    assert embutir_pendentes(banco_limpo, p, lote=500).calculados == 1
    assert "(alterado)" in p.textos[0]

    class OutroModelo(ProviderFalso):
        identificador = "teste/outro@1024"

    outro = OutroModelo()
    res = embutir_pendentes(banco_limpo, outro, lote=500)
    assert res.reaproveitados == 0 and res.calculados == len(outro.textos) > 0


def test_semear_cache_a_partir_dos_trechos(banco_limpo: Engine) -> None:
    _ingerir(banco_limpo)
    embutir_pendentes(banco_limpo, ProviderFalso(), lote=500)
    with banco_limpo.begin() as c:
        c.execute(text("TRUNCATE embedding_cache"))
    assert semear_cache(banco_limpo, ProviderFalso.identificador) > 0
    with banco_limpo.begin() as c:
        c.execute(text("UPDATE trecho SET embedding = NULL, embedding_modelo = NULL"))
    p = ProviderFalso()
    assert embutir_pendentes(banco_limpo, p, lote=500).calculados == 0 and p.textos == []
