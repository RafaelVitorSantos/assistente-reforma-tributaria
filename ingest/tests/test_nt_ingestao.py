"""Coletor do Portal NF-e, vigência das regras de NT por CRT × modelo e pipeline das versões."""

from datetime import date
from pathlib import Path

import pytest
from sqlalchemy import Engine, text

from chatrt_ingest.fontes.portal_nfe import chave_versao, interpretar_lista
from chatrt_ingest.nt.pipeline_nt import FonteNT, VersaoNT, diferencas, ingerir_nt
from chatrt_ingest.nt.vigencia_nt import (
    NOTA_ATE,
    NOTA_DERIVADA,
    XPATH_IBSCBS,
    calcular,
    grupo_ibscbs,
    grupo_ibscbs_heuristica,
)
from chatrt_ingest.parsers.nt_pdf import DataNT, LinhaCronograma, RegraNT

FIXTURES = Path(__file__).parent / "fixtures"


# ---- coletor ----


def test_lista_do_portal_descobre_todas_as_versoes() -> None:
    itens = interpretar_lista(
        (FIXTURES / "portal_nfe_lista_nts.html").read_bytes().decode("utf-8", "replace")
    )
    v = sorted((i for i in itens if i.numero == "2025.002"), key=lambda i: chave_versao(i.versao))
    assert len(v) == 16
    assert (v[0].versao, v[0].publicacao) == ("1.00", date(2025, 3, 28))
    assert (v[-1].versao, v[-1].publicacao, v[-1].vigente) == ("1.53", date(2026, 10, 30), True)
    assert not any(i.vigente for i in v[:-1])  # anteriores ficam em "Documentos não vigentes"
    assert chave_versao("1.9") < chave_versao("1.10")
    # token com espaço no HTML (ex.: v1.10) precisa ir percent-encoded
    v110 = next(i for i in v if i.versao == "1.10")
    assert " " not in v110.url and "%20" in v110.url


# ---- vigência das regras (sintético) ----


def _regra(codigo: str, texto: str = "Regra.", modelos: tuple[int, ...] = (55, 65)) -> RegraNT:
    return RegraNT(codigo, modelos, texto, "Obrig.", "999", "Rejeição: x", 1, 1)


def _linha(versao: str, desc: str, regras: list[str], prod: list[DataNT]) -> LinhaCronograma:
    return LinhaCronograma(versao, desc, regras, [], prod, [], 1)


D = lambda s, ate=False: DataNT(s, s, "dia", ate)  # noqa: E731
CRONO = [
    _linha("1.01", "Aplicação das Regras de Validação", [], []),  # data riscada (vazia)
    _linha(
        "1.30",
        "Entrada do schema, das Regras de Validação e dos Eventos, com exceções",
        [],
        [D("2025-11-10")],
    ),
    _linha(
        "1.30", "Entrada das seguintes Regras de Validação: B10a-10", ["B10a-10"], [D("2026-02-02")]
    ),
    _linha(
        "1.40",
        "Regras de validação alteradas: B10a-10, UB12-10",
        ["B10a-10", "UB12-10"],
        [D("2026-08-03")],
    ),
    _linha("1.52", "Correção na RV VC02-50", ["VC02-50"], [D("2026-11-16", ate=True)]),
]


def test_precedencia_observacao_linha_recente_e_derivada() -> None:
    regras = [
        _regra("UB12-10", "X. Observação 2: implementação futura para produção."),
        _regra("B10a-10"),
        _regra("S01-20"),
        _regra("VC02-50"),
    ]
    v = calcular(regras, CRONO)
    # (1) observação da regra vence o cronograma (a linha 1.40 é descartada, mas guardada)
    assert v["UB12-10"].producao_crt3.situacao == "implementacao_futura"
    assert v["UB12-10"].descartadas[0]["inicio"] == "2026-08-03"
    # (2) linha mais recente que cita a regra; a antiga (1.30) fica em descartadas
    assert v["B10a-10"].producao_crt3.inicio == "2026-08-03"
    assert [d["inicio"] for d in v["B10a-10"].descartadas] == ["2026-02-02"]
    # (4) não citada: derivada da linha de entrada da v1.30
    s01 = v["S01-20"].producao_crt3
    assert (s01.inicio, s01.nota) == ("2025-11-10", NOTA_DERIVADA)
    assert s01.fonte.startswith("derivada: cronograma v1.30, linha 'Entrada do schema")
    # "Até": prazo máximo
    assert v["VC02-50"].producao_crt3.nota == NOTA_ATE


