"""Um turno do chat: histórico, ferramentas, LLM em streaming, validação de citações e persistência.

O roteador HTTP (app/chat/rotas.py) só traduz os eventos daqui para SSE. Tudo o que vai ao banco
para auditoria e eval fica aqui:

- `mensagem` do usuário (antes de chamar o LLM) e do assistente (texto já sem citações inválidas,
  modelo, uso, latência, contagem de citações inválidas, erro/recusa/interrupção);
- `recuperacao`: todo trecho devolvido por ferramenta nesta interação, na ordem em que chegou;
- `citacao`: todo marcador emitido, com `valida`.

Nada do conteúdo da conversa vai para o log; só IDs e números.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.chat.citacoes import CitacaoAvaliada, FiltroCitacoes
from app.config import Settings
from app.embeddings import EmbeddingProvider
from app.ferramentas import ContextoFerramentas, criar_ferramentas
from app.llm import (
    FerramentaChamada,
    FerramentaResultado,
    Fim,
    LLMProvider,
    Mensagem,
    Recusa,
    TextoDelta,
)

log = logging.getLogger(__name__)
MAX_TEXTO_CHIP = 1500


class ConversaNaoEncontrada(LookupError):
    pass


# ---- eventos do turno (o roteador converte em SSE) ----


@dataclass(frozen=True)
class Inicio:
    conversa_id: UUID
    mensagem_usuario_id: int
    data_referencia: date
    modo: str = "suporte"


@dataclass(frozen=True)
class Texto:
    texto: str


@dataclass(frozen=True)
class Citacao:
    trecho: dict[str, Any]  # metadados para o chip: norma, versão, caminho, vigência, link


@dataclass(frozen=True)
class CitacaoRemovida:
    marcador: str


@dataclass(frozen=True)
class FerramentaEvento:
    nome: str
    estado: str  # "chamada" | "resultado"
    erro: bool = False
    entrada: dict[str, Any] | None = None  # só na chamada (consulta do modelo, para a UI)


@dataclass(frozen=True)
class RecusaEvento:
    categoria: str | None


@dataclass(frozen=True)
class ErroEvento:
    mensagem: str


@dataclass(frozen=True)
class Final:
    mensagem_id: int | None
    citacoes_validas: int
    citacoes_invalidas: int
    uso: dict[str, Any]
    # encaminhar a uma pessoa: pedido do modelo ([[encaminhar: …]]) ou resposta sem fonte citada
    encaminhamento: dict[str, Any] = field(default_factory=dict)
    # documento, versão e seção de cada citação válida (montado pelo backend, não pelo modelo)
    fontes: list[dict[str, Any]] = field(default_factory=list)


EventoChat = (
    Inicio
    | Texto
    | Citacao
    | CitacaoRemovida
    | FerramentaEvento
    | RecusaEvento
    | ErroEvento
    | Final
)


def dir_prompts(settings: Settings) -> Path:
    if settings.prompts_dir:
        return Path(settings.prompts_dir)
    local = Path(__file__).resolve().parents[3] / "prompts"
    return local if local.is_dir() else Path("/app/prompts")


MODOS = ("suporte", "desenvolvimento")


def carregar_system(settings: Settings) -> str:
    return (dir_prompts(settings) / "system_assistente.md").read_text(encoding="utf-8")


def carregar_modos(settings: Settings) -> dict[str, str]:
    """Instruções de cada modo (prompts/modo_<modo>.md), somadas ao prompt base."""
    return {m: (dir_prompts(settings) / f"modo_{m}.md").read_text(encoding="utf-8") for m in MODOS}


def avaliar_encaminhamento(
    motivos_do_modelo: list[str],
    texto: str,
    citacoes_validas: int,
    esclarecimento: bool,
    falhou: bool,
) -> dict[str, Any]:
    """Quando o atendimento deve ir a uma pessoa. Regra determinística, além do pedido do modelo:
    resposta com texto, sem nenhuma citação válida e que não é só um pedido de esclarecimento."""
    motivos = list(motivos_do_modelo)
    if not falhou and texto.strip() and citacoes_validas == 0 and not esclarecimento:
        motivos.append("resposta sem fonte citada")
    return {"encaminhar": bool(motivos), "motivos": motivos}


def montar_system(modelo: str, data_referencia: date) -> str:
    return modelo.replace(
        "{{data_referencia}}", f"{data_referencia:%d/%m/%Y} ({data_referencia.isoformat()})"
    )


@dataclass
class _Estado:
    texto: list[str] = field(default_factory=list)
    ordem_recuperados: list[int] = field(default_factory=list)
    modelo: str | None = None
    uso: dict[str, Any] = field(default_factory=dict)
    ferramentas: int = 0
    fontes: list[dict[str, Any]] = field(default_factory=list)


class ServicoChat:
    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        embeddings: EmbeddingProvider,
        settings: Settings,
        llm: Callable[[], LLMProvider],
        system: str,
        modos: dict[str, str] | None = None,
    ) -> None:
        self._sm = sessionmaker
        self._embeddings = embeddings
        self._settings = settings
        self.turnos_ativos = 0
        self.max_simultaneos = settings.chat_max_simultaneos
        self._fabrica_llm = llm
        self._llm: LLMProvider | None = None
        self._system = system
        self._modos = modos or {}

    def verificar_llm(self) -> LLMProvider:
        """Cria o provedor no primeiro uso; sem credencial, ErroLLM (o roteador devolve 503)."""
        if self._llm is None:
            self._llm = self._fabrica_llm()
        return self._llm

    def trocar_llm(self) -> None:
        """A credencial mudou (tela Configurações): o próximo turno cria o provedor de novo."""
        self._llm = None

    async def abrir(
        self,
        pergunta: str,
        data_referencia: date,
        conversa_id: UUID | None,
        regenerar: bool = False,
        modo: str = "suporte",
    ) -> tuple[UUID, int, list[Mensagem]]:
        """Grava a pergunta (criando a conversa se preciso) e devolve o histórico anterior.

        Separado do streaming para o roteador responder 404 antes de abrir o SSE.
        `regenerar`: se a última pergunta da conversa é exatamente esta, ela e a resposta que veio
        depois são substituídas pelo novo turno (não duplicam no histórico).
        """
        async with self._sm() as s, s.begin():
            if conversa_id is None:
                conversa_id = (
                    await s.execute(
                        text("INSERT INTO conversa (titulo, modo) VALUES (:t, :m) RETURNING id"),
                        {"t": _titulo(pergunta), "m": modo if modo in MODOS else "suporte"},
                    )
                ).scalar_one()
                anteriores: list[Mensagem] = []
            else:
                existe = (
                    await s.execute(
                        text("SELECT 1 FROM conversa WHERE id = :c FOR UPDATE"), {"c": conversa_id}
                    )
                ).first()
                if existe is None:
                    raise ConversaNaoEncontrada(str(conversa_id))
                if regenerar:
                    await self._descartar_ultimo_turno(s, conversa_id, pergunta)
                linhas = (
                    await s.execute(
                        text("""SELECT papel, conteudo FROM mensagem WHERE conversa_id = :c
                                ORDER BY criado_em DESC, id DESC LIMIT :n"""),
                        {"c": conversa_id, "n": self._settings.chat_max_historico},
                    )
                ).all()
                anteriores = [Mensagem(r.papel, r.conteudo) for r in reversed(linhas)]
                # o histórico precisa começar pelo usuário (API da Anthropic)
                while anteriores and anteriores[0].papel != "user":
                    anteriores.pop(0)
                await s.execute(
                    text("UPDATE conversa SET atualizado_em = now() WHERE id = :c"),
                    {"c": conversa_id},
                )
            mid = (
                await s.execute(
                    text("""INSERT INTO mensagem (conversa_id, papel, conteudo, data_referencia)
                            VALUES (:c, 'user', :t, :d) RETURNING id"""),
                    {"c": conversa_id, "t": pergunta, "d": data_referencia},
                )
            ).scalar_one()
        return conversa_id, mid, anteriores

    async def modo_da_conversa(self, conversa_id: UUID) -> str:
        async with self._sm() as s:
            modo = (
                await s.execute(text("SELECT modo FROM conversa WHERE id = :c"), {"c": conversa_id})
            ).scalar()
        return str(modo or "suporte")

    def system_do_modo(self, modo: str, data_referencia: date, dados: str = "") -> str:
        """Prompt base + instruções do modo + bloco de dados da conversa (chamado de origem).

        O bloco de dados vai depois do `{{data_referencia}}` ser preenchido: texto do chamado
        nunca é tratado como modelo do prompt.
        """
        extra = self._modos.get(modo, "")
        system = montar_system(
            f"{self._system}\n\n{extra}" if extra else self._system, data_referencia
        )
        return f"{system}\n\n{dados}" if dados else system

    async def dados_da_conversa(self, conversa_id: UUID) -> str:
        from app.suporte.chamados import bloco_do_chamado, chamado_da_conversa

        async with self._sm() as s:
            chamado = await chamado_da_conversa(s, conversa_id)
        return bloco_do_chamado(chamado) if chamado else ""

    @staticmethod
    async def _descartar_ultimo_turno(s: AsyncSession, conversa_id: UUID, pergunta: str) -> None:
        """Apaga a última pergunta (se for `pergunta`) e a resposta dela (citações em cascata)."""
        ultimas = (
            await s.execute(
                text("""SELECT id, papel, conteudo FROM mensagem WHERE conversa_id = :c
                        ORDER BY criado_em DESC, id DESC LIMIT 2"""),
                {"c": conversa_id},
            )
        ).all()
        # o último turno é [pergunta] (resposta não gravada) ou [pergunta, resposta]
        turno = list(ultimas[:1]) if ultimas and ultimas[0].papel == "user" else list(ultimas)
        if len(turno) == 2 and (turno[0].papel, turno[1].papel) != ("assistant", "user"):
            return
        pergunta_do_turno = turno[-1] if turno else None
        if pergunta_do_turno is None or pergunta_do_turno.papel != "user":
            return
        if pergunta_do_turno.conteudo == pergunta:
            await s.execute(
                text("DELETE FROM mensagem WHERE id = ANY(:ids)"), {"ids": [m.id for m in turno]}
            )

    async def responder(
        self,
        conversa_id: UUID,
        mensagem_usuario_id: int,
        anteriores: list[Mensagem],
        pergunta: str,
        data_referencia: date,
        modo: str = "suporte",
    ) -> AsyncIterator[EventoChat]:
        yield Inicio(conversa_id, mensagem_usuario_id, data_referencia, modo)
        inicio = time.perf_counter()
        ctx = ContextoFerramentas(self._sm, self._embeddings, self._settings, data_referencia)
        filtro = FiltroCitacoes(
            lambda tid: tid in ctx.recuperados, lambda did: did in ctx.documentos
        )
        est = _Estado()
        situacao: dict[str, Any] = {}
        try:
            llm = self.verificar_llm()
            est.modelo = llm.nome
            dados = await self.dados_da_conversa(conversa_id)
            eventos = llm.responder(
                self.system_do_modo(modo, data_referencia, dados),
                [*anteriores, Mensagem("user", pergunta)],
                criar_ferramentas(ctx),
            )
            quebra_pendente = False
            async for ev in eventos:
                if isinstance(ev, TextoDelta):
                    pedaco = ev.texto
                    if quebra_pendente and pedaco.strip():
                        pedaco = "\n\n" + pedaco  # texto novo depois de uma busca: novo parágrafo
                        quebra_pendente = False
                    liberado, novas = filtro.alimentar(pedaco)
                    async for saida in self._saidas(liberado, novas, est, filtro):
                        yield saida
                elif isinstance(ev, FerramentaChamada):
                    est.ferramentas += 1
                    quebra_pendente = bool(est.texto)
                    yield FerramentaEvento(ev.nome, "chamada", entrada=ev.entrada)
                elif isinstance(ev, FerramentaResultado):
                    _anotar_ordem(est, ctx.recuperados)
                    yield FerramentaEvento(ev.nome, "resultado", ev.erro)
                elif isinstance(ev, Recusa):
                    situacao["recusa"] = ev.categoria or "sem categoria"
                    yield RecusaEvento(ev.categoria)
                elif isinstance(ev, Fim):
                    est.modelo = ev.modelo or est.modelo
                    est.uso = dict(ev.uso)
                    if ev.custo_usd is not None:
                        est.uso["custo_usd"] = ev.custo_usd
                    if ev.motivo:
                        est.uso["motivo"] = ev.motivo
            liberado, novas = filtro.finalizar()
            async for saida in self._saidas(liberado, novas, est, filtro):
                yield saida
        except Exception as exc:
            log.exception("turno do chat falhou (conversa %s)", conversa_id)
            situacao["erro"] = type(exc).__name__
            yield ErroEvento(_mensagem_de_erro(exc))
        except BaseException:
            situacao["interrompida"] = True  # cliente desconectou (cancelamento)
            raise
        finally:
            _anotar_ordem(est, ctx.recuperados)
            encaminhamento = avaliar_encaminhamento(
                filtro.encaminhar,
                "".join(est.texto),
                sum(1 for c in filtro.avaliadas.values() if c.valida),
                filtro.esclarecimento,
                bool(situacao),
            )
            uso = {
                **est.uso,
                **situacao,
                "latencia_ms": round((time.perf_counter() - inicio) * 1000),
                "ferramentas": est.ferramentas,
                "citacoes_invalidas": filtro.invalidas,
                "modo": modo,
                "encaminhamento": encaminhamento,
            }
            mid = await asyncio.shield(
                self._persistir(conversa_id, data_referencia, est, filtro, uso)
            )
            log.info(
                "turno: conversa=%s mensagem=%s modelo=%s latencia_ms=%s ferramentas=%d "
                "recuperados=%d citacoes_invalidas=%d",
                conversa_id,
                mid,
                est.modelo,
                uso["latencia_ms"],
                est.ferramentas,
                len(est.ordem_recuperados),
                filtro.invalidas,
            )
        validas = sum(1 for c in filtro.avaliadas.values() if c.valida)
        yield Final(mid, validas, filtro.invalidas, uso, encaminhamento, est.fontes)

    async def _saidas(
        self,
        liberado: str,
        novas: list[CitacaoAvaliada],
        est: _Estado,
        filtro: FiltroCitacoes,
    ) -> AsyncIterator[EventoChat]:
        # metadados do chip antes do texto que contém o marcador: a UI já tem o que exibir
        if novas:
            for t in await self._trechos([c.trecho_id for c in novas if c.trecho_id is not None]):
                est.fontes.append(_fonte(t, "trecho"))
                yield Citacao(t)
            docs = [c.documento_id for c in novas if c.documento_id is not None]
            for d in await self._documentos(docs):
                est.fontes.append(_fonte(d, "documento"))
                yield Citacao(d)
        for m in filtro.removidas_novas():
            yield CitacaoRemovida(m)
        if liberado:
            est.texto.append(liberado)
            yield Texto(liberado)

    async def _trechos(self, ids: list[int]) -> list[dict[str, Any]]:
        if not ids:
            return []
        async with self._sm() as s:
            linhas = (
                await s.execute(
                    text("""
                    SELECT t.id, d.identificador AS norma, d.tipo AS tipo_documento, d.versao,
                           t.caminho_hierarquico AS caminho, t.chave_dispositivo AS dispositivo,
                           t.tipo_trecho, left(t.texto, :n) AS texto,
                           t.vigencia_inicio, t.vigencia_fim, d.url_oficial
                    FROM trecho t JOIN documento_fonte d ON d.id = t.documento_id
                    WHERE t.id = ANY(CAST(:ids AS bigint[]))
                    """),
                    {"ids": ids, "n": MAX_TEXTO_CHIP},
                )
            ).all()
        por_id = {r.id: r for r in linhas}
        return [
            {
                "id": r.id,
                "norma": r.norma,
                "tipo_documento": r.tipo_documento,
                "versao": r.versao,
                "caminho": r.caminho,
                "dispositivo": r.dispositivo,
                "tipo_trecho": r.tipo_trecho,
                "texto": r.texto,
                "vigencia_inicio": r.vigencia_inicio.isoformat() if r.vigencia_inicio else None,
                "vigencia_fim": r.vigencia_fim.isoformat() if r.vigencia_fim else None,
                "url_oficial": r.url_oficial,
            }
            for i in ids
            if (r := por_id.get(i)) is not None
        ]

    async def _documentos(self, ids: list[int]) -> list[dict[str, Any]]:
        """Metadados do chip de `[[doc:ID]]`: a citação é do documento, não de um trecho."""
        if not ids:
            return []
        async with self._sm() as s:
            linhas = (await s.execute(text(SQL_DOCUMENTO_CHIP), {"ids": ids})).all()
        por_id = {r.id: r for r in linhas}
        return [meta_documento(r) for i in ids if (r := por_id.get(i)) is not None]

    async def _persistir(
        self,
        conversa_id: UUID,
        data_referencia: date,
        est: _Estado,
        filtro: FiltroCitacoes,
        uso: dict[str, Any],
    ) -> int:
        async with self._sm() as s, s.begin():
            mid: int = (
                await s.execute(
                    text("""INSERT INTO mensagem (conversa_id, papel, conteudo, data_referencia,
                                modelo, uso)
                            VALUES (:c, 'assistant', :t, :d, :m, CAST(:u AS jsonb))
                            RETURNING id"""),
                    {
                        "c": conversa_id,
                        "t": "".join(est.texto),
                        "d": data_referencia,
                        "m": est.modelo,
                        "u": _json(uso),
                    },
                )
            ).scalar_one()
            if est.ordem_recuperados:
                await s.execute(
                    text("""INSERT INTO recuperacao (mensagem_id, trecho_id, posicao, origem)
                            SELECT :m, t.id, :p, 'ferramenta' FROM trecho t WHERE t.id = :t"""),
                    [
                        {"m": mid, "t": tid, "p": i}
                        for i, tid in enumerate(est.ordem_recuperados, start=1)
                    ],
                )
            if filtro.avaliadas:
                ids = [c.trecho_id for c in filtro.avaliadas.values() if c.trecho_id is not None]
                existentes = set(
                    (
                        await s.execute(
                            text("SELECT id FROM trecho WHERE id = ANY(CAST(:i AS bigint[]))"),
                            {"i": ids},
                        )
                    ).scalars()
                )
                dids = [
                    c.documento_id for c in filtro.avaliadas.values() if c.documento_id is not None
                ]
                docs_existentes = set(
                    (
                        await s.execute(
                            text(
                                "SELECT id FROM documento_fonte"
                                " WHERE id = ANY(CAST(:i AS bigint[]))"
                            ),
                            {"i": dids},
                        )
                    ).scalars()
                )
                await s.execute(
                    text("""INSERT INTO citacao (mensagem_id, marcador, trecho_id, documento_id,
                                valida)
                            VALUES (:m, :k, :t, :d, :v)"""),
                    [
                        {
                            "m": mid,
                            "k": c.marcador[:200],
                            # ID inválido que existe na base fica registrado (auditoria)
                            "t": c.trecho_id if c.trecho_id in existentes else None,
                            "d": c.documento_id if c.documento_id in docs_existentes else None,
                            "v": c.valida,
                        }
                        for c in filtro.avaliadas.values()
                    ],
                )
        return mid


SQL_DOCUMENTO_CHIP = """
    SELECT id, tipo, identificador, versao, titulo, orgao, url_oficial, data_norma,
           data_publicacao, vigencia_inicio, vigencia_fim, status
    FROM documento_fonte WHERE id = ANY(CAST(:ids AS bigint[]))
