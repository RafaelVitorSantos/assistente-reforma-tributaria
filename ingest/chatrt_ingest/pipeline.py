"""Pipeline de ingestão de leis: página do Planalto -> documento_fonte + trechos (sem embeddings).

Embeddings ficam num passo separado e retomável (`embutir.py`): uma falha na API de embeddings não
desfaz a ingestão, e reprocessar não paga embeddings de novo.

Versionamento (RF5): nunca sobrescreve. Conteúdo novo => nova linha em documento_fonte (versão do
dia) e a anterior vira `substituido`. O hash da versão cobre o texto normalizado E os YAMLs de
vigência usados (da norma e das alteradoras): validar/corrigir uma data gera versão nova sozinho.
Nada mudou => `sem_novidade`.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

from app.logging_config import mascarar
from sqlalchemy import Connection, Engine, text

from chatrt_ingest.fontes.catalogo import ORGAO_PLANALTO, FonteLei, por_identificador
from chatrt_ingest.fontes.planalto import baixar
from chatrt_ingest.parsers import NormaParseada, parse_planalto
from chatrt_ingest.vigencia.motor import VERSAO_MOTOR, Efeito, efeito_por_regras, planejar
from chatrt_ingest.vigencia.regras import RegrasNorma, carregar
from chatrt_ingest.visao_geral import trechos_de_visao_geral

log = logging.getLogger(__name__)

_TIPO_POR_SIGLA = {"LC": "lc", "EC": "ec", "Lei": "lei", "Decreto": "decreto"}


class ErroIngestao(RuntimeError):
    pass


@dataclass
class ResultadoIngestao:
    status: str  # "sucesso" | "sem_novidade"
    log_id: int
    documento_id: int | None = None
    trechos: int = 0
    avisos: list[str] = field(default_factory=list)


def hash_norma(norma: NormaParseada) -> str:
    """Hash do conteúdo normalizado (não dos bytes): mudança só de HTML não cria versão nova."""
    corpo = [(d.chave, d.texto, d.redacoes_anteriores, d.revogado) for d in norma.dispositivos]
    return hashlib.sha256(json.dumps(corpo, ensure_ascii=False).encode()).hexdigest()


def hash_versao(texto_hash: str, arquivos_regras: list[Path]) -> str:
    h = hashlib.sha256(texto_hash.encode())
    for arq in sorted(arquivos_regras):
        if arq.exists():
            # CRLF/LF normalizado: o mesmo YAML não pode gerar versão nova só por ter mudado de SO
            conteudo = arq.read_bytes().replace(b"\r\n", b"\n")
            h.update(arq.name.encode() + b"\x00" + conteudo)
    return h.hexdigest()


def checar_compilado(multivigente: NormaParseada, compilado: NormaParseada) -> list[str]:
    """Redação atual tem que bater com o compilado (marcado de forma independente pelo Planalto)."""
    cp = compilado.por_chave()
    return [
        d.chave
        for d in multivigente.dispositivos
        if ".cit" not in d.chave
        and not d.chave.startswith("anexo")
        and not d.revogado
        and (d.chave not in cp or cp[d.chave].texto != d.texto)
    ]


# ---------------------------------------------------------------------------------------------
# ingestao_log


def _log_inicio(engine: Engine, origem: str, fonte: str, url: str) -> int:
    with engine.begin() as conn:
        return int(
            conn.execute(
                text(
                    "INSERT INTO ingestao_log (origem, fonte, url) VALUES (:o, :f, :u) RETURNING id"
                ),
                {"o": origem, "f": fonte, "u": url},
            ).scalar_one()
        )


def _log_fim(
    engine: Engine,
    log_id: int,
    status: str,
    mensagem: str | None = None,
    documento_id: int | None = None,
    hash_: str | None = None,
    detalhes: dict[str, Any] | None = None,
) -> None:
    with engine.begin() as conn:
        conn.execute(
            text("""
            UPDATE ingestao_log SET status = :s, finalizado_em = now(), mensagem = :m,
                   documento_id = :d, hash_conteudo = :h, detalhes = CAST(:det AS jsonb)
            WHERE id = :id
            """),
            {
                "s": status,
                "m": mensagem,
                "d": documento_id,
                "h": hash_,
                "det": json.dumps(detalhes or {}, ensure_ascii=False, default=str),
                "id": log_id,
            },
        )


# ---------------------------------------------------------------------------------------------
# normas alteradoras


@dataclass
class _Norma:
    id: int
    data_publicacao: date | None


def _garantir_norma(
    conn: Connection,
    sigla: str,
    href: str | None,
    base_url: str,
    baixar_fn: Callable[[str], bytes | None],
    avisos: list[str],
) -> _Norma:
    """Id da norma (preferindo a versão completa); se não existir, registra só com metadados."""
    linha = conn.execute(
        text("""
        SELECT id, data_publicacao FROM documento_fonte WHERE identificador = :s
        ORDER BY somente_metadados, (status = 'ativo') DESC, criado_em DESC LIMIT 1
        """),
        {"s": sigla},
    ).first()
    if linha:
        return _Norma(int(linha.id), linha.data_publicacao)

    url = urljoin(base_url, href.split("#", 1)[0]) if href else None
    titulo = data = publicacao = None
    if url:
        try:
            bruto = baixar_fn(url)
            if bruto:
                n = parse_planalto(bruto)
                titulo, data, publicacao = n.ementa, n.data, n.data_publicacao
        except Exception as exc:  # metadados são best-effort; a ingestão principal segue
            avisos.append(
                f"metadados de {sigla} indisponíveis ({type(exc).__name__}); só sigla e link"
            )
    nid = conn.execute(
        text("""
        INSERT INTO documento_fonte (tipo, identificador, versao, titulo, orgao, url_oficial,
                                     data_publicacao, somente_metadados, metadados)
        VALUES (:t, :i, 'metadados', :tit, :o, :u, :p, true, CAST(:m AS jsonb))
        RETURNING id
        """),
        {
            "t": _TIPO_POR_SIGLA.get(sigla.split()[0], "ato"),
            "i": sigla,
            "tit": titulo,
            "o": ORGAO_PLANALTO,
            "u": url or "https://www.planalto.gov.br",
            "p": publicacao or data,
            "m": json.dumps({"origem": "anotacao_planalto", "href": href, "data_norma": str(data)}),
        },
    ).scalar_one()
    return _Norma(int(nid), publicacao or data)


def _proxima_versao(conn: Connection, identificador: str, hoje: date) -> str:
    base = f"planalto-{hoje.isoformat()}"
    existentes = set(
        conn.execute(
            text("SELECT versao FROM documento_fonte WHERE identificador = :i AND versao LIKE :b"),
            {"i": identificador, "b": base + "%"},
        ).scalars()
    )
    if base not in existentes:
        return base
    n = 2
    while f"{base}.{n}" in existentes:
        n += 1
    return f"{base}.{n}"


# ---------------------------------------------------------------------------------------------
# ingestão


def ingerir_lei(
    engine: Engine,
    fonte: FonteLei,
    conteudo: bytes,
    *,
    origem: str = "manual",
    conteudo_compilado: bytes | None = None,
    baixar_fn: Callable[[str], bytes | None] = baixar,
    hoje: date | None = None,
) -> ResultadoIngestao:
    log_id = _log_inicio(engine, origem, f"planalto:{fonte.slug}", fonte.url)
    avisos: list[str] = []
    hash_ = None
    try:
        norma = parse_planalto(conteudo)
        avisos += norma.avisos
        siglas_alteradoras = {
            a.norma
            for d in norma.dispositivos
            for a in d.anotacoes
            if a.norma
            and a.norma != fonte.identificador
            and a.tipo in ("redacao_dada", "incluido", "revogado")
        }
        arquivos_regras = [fonte.arquivo_vigencia] + [
            f.arquivo_vigencia for s in siglas_alteradoras if (f := por_identificador(s))
        ]
        hash_texto = hash_norma(norma)
        hash_ = hash_versao(f"{hash_texto}:motor={VERSAO_MOTOR}", arquivos_regras)
        if conteudo_compilado is not None:
            divergentes = checar_compilado(norma, parse_planalto(conteudo_compilado))
            if divergentes:
                raise ErroIngestao(
                    f"{len(divergentes)} dispositivos divergem do compilado "
                    f"(ex.: {divergentes[:5]})"
                )

        with engine.begin() as conn:
            ja = conn.execute(
                text("""SELECT id FROM documento_fonte
                        WHERE identificador = :i AND hash_conteudo = :h
                          AND NOT somente_metadados"""),
                {"i": fonte.identificador, "h": hash_},
            ).first()
            if ja:
                _log_fim(
                    engine,
                    log_id,
                    "sem_novidade",
                    "conteúdo igual ao já ingerido",
                    int(ja.id),
                    hash_,
                )
                return ResultadoIngestao("sem_novidade", log_id, int(ja.id))

            regras: RegrasNorma | None = None
            if fonte.arquivo_vigencia.exists():
                regras = carregar(fonte.arquivo_vigencia, norma.data_publicacao)
            else:
                avisos.append(f"sem {fonte.arquivo_vigencia.name}: vigências provisórias")

            # normas alteradoras (registradas só com metadados se fora do corpus)
            hrefs: dict[str, str | None] = {}
            for d in norma.dispositivos:
                for a in d.anotacoes:
                    if (
                        a.norma
                        and a.norma != fonte.identificador
                        and a.tipo in ("redacao_dada", "incluido", "revogado")
                    ):
                        hrefs.setdefault(a.norma, a.href)
            normas = {
                s: _garantir_norma(conn, s, h, fonte.url, baixar_fn, avisos)
                for s, h in hrefs.items()
            }
            cache_regras: dict[str, RegrasNorma | None] = {}

            def efeito(sigla: str, href: str | None) -> Efeito:
                info = normas.get(sigla)
                if sigla not in cache_regras:
                    f_alt = por_identificador(sigla)
                    cache_regras[sigla] = (
                        carregar(f_alt.arquivo_vigencia, info.data_publicacao if info else None)
                        if f_alt and f_alt.arquivo_vigencia.exists()
                        else None
                    )
                regras_alt = cache_regras[sigla]
                if regras_alt is not None and regras_alt.data_publicacao:
                    return efeito_por_regras(regras_alt, href)
                if info and info.data_publicacao:
                    return Efeito(info.data_publicacao, True, "publicacao")
                return Efeito(None, True, "desconhecida")

            plano = planejar(norma, fonte.identificador, regras, efeito)
            avisos += plano.avisos
            if not plano.trechos:
                raise ErroIngestao("nenhum trecho gerado")
            # ementa e estrutura como trechos citáveis (visão geral; ADR 0020)
            inicio_doc = min(t.vigencia_inicio for t in plano.trechos)
            plano.trechos = (
                trechos_de_visao_geral(norma, fonte.identificador, inicio_doc) + plano.trechos
            )

            doc_id = int(
                conn.execute(
                    text("""
                    INSERT INTO documento_fonte (tipo, identificador, versao, titulo, orgao,
                        url_oficial, data_norma, data_publicacao, vigencia_inicio, hash_conteudo,
                        metadados)
                    VALUES (:t, :i, :v, :tit, :o, :u, :dn, :p, :vi, :h, CAST(:m AS jsonb))
                    RETURNING id
                    """),
                    {
                        "t": fonte.tipo,
                        "i": fonte.identificador,
                        "v": _proxima_versao(conn, fonte.identificador, hoje or date.today()),
                        "tit": norma.ementa,
                        "o": ORGAO_PLANALTO,
                        "u": fonte.url,
                        "dn": norma.data,
                        "p": norma.data_publicacao,
                        "vi": inicio_doc,
                        "h": hash_,
                        "m": json.dumps(
                            {
                                "url_compilado": fonte.url_compilado,
                                "vigencia_formal_inicio": str(regras.vigencia_formal_inicio)
                                if regras
                                else None,
                                "arquivo_vigencia": fonte.arquivo_vigencia.name if regras else None,
                                "avisos_parser": norma.avisos,
                                "hash_texto": hash_texto,
                                "arquivos_regras": [a.name for a in arquivos_regras if a.exists()],
                            },
                            ensure_ascii=False,
                        ),
                    },
                ).scalar_one()
            )
            # versões anteriores e o registro "só metadados" (se existia) saem de cena
            conn.execute(
                text("""UPDATE documento_fonte SET status = 'substituido'
                        WHERE identificador = :i AND id <> :d AND status = 'ativo'"""),
                {"i": fonte.identificador, "d": doc_id},
            )
            # versão substituída de lei fica fora da busca: sem vetor no índice (o cache de
            # embeddings guarda os vetores; ADR 0016). Vetores duplicados derrubavam o recall.
            conn.execute(
                text("""UPDATE trecho SET embedding = NULL, embedding_modelo = NULL
                        WHERE embedding IS NOT NULL AND documento_id IN (
                            SELECT id FROM documento_fonte
                            WHERE identificador = :i AND status = 'substituido')"""),
                {"i": fonte.identificador},
            )
            conn.execute(
                text("""UPDATE trecho SET alterado_por_id = :d WHERE alterado_por_id IN (
                        SELECT id FROM documento_fonte
                        WHERE identificador = :i AND somente_metadados)"""),
                {"i": fonte.identificador, "d": doc_id},
            )
            conn.execute(
                text("""
                INSERT INTO trecho (documento_id, chave_dispositivo, caminho_hierarquico,
                    tipo_trecho, ordem, contexto, texto, vigencia_inicio, vigencia_fim,
                    alterado_por_id, metadados, busca_padrao)
                VALUES (:doc, :chave, :caminho, :tipo, :ordem, :contexto, :texto, :ini, :fim,
                        :alt, CAST(:meta AS jsonb), :busca)
                """),
                [
                    {
                        "doc": doc_id,
                        "chave": t.chave,
                        "caminho": t.caminho,
                        "tipo": t.tipo,
                        "ordem": t.ordem,
                        "contexto": t.contexto,
                        "texto": t.texto,
                        "ini": t.vigencia_inicio,
                        "fim": t.vigencia_fim,
                        "alt": normas[t.alterado_por].id if t.alterado_por in normas else None,
                        "meta": json.dumps(t.metadados, ensure_ascii=False, default=str),
                        "busca": t.busca_padrao,
                    }
                    for t in plano.trechos
                ],
            )

        incertas = sum(1 for t in plano.trechos if t.metadados.get("vigencia_incerta"))
        detalhes = {
            "trechos": len(plano.trechos),
            "vigencia_incerta": incertas,
            "normas_alteradoras": sorted(normas),
            "avisos": avisos[:200],
            "total_avisos": len(avisos),
        }
        _log_fim(engine, log_id, "sucesso", None, doc_id, hash_, detalhes)
        return ResultadoIngestao("sucesso", log_id, doc_id, len(plano.trechos), avisos)
    except Exception as exc:
        _log_fim(
            engine,
            log_id,
            "falha",
            mascarar(f"{type(exc).__name__}: {exc}")[:2000],
            None,
            hash_,
            {"avisos": avisos[:50]},
        )
        raise