XPATHS = {
    "UB13": XPATH_IBSCBS + "/CST",
    "B10a": "/NFe/infNFe/ide/dPrevEntrega",
    "UB112": "/NFe/infNFe/total/IBSCBSTot",
}


def test_crt_padroes_e_mei_sem_ibscbs() -> None:
    regras = [_regra("UB13-10", "Grupo IBSCBS..."), _regra("B10a-10")]
    sem_2026005 = calcular(regras, CRONO, xpaths=XPATHS)
    assert sem_2026005["UB13-10"].por_crt_modelo[(4, 55)].situacao == "implementacao_futura"
    com_2026005 = calcular(regras, CRONO, nt_mei_sem_ibscbs=True, xpaths=XPATHS)
    assert com_2026005["UB13-10"].por_crt_modelo[(4, 55)].situacao == "nao_aplicavel"
    assert "UB13" in (com_2026005["UB13-10"].por_crt_modelo[(4, 55)].nota or "")
    assert (
        com_2026005["B10a-10"].por_crt_modelo[(4, 55)].situacao == "implementacao_futura"
    )  # fora do grupo
    for crt in (1, 2):
        assert com_2026005["UB13-10"].por_crt_modelo[(crt, 65)].situacao == "implementacao_futura"
    assert com_2026005["UB13-10"].por_crt_modelo[(3, 65)].inicio == "2025-11-10"
    # sem leiaute, nada é presumido do grupo IBSCBS
    assert (
        calcular(regras, CRONO, nt_mei_sem_ibscbs=True)["UB13-10"].por_crt_modelo[(4, 55)].situacao
        == "implementacao_futura"
    )
    # NT específica do Simples (2026.005) define CRT 1 e 2 com a mesma data do 3
    simples = calcular([_regra("W1-10")], CRONO, crts_definidos_pela_nt=frozenset({1, 2, 3}))
    assert simples["W1-10"].por_crt_modelo[(1, 55)].inicio == "2025-11-10"


def test_grupo_ibscbs_vem_do_leiaute_e_nao_do_codigo() -> None:
    # UB112 >= UB12 e cita IBSCBS: a heurística antiga dizia "grupo IBSCBS"; o leiaute diz total
    r = _regra("UB112-10", "Total do IBSCBS ...")
    assert grupo_ibscbs_heuristica(r) is True
    assert grupo_ibscbs(r, XPATHS) is False
    assert grupo_ibscbs(_regra("UB13-10"), XPATHS) is True
    assert grupo_ibscbs(_regra("ZZ1-10"), XPATHS) is None  # campo fora do leiaute da NT


def test_observacao_por_crt_e_modelo_nao_aplicavel() -> None:
    texto = (
        "X. Observação 2: implementação em produção para NFe com data de emissão maior ou igual a "
        "03/08/2026 e emitente com CRT 3=Regime Normal. "
        "Observação 3: implementação em produção para "
        "emitente com CRT com 1=Simples Nacional, 2=Simples Nacional ou 4=MEI a partir 04/01/2027."
    )
    v = calcular([_regra("UB12-10", texto, modelos=(55,))], CRONO)["UB12-10"]
    assert v.por_crt_modelo[(3, 55)].inicio == "2026-08-03"
    assert v.por_crt_modelo[(2, 55)].inicio == "2027-01-04"  # CRT 2 citado explicitamente
    assert v.por_crt_modelo[(3, 65)].situacao == "nao_aplicavel"  # regra só do modelo 55


