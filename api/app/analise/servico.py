"""Orquestra a análise: leitura segura -> XSD -> regras -> situação de vigência -> resultado.

Determinístico, sem LLM (PROMPT.md RF3). A gravidade de cada achado vem da situação da regra para o
CRT e o modelo do documento na data de referência (regra_vigencia, ADR 0006/0012): só regra
`definida` e em vigor rejeita (🔴); regra futura ou de implementação futura informa (🔵); `incerta`
avisa (🟡); regra que não se aplica ao CRT/modelo não gera achado.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analise import regras as r
from app.analise.leitura import Documento, ErroXml, ler
from app.analise.xsd import PACOTE, PACOTE_PUBLICADO, validar

# A leitura e o XSD gastam CPU (segundos num documento grande): no máximo 4 análises ao mesmo
# tempo; as demais esperam a vez em vez de disputar o processador com o chat e a busca.
_ANALISES_SIMULTANEAS = asyncio.Semaphore(4)

SEVERIDADES = {"erro": "🔴", "aviso": "🟡", "info": "🔵"}

_SQL_TABELAS = """
    SELECT tabela, codigo, atributos FROM tabela_codigo
    WHERE tabela IN ('cst', 'cclasstrib') AND vigencia @> CAST(:data AS date)
"""

_SQL_SITUACAO = """
    SELECT DISTINCT ON (r.codigo) r.codigo, r.trecho_id, rv.situacao, rv.vigencia_inicio,
           rv.vigencia_fim, d.identificador, d.versao
    FROM regra_validacao r
    JOIN documento_fonte d ON d.id = r.nt_id AND d.status = 'ativo'
    JOIN regra_vigencia rv ON rv.regra_validacao_id = r.id AND rv.crt = :crt AND rv.modelo = :m
    WHERE r.codigo = ANY(CAST(:codigos AS text[]))
    ORDER BY r.codigo,
             (r.metadados->'precedencia' ? 'prevalece_sobre') DESC NULLS LAST,
             d.data_publicacao DESC
"""

_SQL_TRECHOS_REGRA = """
    SELECT DISTINCT ON (r.codigo) r.codigo, r.trecho_id
    FROM regra_validacao r JOIN documento_fonte d ON d.id = r.nt_id AND d.status = 'ativo'
    WHERE r.codigo = ANY(CAST(:codigos AS text[])) ORDER BY r.codigo, d.data_publicacao DESC
"""


# Passos do coletor de que a análise depende: NTs (situação das regras), tabelas (CST e cClassTrib)
# e avisos do Portal DF-e (adiamentos). O coletor roda todo dia; dois dias sem coleta bem-sucedida
# de algum deles é atraso.
_PASSOS_DA_ANALISE = ("coletor:nts", "coletor:tabelas", "coletor:avisos")
COLETA_ATRASADA = timedelta(days=2)

_SQL_COLETA = """
    SELECT fonte,
           max(finalizado_em) FILTER (WHERE status IN ('sucesso', 'sem_novidade')) AS ultima_ok,
           (array_agg(detalhes->'curadoria_pendente' ORDER BY iniciado_em DESC))[1] AS curadoria
    FROM ingestao_log WHERE fonte = ANY(CAST(:passos AS text[])) GROUP BY fonte
"""


async def _atualizacao(s: AsyncSession, agora: datetime) -> dict[str, Any]:
    """De quando são os dados que a análise usou: pacote do XSD e última coleta de cada passo."""
    resultado = await s.execute(text(_SQL_COLETA), {"passos": list(_PASSOS_DA_ANALISE)})
    linhas = {x.fonte: x for x in resultado}
    datas = [linhas[p].ultima_ok if p in linhas else None for p in _PASSOS_DA_ANALISE]
    # a coleta vale pelo passo mais atrasado: regra nova com tabela velha ainda erra
    ultima = None if any(d is None for d in datas) else min(d for d in datas if d is not None)
    curadoria = sum(len(x.curadoria) for x in linhas.values() if isinstance(x.curadoria, list))
    return {
        "pacote_xsd": PACOTE,
        "pacote_xsd_publicado_em": PACOTE_PUBLICADO.isoformat(),
        "ultima_coleta": ultima.isoformat() if ultima else None,
        "coleta_atrasada": ultima is None or agora - ultima > COLETA_ATRASADA,
        "curadoria_pendente": curadoria,
    }


def _classificar(
    situacao: str | None, inicio: date | None, fim: date | None, data: date
) -> str | None:
    """Gravidade do achado, ou None quando a regra não se aplica."""
    if situacao in ("nao_aplicavel", "sem_efeitos"):
        return None
    if situacao == "definida" and inicio is not None:
        if fim is not None and fim <= data:
            return None  # encerrada (outra NT prevalece)
        return "erro" if inicio <= data else "info"
    if situacao == "implementacao_futura":
        return "info"
    return "aviso"  # incerta ou sem linha de vigência


def _mascarar_chave(chave: str) -> str:
    """A chave de acesso contém o CNPJ do emitente (posições 7 a 20): fica oculto."""
    return f"{chave[:6]}{'*' * 14}{chave[20:]}" if len(chave) == 44 else "—"


def _resumo(doc: Documento) -> dict[str, Any]:
    return {
        "modelo": doc.modelo,
        "versao_leiaute": doc.versao_leiaute,
        "chave_de_acesso": _mascarar_chave(doc.chave),
        "crt": doc.crt,
        "uf": doc.uf,
        "data_emissao": doc.data_emissao.isoformat() if doc.data_emissao else None,
        "finalidade": doc.finalidade,
        "ambiente": doc.ambiente,
        "emitente": doc.emitente,
        "destinatario": doc.destinatario,
        "itens": len(doc.itens),
        "itens_com_ibscbs": len(doc.itens_com_ibscbs()),
    }


_SQL_ALIQUOTAS = """
    SELECT tributo, ambiente, vigencia_inicio, vigencia_fim, aliquota, fonte_identificador,
           fonte_versao, fonte_dispositivo
    FROM aliquota_tributo WHERE status = 'aprovada'
