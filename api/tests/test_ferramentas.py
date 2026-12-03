"""Ferramentas do Claude: schemas estritos, execução na base e coleta dos trechos recuperados."""

import asyncio
import json
from collections.abc import Iterator
from datetime import date
from typing import Any

import jsonschema
import pytest
from sqlalchemy import Engine, text

from app.config import Settings
from app.db import criar_engine, criar_sessionmaker
from app.ferramentas import ContextoFerramentas, criar_ferramentas
from app.ferramentas.ferramentas import SCHEMAS
from app.llm.base import executar_ferramenta
from tests.test_busca import EmbeddingFalso

H1, H2, H3 = "d" * 64, "e" * 64, "f" * 64


def test_schemas_sao_validos_e_estritos() -> None:
    for nome, schema in SCHEMAS.items():
        jsonschema.Draft202012Validator.check_schema(schema)
        assert schema["additionalProperties"] is False, nome


@pytest.fixture
def base(banco_migrado: Engine) -> Iterator[Engine]:
    emb = EmbeddingFalso()
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))
        lei = c.execute(
            text("""INSERT INTO documento_fonte (tipo, identificador, versao, orgao, url_oficial,
                hash_conteudo) VALUES ('lc', 'LC TESTE', 'v1', 'PR', 'https://x', :h)
                RETURNING id"""),
            {"h": H1},
        ).scalar_one()
        for chave, texto_ in [
            ("art346", "Art. 346. Em 2026 a CBS será cobrada à alíquota de 0,9%."),
            ("art26", "Art. 26. Não são contribuintes do IBS e da CBS:"),
            ("art26.inc1", "I - condomínio edilício;"),
        ]:
            c.execute(
                text("""INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico,
                    tipo_trecho, ordem, texto, vigencia_inicio, embedding, embedding_modelo)
                    VALUES (:d, :c, :c, 'artigo', 1, :t, '2026-01-01', CAST(:e AS vector), :m)"""),
                {
                    "d": lei,
                    "c": chave,
                    "t": texto_,
                    "e": str(emb._v(texto_)),
                    "m": emb.identificador,
                },
            )
        ato = c.execute(
            text("""INSERT INTO documento_fonte (tipo, identificador, versao, orgao, url_oficial,
                hash_conteudo) VALUES ('ato', 'AC TESTE', 'v1', 'RFB', 'https://x', :h)
                RETURNING id"""),
            {"h": H2},
        ).scalar_one()
        t_par1 = c.execute(
            text("""INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico,
                tipo_trecho, ordem, texto, vigencia_inicio) VALUES (:d, 'art1.par1', '§ 1º',
                'paragrafo', 1, '§ 1º Simples: 1º de março de 2027.', '2026-11-13')
                RETURNING id"""),
            {"d": ato},
        ).scalar_one()
        t_par2 = c.execute(
            text("""INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico,
                tipo_trecho, ordem, texto, vigencia_inicio) VALUES (:d, 'art1.par2', '§ 2º',
                'paragrafo', 2, '§ 2º Monofásica: 1º de janeiro de 2027.', '2026-07-31')
                RETURNING id"""),
            {"d": ato},
        ).scalar_one()
        c.execute(
            text("""INSERT INTO obrigatoriedade_emissao (documento_id, trecho_id, modelo, crt,
                condicao, situacao, vigencia_inicio, precisao, metadados) VALUES
                (:d, :t, 55, 1, 'geral', 'definida', '2027-03-01', 'dia', '{}'),
                (:d, :t, 55, 1, 'monofasica', 'incerta', NULL, NULL, CAST(:m AS jsonb))"""),
            {
                "d": ato,
                "t": t_par1,
                "m": json.dumps(
                    {
                        "candidatas": [
                            {"dispositivo": "§ 1º", "trecho_id": t_par1, "inicio": "2027-03-01"},
                            {"dispositivo": "§ 2º", "trecho_id": t_par2, "inicio": "2027-01-01"},
                        ],
                        "mais_cedo": "2027-01-01",
                    }
                ),
            },
        )
        tab = c.execute(
            text("""INSERT INTO documento_fonte (tipo, identificador, versao, orgao, url_oficial,
                hash_conteudo) VALUES ('tabela', 'IT TESTE', '1.71', 'ENCAT', 'https://x', :h)
                RETURNING id"""),
            {"h": H3},
        ).scalar_one()
        t_tab = c.execute(
            text("""INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico,
                tipo_trecho, ordem, texto, vigencia_inicio) VALUES (:d, 'cclasstrib:000001',
                'cClassTrib 000001', 'tabela_linha', 1, 'cClassTrib 000001 — tributação integral.',
                '2025-05-05') RETURNING id"""),
            {"d": tab},
        ).scalar_one()
        c.execute(
            text("""INSERT INTO tabela_codigo (documento_id, trecho_id, tabela, codigo, descricao,
                vigencia_inicio) VALUES (:d, :t, 'cclasstrib', '000001', 'tributação integral',
                '2025-05-05')"""),
            {"d": tab, "t": t_tab},
        )
    yield banco_migrado
    with banco_migrado.begin() as c:
        c.execute(text("TRUNCATE trecho, documento_fonte RESTART IDENTITY CASCADE"))