def test_somente_a_partir_de_ano_combina_pela_maior_data() -> None:
    v = calcular(
        [_regra("UB130-10", "X. Observação: Somente deverá ser informado a partir de 2027.")], CRONO
    )
    crt3 = v["UB130-10"].por_crt_modelo[(3, 55)]
    assert (crt3.inicio, crt3.precisao) == ("2027-01-01", "ano")
    assert (
        v["UB130-10"].por_crt_modelo[(1, 55)].situacao == "implementacao_futura"
    )  # não sobrescreve


def test_diferencas_entre_versoes() -> None:
    a = [_regra("A-10"), _regra("B-10", "texto antigo"), _regra("C-10")]
    n = [_regra("A-10"), _regra("B-10", "texto novo"), _regra("D-10")]
    assert diferencas(a, n) == {"B-10": "alterada", "C-10": "removida", "D-10": "criada"}


# ---- pipeline (banco) ----

pytestmark_db = pytest.mark.integracao
FONTE = FonteNT("2025.002", "nfe")


def _versao(arq: str, versao: str, pub: date) -> VersaoNT:
    return VersaoNT(versao, pub, f"https://portal/{versao}", (FIXTURES / arq).read_bytes())


@pytest.mark.integracao
def test_ingestao_de_versoes_com_vigencia_e_diferencas(banco_limpo: Engine, tmp_path: Path) -> None:
    r = ingerir_nt(
        banco_limpo,
        FONTE,
        [
            _versao("nt2025002_v152_versao.pdf", "1.52", date(2026, 10, 1)),
            _versao("nt2025002_v153_versao.pdf", "1.53", date(2026, 10, 30)),
        ],
        dir_cache=tmp_path,
    )
    assert r.versoes_novas == ["1.52", "1.53"]
    with banco_limpo.connect() as c:
        docs = c.execute(
            text("SELECT versao, status, escopo FROM documento_fonte ORDER BY versao")
        ).all()
        assert [(d.versao, d.status, d.escopo) for d in docs] == [
            ("1.52", "substituido", "nfe"),
            ("1.53", "ativo", "nfe"),
        ]
        # 8 linhas de vigência por regra
        assert (
            c.execute(
                text("""SELECT count(*) FILTER (WHERE n <> 8) FROM (SELECT count(*) n
            FROM regra_vigencia GROUP BY regra_validacao_id) x""")
            ).scalar()
            == 0
        )
        ub12 = c.execute(
            text("""SELECT rv.crt, rv.modelo, rv.situacao, rv.fonte, rv.homologacao_inicio
            FROM regra_vigencia rv JOIN regra_validacao r ON r.id = rv.regra_validacao_id
            JOIN documento_fonte d ON d.id = r.nt_id
            WHERE d.versao = '1.53' AND r.codigo = 'UB12-10' ORDER BY 1, 2""")
        ).all()
        crt3 = next(x for x in ub12 if x.crt == 3 and x.modelo == 55)
        assert (crt3.situacao, crt3.fonte, str(crt3.homologacao_inicio)) == (
            "implementacao_futura",
            "observacao",
            "2026-07-01",
        )
        # diferenças da 1.53: as regras das p. 39 e 41 do recorte aparecem como criadas
        tipos = dict(
            c.execute(
                text("""SELECT nd.tipo, count(*) FROM nt_diferenca nd
            JOIN documento_fonte d ON d.id = nd.documento_id WHERE d.versao = '1.53' GROUP BY 1""")
            ).all()
        )
        assert tipos.get("criada", 0) > 0 and "removida" not in tipos
        # trecho da regra: vigência do texto = [publicação 1.52, publicação 1.53)
        vig = c.execute(
            text("""SELECT t.vigencia FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
            WHERE d.versao = '1.52' AND t.chave_dispositivo = 'regra:UB12-10'""")
        ).scalar()
        assert (vig.lower, vig.upper) == (date(2026, 10, 1), date(2026, 10, 30))
        # cronograma citável, com a mesma janela do texto
        crono = c.execute(
            text("""SELECT t.texto FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
            WHERE d.versao = '1.53' AND t.chave_dispositivo = 'cronograma'""")
        ).scalar_one()
        assert crono.startswith("Histórico de alterações / cronograma da NT 2025.002 v1.53")
        assert "produção" in crono
        # cronograma por ambiente (migration 0016): cada versão guarda o dela, ligado ao trecho
        por_versao = dict(
            c.execute(
                text("""SELECT d.versao, count(*) FILTER (WHERE nc.trecho_id IS NOT NULL)
                FROM nt_cronograma nc JOIN documento_fonte d ON d.id = nc.documento_id
                GROUP BY 1""")
            ).all()
        )
        assert por_versao.get("1.52", 0) > 0 and por_versao.get("1.53", 0) > 0
        ambientes = set(
            c.execute(text("SELECT DISTINCT ambiente FROM nt_cronograma")).scalars().all()
        )
        assert ambientes == {"homologacao", "producao"}