"""


async def carregar_aliquotas(s: AsyncSession) -> list[r.Aliquota]:
    """Só linhas aprovadas por analista: as que aguardam aprovação não valem (migration 0017)."""
    return [
        r.Aliquota(
            a.tributo,
            a.ambiente,
            a.vigencia_inicio,
            a.vigencia_fim,
            a.aliquota,
            f"{a.fonte_identificador} v{a.fonte_versao}, {a.fonte_dispositivo}",
        )
        for a in await s.execute(text(_SQL_ALIQUOTAS))
    ]


async def _tabelas(s: AsyncSession, data: date) -> r.Tabelas:
    t = r.Tabelas(aliquotas=await carregar_aliquotas(s))
    for linha in await s.execute(text(_SQL_TABELAS), {"data": data}):
        destino = t.cst if linha.tabela == "cst" else t.cclasstrib
        destino[linha.codigo] = dict(linha.atributos or {})
    return t


async def analisar(
    sessionmaker: async_sessionmaker[AsyncSession], conteudo: bytes, data_referencia: date
) -> dict[str, Any]:
    """Analisa o XML e devolve o resultado estruturado (sem gravar). Levanta ErroXml."""
    async with _ANALISES_SIMULTANEAS:
        doc = await asyncio.to_thread(ler, conteudo)
        erros_xsd, sem_assinatura = await asyncio.to_thread(validar, doc.raiz)
    async with sessionmaker() as s:
        atualizacao = await _atualizacao(s, datetime.now(UTC))
        tabelas = await _tabelas(s, data_referencia)
        achados_brutos = r.aplicar(doc, tabelas)
        codigos = sorted({a.codigo for a in achados_brutos})
        situacoes = {}
        if codigos and doc.crt is not None:
            situacoes = {
                x.codigo: x
                for x in await s.execute(
                    text(_SQL_SITUACAO), {"crt": doc.crt, "m": doc.modelo, "codigos": codigos}
                )
            }
        trechos = {
            x.codigo: x.trecho_id
            for x in await s.execute(text(_SQL_TRECHOS_REGRA), {"codigos": codigos or [""]})
        }
    achados: list[dict[str, Any]] = []
    nao_se_aplicam: dict[str, str] = {}
    for a in achados_brutos:
        sit = situacoes.get(a.codigo)
        grav = _classificar(
            sit.situacao if sit else None,
            sit.vigencia_inicio if sit else None,
            sit.vigencia_fim if sit else None,
            data_referencia,
        )
        if grav is None:
            nao_se_aplicam[a.codigo] = sit.situacao if sit else "sem_situacao"
            continue
        achados.append(
            {
                **{k: v for k, v in asdict(a).items() if v is not None},
                "severidade": grav,
                "icone": SEVERIDADES[grav],
                "regra_trecho_id": trechos.get(a.codigo),
                "situacao_da_regra": (
                    {
                        "situacao": sit.situacao,
                        "desde": sit.vigencia_inicio.isoformat() if sit.vigencia_inicio else None,
                        "nt": f"{sit.identificador} v{sit.versao}",
                    }
                    if sit
                    else {"situacao": "sem_linha_de_vigencia"}
                ),
            }
        )
    ordem = {"erro": 0, "aviso": 1, "info": 2}
    achados.sort(key=lambda x: (ordem[x["severidade"]], x.get("item") or 0, x["codigo"]))
    return {
        "data_referencia": data_referencia.isoformat(),
        "documento": _resumo(doc),
        "xsd": {
            "pacote": PACOTE,
            "valido": not erros_xsd,
            "sem_assinatura": sem_assinatura,
            "erros": [{"caminho": e.caminho, "mensagem": e.mensagem} for e in erros_xsd],
        },
        "achados": achados,
        "contagem": {k: sum(1 for a in achados if a["severidade"] == k) for k in SEVERIDADES},
        "regras_avaliadas": list(r.CODIGOS),
        "regras_que_nao_se_aplicam": nao_se_aplicam,
        "recalculo": r.recalculo(doc),
        "limites": [*r.limites_do_documento(doc, tabelas), *r.LIMITES],
        "atualizacao": atualizacao,
    }


async def gravar(sessionmaker: async_sessionmaker[AsyncSession], resultado: dict[str, Any]) -> UUID:
    async with sessionmaker() as s, s.begin():
        await s.execute(text("DELETE FROM analise_xml WHERE expira_em < now()"))
        novo = (
            await s.execute(
                text("""INSERT INTO analise_xml (modelo, data_referencia, resultado)
                        VALUES (:m, :d, CAST(:r AS jsonb)) RETURNING id"""),
                {
                    "m": resultado["documento"]["modelo"],
                    "d": date.fromisoformat(resultado["data_referencia"]),
                    "r": json.dumps(resultado, ensure_ascii=False),
                },
            )
        ).scalar_one()
    return UUID(str(novo))


async def carregar(
    sessionmaker: async_sessionmaker[AsyncSession], analise_id: UUID
) -> dict[str, Any] | None:
    async with sessionmaker() as s:
        linha = (
            await s.execute(
                text("SELECT resultado FROM analise_xml WHERE id = :i AND expira_em > now()"),
                {"i": analise_id},
            )
        ).first()
    return dict(linha.resultado) if linha else None


__all__ = ["ErroXml", "analisar", "carregar", "gravar"]