"""


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def meta_documento(r: Any) -> dict[str, Any]:
    """Chip de documento: `tipo_citacao = "documento"`, com as datas que ele sustenta."""
    return {
        "tipo_citacao": "documento",
        "id": r.id,
        "norma": r.identificador,
        "tipo_documento": r.tipo,
        "versao": r.versao,
        "caminho": "dados do documento",
        "titulo": r.titulo,
        "orgao": r.orgao,
        "data_norma": _iso(r.data_norma),
        "data_publicacao": _iso(r.data_publicacao),
        "vigencia_inicio": _iso(r.vigencia_inicio),
        "vigencia_fim": _iso(r.vigencia_fim),
        "url_oficial": r.url_oficial,
    }


_RX_LIMITE = re.compile(r"hit your [\w -]*limit", re.IGNORECASE)
_RX_RENOVA = re.compile(r"resets? ([^·\n]{1,40})", re.IGNORECASE)


def _mensagem_de_erro(exc: BaseException) -> str:
    """Mensagem para o usuário. Limite de uso do plano é dito com clareza; o resto é genérico."""
    texto = str(exc)
    if _RX_LIMITE.search(texto):
        renova = _RX_RENOVA.search(texto)
        quando = f" Renova: {renova.group(1).strip()}." if renova else ""
        return (
            "O limite de uso do Claude desta instalação foi atingido, e o chat volta a "
            f"responder quando ele renovar.{quando}"
        )
    return "Não foi possível concluir a resposta. Tente de novo."


def _fonte(meta: dict[str, Any], tipo: str) -> dict[str, Any]:
    """Documento, versão e seção de uma citação válida (para a lista de fontes da resposta)."""
    return {
        "tipo": tipo,
        "id": meta["id"],
        "norma": meta["norma"],
        "tipo_documento": meta.get("tipo_documento"),
        "versao": meta["versao"],
        "secao": meta["caminho"],
        "url_oficial": meta["url_oficial"],
    }


def _anotar_ordem(est: _Estado, recuperados: set[int]) -> None:
    vistos = set(est.ordem_recuperados)
    est.ordem_recuperados.extend(sorted(recuperados - vistos))


def _titulo(pergunta: str) -> str:
    t = " ".join(pergunta.split())
    return t if len(t) <= 80 else t[:79] + "…"


def _json(dados: Any) -> str:
    return json.dumps(dados, ensure_ascii=False, default=str)