@pytest.mark.integracao
def test_regra_removida_tem_vigencia_encerrada(banco_limpo: Engine, tmp_path: Path) -> None:
    # recorte maior rotulado como versão antiga ("1.00": regras criadas na 1ª versão);
    # o menor (sem as p. 39 e 41) como a nova
    ingerir_nt(
        banco_limpo,
        FONTE,
        [
            _versao("nt2025002_v153_versao.pdf", "1.00", date(2026, 6, 3)),
            _versao("nt2025002_v152_versao.pdf", "1.52", date(2026, 10, 1)),
        ],
        dir_cache=tmp_path,
    )
    with banco_limpo.connect() as c:
        removidas = (
            c.execute(
                text("""SELECT codigo FROM nt_diferenca nd JOIN documento_fonte d
            ON d.id = nd.documento_id WHERE d.versao = '1.52' AND nd.tipo = 'removida'""")
            )
            .scalars()
            .all()
        )
        assert "UB14-10" in removidas
        r = c.execute(
            text("""SELECT r.vigencia_fim, r.metadados->>'removida_em' AS em FROM regra_validacao r
            JOIN documento_fonte d ON d.id = r.nt_id
            WHERE d.versao = '1.00' AND r.codigo = 'UB14-10'""")
        ).one()
        # produção da v1.52 = maior data de produção das linhas da 1.52 no próprio cronograma
        assert (r.vigencia_fim, r.em) == (date(2026, 11, 3), "1.52")
        aberta = c.execute(
            text("""SELECT count(*) FROM regra_vigencia rv JOIN regra_validacao r
            ON r.id = rv.regra_validacao_id JOIN documento_fonte d ON d.id = r.nt_id
            WHERE d.versao = '1.00' AND r.codigo = 'UB14-10' AND rv.situacao = 'definida'
              AND rv.vigencia_fim IS NULL""")
        ).scalar()
        assert aberta == 0