def _rodar(base: Engine, chamadas: list[tuple[str, dict[str, Any]]]) -> tuple[list[Any], set[int]]:
    async def rodar() -> tuple[list[Any], set[int]]:
        eng = criar_engine(base.url.render_as_string(hide_password=False))
        ctx = ContextoFerramentas(
            criar_sessionmaker(eng), EmbeddingFalso(), Settings(), date(2026, 11, 28)
        )
        ferramentas = {f.nome: f for f in criar_ferramentas(ctx)}
        saidas = []
        try:
            for nome, entrada in chamadas:
                texto_, erro = await executar_ferramenta(ferramentas[nome], entrada)
                saidas.append((json.loads(texto_), erro))
        finally:
            await eng.dispose()
        return saidas, ctx.recuperados

    return asyncio.run(rodar())


@pytest.mark.integracao
def test_ferramentas_na_base(base: Engine) -> None:
    saidas, recuperados = _rodar(
        base,
        [
            ("buscar_legislacao", {"consulta": "alíquota de teste da CBS"}),
            ("obter_dispositivo", {"identificador": "LC TESTE", "artigo_ou_regra": "art. 26"}),
            ("historico_versoes", {"identificador": "LC TESTE", "artigo_ou_regra": "art. 346"}),
            ("consultar_obrigatoriedade", {"modelo": 55, "crt": 1, "condicao": "monofasica"}),
            ("consultar_tabela", {"tabela": "cclasstrib", "codigo": "000001"}),
            ("analisar_xml", {"arquivo_id": "x"}),
        ],
    )
    (busca, e1), (disp, e2), (hist, e3), (obrig, e4), (tab, e5), (xml, _e6) = saidas
    assert not any([e1, e2, e3, e4, e5])
    assert busca["trechos"][0]["dispositivo"] == "art346"
    assert [t["dispositivo"] for t in disp["trechos"]] == ["art26", "art26.inc1"]
    # lei: as "versões" são coletas internas e não vão para o modelo; a história são as redações
    assert "versoes" not in hist and hist["dispositivo"]["redacoes"]
    assert "versao" not in hist["dispositivo"]["redacoes"][0]
    linha = obrig["linhas"][0]
    assert linha["situacao"] == "incerta" and linha["mais_cedo"] == "2027-01-01"
    assert tab["linhas"][0]["codigo"] == "000001"
    assert xml["erro"] == "entrada inválida"  # id de análise precisa ser um UUID
    # todos os IDs devolvidos (inclusive as candidatas da obrigatoriedade incerta) são citáveis
    ids = {t["id"] for t in busca["trechos"]} | {t["id"] for t in disp["trechos"]}
    ids |= {c["trecho_id"] for c in linha["candidatas"]} | {tab["linhas"][0]["id"]}
    assert ids <= recuperados


@pytest.mark.integracao
def test_entrada_invalida_vira_erro(base: Engine) -> None:
    saidas, recuperados = _rodar(
        base,
        [
            ("consultar_obrigatoriedade", {"modelo": 57, "crt": 1}),
            ("buscar_legislacao", {"consulta": "x", "extra": 1}),
            (
                "obter_dispositivo",
                {"identificador": "LC TESTE", "artigo_ou_regra": "qualquer coisa"},
            ),
        ],
    )
    assert saidas[0][1] and saidas[0][0]["erro"] == "entrada inválida"
    assert saidas[1][1]
    assert saidas[2][0]["erro"] == "dispositivo não reconhecido"
    assert recuperados == set()


def test_chaves_superiores() -> None:
    from app.ferramentas.ferramentas import chaves_superiores

    assert chaves_superiores("art343.parunico.inc2") == ["art343", "art343.parunico"]
    assert chaves_superiores("art346") == []
    # texto citado pela emenda: a hierarquia começa no dispositivo citado
    assert chaves_superiores("art2.cit.art125.par4") == ["art2.cit.art125"]


@pytest.mark.integracao
def test_inciso_traz_caput_citavel_com_id_proprio(base: Engine) -> None:
    saidas, recuperados = _rodar(
        base, [("obter_dispositivo", {"identificador": "LC TESTE", "artigo_ou_regra": "art. 26 I"})]
    )
    ((disp, erro),) = saidas
    assert not erro
    inciso = disp["trechos"][0]
    assert inciso["dispositivo"] == "art26.inc1" and "contexto" not in inciso
    caput = disp["dispositivos_superiores"][0]
    assert caput["texto"].startswith("Art. 26.") and inciso["superiores"] == [caput["id"]]
    assert {inciso["id"], caput["id"]} <= recuperados  # o caput pode ser citado
