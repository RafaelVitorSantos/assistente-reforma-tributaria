"""Testes do schema: o que o banco garante sozinho (vigência, FTS, constraints)."""

from collections.abc import Iterator

import pytest
from alembic import command
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import IntegrityError

from tests.conftest import alembic_config

pytestmark = pytest.mark.integracao

HASH = "a" * 64


@pytest.fixture
def conn(banco_migrado: Engine) -> Iterator[Connection]:
    """Cada teste roda numa transação desfeita no final."""
    with banco_migrado.connect() as c:
        tx = c.begin()
        yield c
        tx.rollback()


def _documento(conn: Connection, identificador: str = "LC 214/2025", versao: str = "v1") -> int:
    return int(
        conn.execute(
            text("""
            INSERT INTO documento_fonte (tipo, identificador, versao, orgao, url_oficial,
                                         hash_conteudo)
            VALUES ('lc', :i, :v, 'Presidência da República', 'https://www.planalto.gov.br', :h)
            RETURNING id
            """),
            {"i": identificador, "v": versao, "h": HASH},
        ).scalar_one()
    )


def _trecho(conn: Connection, doc: int, chave: str, texto: str, ini: str, fim: str | None) -> int:
    return int(
        conn.execute(
            text("""
            INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico, tipo_trecho,
                                ordem, texto, vigencia_inicio, vigencia_fim)
            VALUES (:d, :c, :c, 'inciso', 1, :t, :ini, :fim)
            RETURNING id
            """),
            {"d": doc, "c": chave, "t": texto, "ini": ini, "fim": fim},
        ).scalar_one()
    )


def test_tabelas_criadas(conn: Connection) -> None:
    tabelas = set(
        conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")).scalars()
    )
    assert {
        "documento_fonte",
        "trecho",
        "regra_validacao",
        "conversa",
        "mensagem",
        "recuperacao",
        "citacao",
        "ingestao_log",
        "regra_vigencia",
        "obrigatoriedade_emissao",
        "nt_diferenca",
        "nt_campo",
        "tabela_codigo",
        "embedding_cache",
        "aviso_efeito",
        "analise_xml",
        "coleta_pedido",
    } <= tabelas


def test_filtro_de_vigencia_semiaberto(conn: Connection) -> None:
    doc = _documento(conn)
    antigo = _trecho(conn, doc, "art1", "texto antigo", "2026-01-01", "2027-01-01")
    novo = _trecho(conn, doc, "art1", "texto novo", "2027-01-01", None)

    def vigente(data: str) -> list[int]:
        return list(
            conn.execute(
                text("SELECT id FROM trecho WHERE vigencia @> CAST(:d AS date)"), {"d": data}
            ).scalars()
        )

    assert vigente("2026-12-31") == [antigo]
    assert vigente("2027-01-01") == [novo]  # fim é exclusivo: sem dupla vigência na virada
    assert vigente("2025-06-01") == []


def test_dispositivo_nao_tem_vigencias_sobrepostas(conn: Connection) -> None:
    doc = _documento(conn)
    _trecho(conn, doc, "art1", "a", "2026-01-01", "2027-01-01")
    with pytest.raises(IntegrityError):
        _trecho(conn, doc, "art1", "b", "2026-06-01", None)


def test_fts_ignora_acento_e_flexao(conn: Connection) -> None:
    doc = _documento(conn)
    tid = _trecho(
        conn, doc, "art343", "Alíquotas de teste da CBS de 0,9% em 2026", "2026-01-01", None
    )
    achou = (
        conn.execute(
            text(
                "SELECT id FROM trecho WHERE tsv @@ websearch_to_tsquery('pt_unaccent', 'aliquota')"
            )
        )
        .scalars()
        .all()
    )
    assert tid in achou


def test_fts_separa_ibs_cbs_e_acha_codigo_exato(conn: Connection) -> None:
    doc = _documento(conn)
    tid = _trecho(
        conn,
        doc,
        "regra:VC02-50",
        "Rejeição VC02-50: IBS/CBS com cClassTrib inválido",
        "2026-01-01",
        None,
    )
    for consulta in ("CBS", "cClassTrib", "VC02-50"):
        achou = (
            conn.execute(
                text(
                    "SELECT id FROM trecho "
                    "WHERE tsv_simples @@ phraseto_tsquery('pt_simples', replace(:q, '/', ' '))"
                ),
                {"q": consulta},
            )
            .scalars()
            .all()
        )
        assert tid in achou, consulta