@pytest.mark.integracao
def test_regra_removida_antes_de_produzir_efeitos(banco_limpo: Engine, tmp_path: Path) -> None:
    # A versão "1.99" não tem linha própria no cronograma: produção = publicação (01/01/2026).
    # UB13-30 (produção prevista 05/10/2026) sai antes de produzir efeitos; UB14-10 (10/11/2025)
    # produziu e é encerrada.
    r = ingerir_nt(
        banco_limpo,
        FONTE,
        [
            _versao("nt2025002_v153_versao.pdf", "1.00", date(2025, 9, 1)),
            _versao("nt2025002_v152_versao.pdf", "1.99", date(2026, 1, 1)),
        ],
        dir_cache=tmp_path,
    )
    assert any("sem_efeitos" in a for a in r.avisos)
    with banco_limpo.connect() as c:
        linhas = c.execute(
            text("""SELECT rv.crt, rv.modelo, rv.situacao, rv.vigencia_inicio, rv.nota, rv.trecho_id
            FROM regra_vigencia rv JOIN regra_validacao r ON r.id = rv.regra_validacao_id
            JOIN documento_fonte d ON d.id = r.nt_id
            WHERE d.versao = '1.00' AND r.codigo = 'UB13-30' AND rv.crt = 3""")
        ).all()
        assert {x.situacao for x in linhas} == {"sem_efeitos"}
        assert all(x.vigencia_inicio is None and x.trecho_id is None for x in linhas)
        assert "produção prevista 2026-10-05" in linhas[0].nota
        regra = c.execute(
            text("""SELECT r.trecho_id, r.vigencia_inicio, r.metadados->'sem_efeitos' AS se
            FROM regra_validacao r JOIN documento_fonte d ON d.id = r.nt_id
            WHERE d.versao = '1.00' AND r.codigo = 'UB13-30'""")
        ).one()
        # sem trecho com vigência: o texto fica em metadados (mesmo tratamento do art. 544)
        assert regra.trecho_id is None and regra.vigencia_inicio is None
        assert regra.se["removida_em"] == "1.99"
        assert regra.se["producao_prevista"] == "2026-10-05"
        assert "UB13-30" in regra.se["texto"]
        assert (
            c.execute(
                text("""SELECT count(*) FROM trecho t JOIN documento_fonte d
                ON d.id = t.documento_id WHERE d.versao = '1.00'
                AND t.chave_dispositivo = 'regra:UB13-30'""")
            ).scalar()
            == 0
        )
        encerrada = c.execute(
            text("""SELECT rv.situacao, rv.vigencia_fim FROM regra_vigencia rv
            JOIN regra_validacao r ON r.id = rv.regra_validacao_id
            JOIN documento_fonte d ON d.id = r.nt_id
            WHERE d.versao = '1.00' AND r.codigo = 'UB14-10' AND rv.crt = 3 AND rv.modelo = 55""")
        ).one()
        assert (encerrada.situacao, encerrada.vigencia_fim) == ("definida", date(2026, 1, 1))


def test_historico_de_versoes_linha_geral_excecao_e_observacao() -> None:
    # NT 2026.008: linha geral da v1.01 vale para todas, menos NB01-30 (citada na v1.00);
    # VB01-10 citada como "implementação futura" na v1.01 vence a linha geral da mesma versão
    def d(valor: str) -> DataNT:
        return DataNT(valor, f"{valor[6:]}-{valor[3:5]}-{valor[:2]}", "dia")

    futura = DataNT("Implementação futura", None, None)
    cron = [
        LinhaCronograma("1.00", "Criação…", ["I11c-10", "VB01-10"], [], [d("16/11/2026")], [], 3),
        LinhaCronograma(
            "1.00", "Regra incluída: NB01-30", ["NB01-30"], [], [d("01/03/2027")], [], 3
        ),
        LinhaCronograma(
            "1.01", "Alteração das datas", [], [], [d("23/11/2026")], [], 3, ["NB01-30"]
        ),
        LinhaCronograma("1.01", "Regras alteradas: VB01-10", ["VB01-10"], [], [futura], [], 3),
    ]
    regras = [
        _regra("I11c-10"),
        _regra("NB01-30"),
        _regra("VB01-10"),
        _regra("YC03-10"),
        _regra("W01a-10", "X. Observação 2: Implantação em produção em 01/03/2027."),
    ]
    v = calcular(regras, cron, crts_definidos_pela_nt=frozenset({1, 2, 3, 4}), historico=True)
    i11 = v["I11c-10"].por_crt_modelo[(1, 55)]
    assert (i11.inicio, i11.fonte.split(",")[0]) == ("2026-11-23", "histórico de versões v1.01")
    assert v["NB01-30"].producao_crt3.inicio == "2027-03-01"  # excetuada da linha geral
    assert v["VB01-10"].producao_crt3.situacao == "implementacao_futura"
    assert v["YC03-10"].producao_crt3.inicio == "2026-11-23"  # não citada: linha geral
    assert v["W01a-10"].producao_crt3.inicio == "2027-03-01"  # observação da regra vence


def test_linha_de_evento_nao_vale_para_as_regras() -> None:
    # NT 2026.005: "Criação de campos…" (16/11/2026) vale; "Criação do Evento…" (futura) não
    def d(valor: str) -> DataNT:
        return DataNT(valor, f"{valor[6:]}-{valor[3:5]}-{valor[:2]}", "dia")

    cron = [
        LinhaCronograma("1.00", "Criação de campos do Simples", [], [], [d("16/11/2026")], [], 3),
        LinhaCronograma(
            "1.00",
            "Criação do Evento Tributação do Simples",
            [],
            [],
            [DataNT("Implementação futura", None, None)],
            [],
            3,
        ),
    ]
    v = calcular(
        [_regra("W59h-10")], cron, crts_definidos_pela_nt=frozenset({1, 2, 3}), historico=True
    )
    assert v["W59h-10"].producao_crt3.inicio == "2026-11-16"


def test_modelo_derivado_entra_na_nota() -> None:
    r = _regra("UB88a-10", modelos=(55, 65))
    r.modelos_fonte = "derivada: regra base UB88-10"
    v = calcular([r], CRONO)["UB88a-10"]
    assert "modelo derivada: regra base UB88-10" in (v.por_crt_modelo[(3, 55)].nota or "")


@pytest.mark.integracao
def test_precedencia_entre_nts_encerra_a_anterior(banco_limpo: Engine, tmp_path: Path) -> None:
    # mesmo recorte ingerido como duas NTs diferentes; a "2026.999" trata as regras depois.
    # Rótulo "1.00": as regras contam como criadas na 1ª versão (a linha de entrada vale para elas)
    from chatrt_ingest.nt.precedencia import aplicar

    ingerir_nt(
        banco_limpo,
        FONTE,
        [_versao("nt2025002_v153_versao.pdf", "1.00", date(2026, 10, 30))],
        dir_cache=tmp_path,
    )
    outra = FonteNT("2026.999", "nfe", frozenset({1, 2, 3, 4}))
    ingerir_nt(
        banco_limpo,
        outra,
        [_versao("nt2025002_v153_versao.pdf", "1.00", date(2026, 11, 20))],
        dir_cache=tmp_path,
    )
    r = aplicar(banco_limpo)
    assert r.vencedoras["UB14-10"] == "NT 2026.999 v1.00"
    assert r.mudancas
    with banco_limpo.connect() as c:
        linha = c.execute(
            text("""SELECT rv.situacao, rv.vigencia_inicio, rv.vigencia_fim, rv.nota
            FROM regra_vigencia rv JOIN regra_validacao r ON r.id = rv.regra_validacao_id
            JOIN documento_fonte d ON d.id = r.nt_id
            WHERE d.identificador = 'NT 2025.002' AND r.codigo = 'UB14-10'
              AND rv.crt = 3 AND rv.modelo = 55""")
        ).one()
        nova = c.execute(
            text("""SELECT rv.vigencia_inicio FROM regra_vigencia rv
            JOIN regra_validacao r ON r.id = rv.regra_validacao_id
            JOIN documento_fonte d ON d.id = r.nt_id
            WHERE d.identificador = 'NT 2026.999' AND r.codigo = 'UB14-10'
              AND rv.crt = 3 AND rv.modelo = 55""")
        ).scalar()
    # mesma data de início nas duas: a anterior não chega a produzir efeitos
    assert linha.situacao in ("sem_efeitos", "definida")
    if linha.situacao == "definida":
        assert linha.vigencia_fim == nova
    assert "[precedência] prevalece NT 2026.999 v1.00" in linha.nota
    # idempotente
    assert aplicar(banco_limpo).mudancas == []


def test_extensoes_da_historia_de_modelos() -> None:
    from chatrt_ingest.nt.vigencia_nt import _extensoes

    intro, ext = _extensoes([("1.00", (65,)), ("1.10", (55, 65)), ("1.11", (65,))])
    assert intro == {65: "1.00"}  # o 55 saiu na 1.11
    assert ext == {"1.10": frozenset({55})}
    intro, ext = _extensoes([("1.00", (65,)), ("1.10", (55, 65))])
    assert intro == {65: "1.00", 55: "1.10"}