def test_citacao_valida_exige_trecho(conn: Connection) -> None:
    conversa = conn.execute(text("INSERT INTO conversa DEFAULT VALUES RETURNING id")).scalar_one()
    msg = conn.execute(
        text(
            "INSERT INTO mensagem (conversa_id, papel, conteudo, data_referencia) "
            "VALUES (:c, 'assistant', 'x', '2026-11-28') RETURNING id"
        ),
        {"c": conversa},
    ).scalar_one()
    conn.execute(
        text("INSERT INTO citacao (mensagem_id, marcador, valida) VALUES (:m, '999', false)"),
        {"m": msg},
    )
    with pytest.raises(IntegrityError):
        conn.execute(
            text("INSERT INTO citacao (mensagem_id, marcador, valida) VALUES (:m, '998', true)"),
            {"m": msg},
        )


def test_semantica_de_vigencia_documentada_no_schema(conn: Connection) -> None:
    comentario = conn.execute(
        text(
            "SELECT col_description('trecho'::regclass, attnum) FROM pg_attribute "
            "WHERE attrelid = 'trecho'::regclass AND attname = 'vigencia_inicio'"
        )
    ).scalar_one()
    assert "PRODUÇÃO DE EFEITOS" in comentario


def test_downgrade_e_upgrade_sao_reversiveis(banco_migrado: Engine, banco_url: str) -> None:
    cfg = alembic_config(banco_url)
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_regra_sem_inicio_nao_parece_vigente(conn: Connection) -> None:
    """'Implementação futura' (início NULL) gera intervalo VAZIO, não ilimitado à esquerda."""
    doc = _documento(conn, "NT 2025.002", "1.53")
    rid = conn.execute(
        text("""INSERT INTO regra_validacao (nt_id, codigo, descricao, vigencia_inicio)
                VALUES (:d, 'UB12-10', 'Grupo IBSCBS', NULL) RETURNING id"""),
        {"d": doc},
    ).scalar_one()
    conn.execute(
        text("""INSERT INTO regra_vigencia (regra_validacao_id, crt, modelo, situacao, fonte)
                VALUES (:r, 3, 55, 'implementacao_futura', 'observacao')"""),
        {"r": rid},
    )
    for tabela in ("regra_validacao", "regra_vigencia"):
        vigente = conn.execute(
            text(f"SELECT count(*) FROM {tabela} WHERE vigencia @> DATE '2020-01-01'")
        ).scalar()
        assert vigente == 0, tabela
    with pytest.raises(IntegrityError):  # definida exige data (e data exige precisão)
        conn.execute(
            text("""INSERT INTO regra_vigencia (regra_validacao_id, crt, modelo, situacao, fonte)
                    VALUES (:r, 1, 55, 'definida', 'padrao')"""),
            {"r": rid},
        )


def test_sem_efeitos_nao_tem_data(conn: Connection) -> None:
    """Regra removida antes de produzir efeitos: situação própria, sem datas (ADR 0010, item 9)."""
    doc = _documento(conn, "NT 2025.002", "1.10")
    rid = conn.execute(
        text("""INSERT INTO regra_validacao (nt_id, codigo, descricao) VALUES (:d, 'UB13-50', 'x')
                RETURNING id"""),
        {"d": doc},
    ).scalar_one()
    conn.execute(
        text("""INSERT INTO regra_vigencia (regra_validacao_id, crt, modelo, situacao, fonte, nota)
                VALUES (:r, 3, 55, 'sem_efeitos', 'cronograma', 'produção prevista 2026-01-01')"""),
        {"r": rid},
    )
    with pytest.raises(IntegrityError):
        conn.execute(
            text("""INSERT INTO regra_vigencia (regra_validacao_id, crt, modelo, situacao, fonte,
                    vigencia_inicio, precisao)
                    VALUES (:r, 3, 65, 'sem_efeitos', 'x', DATE '2026-01-01', 'dia')"""),
            {"r": rid},
        )