def test_data_da_linha_vale_para_a_alteracao_que_ela_introduz() -> None:
    # regra só 55 na v1.00 (linha da v1.00: 15/06/2026); v1.10 estende ao 65 (linha da v1.10:
    # 05/10/2026). A linha da v1.10 vale só para o 65; o 55 continua com a da v1.00.
    def d(valor: str) -> DataNT:
        return DataNT(valor, f"{valor[6:]}-{valor[3:5]}-{valor[:2]}", "dia")

    cron = [
        LinhaCronograma("1.00", "Alteração da regra X", ["X-10"], [], [d("15/06/2026")], [], 3),
        LinhaCronograma("1.10", "Extensão ao 65", ["X-10"], [], [d("05/10/2026")], [], 3),
    ]
    hist = {"X-10": [("1.00", (55,)), ("1.10", (55, 65))]}
    v = calcular([_regra("X-10", modelos=(55, 65))], cron, historia_modelos=hist)["X-10"]
    assert v.por_crt_modelo[(3, 55)].inicio == "2026-06-15"
    assert v.por_crt_modelo[(3, 65)].inicio == "2026-10-05"
    # sem história, vale a linha mais recente para os dois (comportamento anterior)
    v0 = calcular([_regra("X-10", modelos=(55, 65))], cron)["X-10"]
    assert v0.por_crt_modelo[(3, 55)].inicio == "2026-10-05"


def test_data_por_modelo_confirmada() -> None:
    cron = [
        LinhaCronograma(
            "1.10", "x", ["W16-40"], [], [DataNT("05/10/2026", "2026-10-05", "dia")], [], 3
        )
    ]
    conf = {("W16-40", 65): ("2026-06-15", "linha v1.00")}
    v = calcular([_regra("W16-40", modelos=(65,))], cron, datas_confirmadas=conf)["W16-40"]
    assert (v.por_crt_modelo[(3, 65)].inicio, v.producao_crt3.inicio) == (
        "2026-06-15",
        "2026-06-15",
    )


@pytest.mark.integracao
def test_w16_40_modelo_65_pela_linha_da_v100(banco_limpo: Engine, tmp_path: Path) -> None:
    from chatrt_ingest.nt.pipeline_nt import DATAS_POR_MODELO_CONFIRMADAS

    assert ("W16-40", 65) in DATAS_POR_MODELO_CONFIRMADAS["2026.002"]
    fonte = FonteNT("2026.002", "nfe", frozenset({1, 2, 3, 4}))
    ingerir_nt(
        banco_limpo,
        fonte,
        [
            _versao("nt2026002_v100_w16_crono.pdf", "1.00", date(2026, 5, 25)),
            _versao("nt2026002_v110_w16_crono.pdf", "1.10", date(2026, 8, 4)),
            _versao("nt2026002_v111_w16_crono.pdf", "1.11", date(2026, 10, 1)),
        ],
        dir_cache=tmp_path,
    )
    with banco_limpo.connect() as c:
        linhas = {
            (x.versao, x.modelo): x
            for x in c.execute(
                text("""SELECT d.versao, rv.modelo, rv.situacao, rv.vigencia_inicio, rv.nota
                FROM regra_vigencia rv JOIN regra_validacao r ON r.id = rv.regra_validacao_id
                JOIN documento_fonte d ON d.id = r.nt_id
                WHERE r.codigo = 'W16-40' AND rv.crt = 3""")
            )
        }
    assert {linhas[(v, 65)].vigencia_inicio for v in ("1.00", "1.10", "1.11")} == {
        date(2026, 6, 15)
    }
    assert linhas[("1.11", 55)].situacao == "nao_aplicavel"  # a v1.11 riscou o "55/"
    # modelo 55 (v1.00 a v1.10): caso residual, incerta com as duas datas candidatas
    assert linhas[("1.00", 55)].situacao == "incerta"
    assert "03/08/2026" in linhas[("1.00", 55)].nota and "05/10/2026" in linhas[("1.00", 55)].nota
    # retirado na v1.11: termina na produção da v1.11, se tiver produzido efeitos
    assert "retirado na v1.11" in linhas[("1.10", 55)].nota


@pytest.mark.integracao
def test_precedencia_empate_fica_incerta(banco_limpo: Engine, tmp_path: Path) -> None:
    from chatrt_ingest.nt.precedencia import aplicar

    pub = date(2026, 10, 30)
    ingerir_nt(
        banco_limpo, FONTE, [_versao("nt2025002_v153_versao.pdf", "1.53", pub)], dir_cache=tmp_path
    )
    ingerir_nt(
        banco_limpo,
        FonteNT("2026.998", "nfe", frozenset({3})),
        [_versao("nt2025002_v153_versao.pdf", "1.00", pub)],
        dir_cache=tmp_path,
    )
    r = aplicar(banco_limpo)
    assert r.vencedoras["UB14-10"].startswith("incerta (empate")
    with banco_limpo.connect() as c:
        sit = (
            c.execute(
                text("""SELECT DISTINCT rv.situacao FROM regra_vigencia rv
            JOIN regra_validacao r ON r.id = rv.regra_validacao_id
            WHERE r.codigo = 'UB14-10' AND rv.crt = 3""")
            )
            .scalars()
            .all()
        )
    assert sit == ["incerta"]


def test_historia_com_lacuna_nao_e_retirada_de_modelo() -> None:
    # UB63-10: (55, 65) na v1.00, ausente da v1.01 à v1.36, recriada na v1.40 só com o 55
    from chatrt_ingest.nt.pipeline_nt import NTProcessada, _historia_modelos

    def p(versao: str, regras: list[RegraNT]) -> NTProcessada:
        return NTProcessada(VersaoNT(versao, None, "u", b""), regras, [], "h")

    h = _historia_modelos(
        [
            p("1.00", [_regra("UB63-10", modelos=(55, 65))]),
            p("1.01", [_regra("X-10")]),
            p("1.40", [_regra("UB63-10", modelos=(55,))]),
        ]
    )["UB63-10"]
    assert h == [("1.00", (55, 65)), ("1.01", ()), ("1.40", (55,))]


def test_linha_de_entrada_nao_vale_para_regra_criada_depois() -> None:
    # linha de entrada da v1.30; regra criada na v1.50 sem linha própria: incerta
    entrada = LinhaCronograma(
        "1.30",
        "Entrada do schema, das Regras de Validação",
        [],
        [],
        [DataNT("10/11/2025", "2025-11-10", "dia")],
        [],
        3,
    )
    hist_antiga = {"A-10": [("1.00", (55,)), ("1.30", (55,)), ("1.50", (55,))]}
    hist_nova = {"N-10": [("1.30", ()), ("1.50", (55,))]}
    antiga = calcular([_regra("A-10", modelos=(55,))], [entrada], historia_modelos=hist_antiga)
    nova = calcular([_regra("N-10", modelos=(55,))], [entrada], historia_modelos=hist_nova)
    assert antiga["A-10"].producao_crt3.inicio == "2025-11-10"
    assert nova["N-10"].producao_crt3.situacao == "incerta"
    assert "criada/recriada na v1.50" in (nova["N-10"].producao_crt3.nota or "")


def test_linha_geral_da_propria_versao_de_criacao() -> None:
    # v1.30: linha de entrada (10/11/2025); v1.50: linha geral da monofásica (16/11/2026).
    # Regra criada na v1.50 sem linha própria: vale a linha geral da v1.50.
    def d(valor: str) -> DataNT:
        return DataNT(valor, f"{valor[6:]}-{valor[3:5]}-{valor[:2]}", "dia")

    cron = [
        LinhaCronograma(
            "1.30", "Entrada do schema, das Regras de Validação", [], [], [d("10/11/2025")], [], 3
        ),
        LinhaCronograma(
            "1.50",
            "Reformulação do layout da tributação monofásica de combustíveis e regras de validação",
            [],
            [],
            [d("16/11/2026")],
            [],
            3,
        ),
    ]
    hist = {"UB86-10": [("1.40", ()), ("1.50", (55, 65))]}
    v = calcular([_regra("UB86-10")], cron, historia_modelos=hist)["UB86-10"]
    assert (v.producao_crt3.inicio, v.producao_crt3.fonte[:24]) == (
        "2026-11-16",
        "derivada: linha da v1.50",
    )
