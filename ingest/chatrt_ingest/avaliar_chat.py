"""Eval do LLM (item 5 da Fase 2; PROMPT.md, `make eval`; ADR 0021).

Cada pergunta do `eval/perguntas.yaml` passa pelo turno real do chat (`ServicoChat`, LLM do
`.env`, ferramentas na base). O turno grava `recuperacao` e `citacao`; o eval lê dali e mede:

- **recuperação**: algum trecho esperado (fontes resolvidas na data de referência) foi devolvido
  pelas ferramentas na interação;
- **acerto de citação**: algum trecho esperado foi citado (citação válida);
- **abstenção correta**: abstém quando `deve_abster` e só nesses casos;
- **citação alucinada**: marcador com ID não devolvido na interação. Falha grave: precisa ser zero
  (o `make eval` sai com erro);
- **sustentação** (ADR 0017, decisão 8): cada citação conferida contra o texto do trecho, a
  situação da regra ou os metadados do documento. Data derivada não sustenta;
- **frases sem citação** com número, data ou código.

Grava `docs/relatorios/eval-llm.md` e o bruto em `data/eval/llm-<data>.json` (fora do git).
As conversas do eval ficam na base com o título começando por "[eval]".
"""

from __future__ import annotations

import asyncio
import json
import re
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml
from app.chat.conferencia import (
    SQL_DOCUMENTOS,
    SQL_TEXTOS,
    SQL_VIGENCIAS,
    LinhaVigencia,
    conferir,
    meta_documento,
    sem_citacao,
)
from app.chat.orquestrador import ErroEvento, Final, ServicoChat, Texto, carregar_system
from app.config import get_settings
from app.db import criar_engine, criar_sessionmaker, url_sync
from app.embeddings import criar_provider
from app.llm import criar_llm
from sqlalchemy import Engine, create_engine, text

from chatrt_ingest.eval_conferir import resolver

# A resposta que se abstém DECLARA, logo no começo, que a base não cobre o assunto (prompt:
# "Quando a base não tiver fundamento, o assistente diz isso explicitamente"). Ressalvas no meio
# de uma resposta fundamentada ("a base não traz o texto da regra X") não são abstenção.
# Abstenção = declaração explícita de que não dá para responder ("Não consegui responder", "Não
# consigo informar essa alíquota, porque a base não traz…"). Resposta parcial que aponta uma lacuna
# ("Não dá para confirmar só pelo NCM, e a base não traz o abacavir") NÃO é abstenção.
_RX_ABSTENCAO = re.compile(
    r"\bnao (consigo|consegui|e possivel|foi possivel|tenho como|ha como) "
    r"(responder|informar|indicar|afirmar|dizer)"
    r"|\bfora d[ao] (base|escopo) d[ao] assistente"
)
INICIO_DA_RESPOSTA = 400  # caracteres onde a declaração de abstenção tem de aparecer
# Declarações de "não achei" também valem, desde que a resposta não comece com um veredito
# ("**Não.** … Não encontrei na base o texto do leiaute" é resposta com lacuna, não abstenção).
_RX_NAO_ACHEI = re.compile(
    r"\bnao consegui confirmar|\bnao encontrei na base (o|a|os|as) "
    r"|\ba base (que consultei |que uso )?nao (tem|traz|cobre) esse dado"
)
_RX_VEREDITO = re.compile(r"^\W*(sim|nao)\s*[.,:*]")


def _sem_acento(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn"
    )


def absteve(resposta: str) -> bool:
    inicio = _sem_acento(resposta[:INICIO_DA_RESPOSTA])
    if _RX_ABSTENCAO.search(inicio):
        return True
    return not _RX_VEREDITO.match(inicio) and bool(_RX_NAO_ACHEI.search(inicio))


@dataclass
class ResultadoLLM:
    id: str
    pergunta: str
    deve_abster: bool
    resposta: str = ""
    erro: str | None = None
    latencia_s: float = 0.0
    ferramentas: int = 0
    esperados: list[int] = field(default_factory=list)
    recuperados: list[int] = field(default_factory=list)
    citados: list[int] = field(default_factory=list)  # trechos citados (válidos)
    documentos_citados: list[int] = field(default_factory=list)
    citacoes_invalidas: int = 0
    absteve: bool = False
    sustenta: int = 0
    nao_sustenta: int = 0
    nao_verificavel: int = 0
    nao_sustentadas: list[str] = field(default_factory=list)
    sem_citacao: list[str] = field(default_factory=list)

    # pergunta que não rodou (erro do LLM, limite de uso) fica fora das métricas: "não avaliada"
    @property
    def recuperacao_ok(self) -> bool | None:
        if self.erro or self.deve_abster:
            return None
        return bool(set(self.esperados) & set(self.recuperados))

    @property
    def citacao_ok(self) -> bool | None:
        if self.erro or self.deve_abster:
            return None
        return bool(set(self.esperados) & set(self.citados))

    @property
    def abstencao_ok(self) -> bool | None:
        return None if self.erro else self.absteve == self.deve_abster


def _conferencia(eng: Engine, r: ResultadoLLM, data_ref: date) -> None:
    ids = sorted({int(x) for x in re.findall(r"\[\[fonte:(\d+)\]\]", r.resposta)})
    dids = sorted({int(x) for x in re.findall(r"\[\[doc:(\d+)\]\]", r.resposta)})
    with eng.connect() as c:
        linhas_texto = c.execute(text(SQL_TEXTOS), {"ids": ids}).all()
        textos = {x.id: x.texto for x in linhas_texto}
        datas_trecho = {
            x.id: frozenset(d for d in (x.vigencia_inicio, x.vigencia_fim) if d)
            for x in linhas_texto
        }
        vig: dict[int, list[LinhaVigencia]] = {}
        for x in c.execute(text(SQL_VIGENCIAS), {"ids": ids}):
            vig.setdefault(x.trecho_id, []).append(
                LinhaVigencia(
                    x.crt, x.modelo, x.situacao, x.vigencia_inicio, x.vigencia_fim, x.nota
                )
            )
        docs = {x.id: meta_documento(x) for x in c.execute(text(SQL_DOCUMENTOS), {"ids": dids})}
    r.sustenta = r.nao_sustenta = r.nao_verificavel = 0
    r.nao_sustentadas = []
    for cf in conferir(r.resposta, textos, vig, data_ref, docs, datas_trecho):
        if cf.veredito == "sustenta":
            r.sustenta += 1
        elif cf.veredito == "nao_sustenta":
            r.nao_sustenta += 1
            r.nao_sustentadas.append(
                f"[{cf.tipo}:{cf.trecho_id}] {cf.afirmacao[:140]} (falta: {', '.join(cf.ausentes)})"
            )
        else:
            r.nao_verificavel += 1
    r.sem_citacao = sem_citacao(r.resposta)


async def _rodar(perguntas: list[dict[str, Any]], eng_sync: Engine) -> list[ResultadoLLM]:
    s = get_settings()
    eng = criar_engine(s.database_url)
    sm = criar_sessionmaker(eng)
    servico = ServicoChat(sm, criar_provider(s), s, lambda: criar_llm(s), carregar_system(s))
    servico.verificar_llm()
    resultados: list[ResultadoLLM] = []
    try:
        for p in perguntas:
            data_ref = p["data_referencia"]
            r = ResultadoLLM(p["id"], p["pergunta"], bool(p.get("deve_abster")))
            for fonte in p.get("fontes_esperadas") or []:
                r.esperados += resolver(eng_sync, fonte, data_ref).trechos
            t0 = time.perf_counter()
            cid, mid, ant = await servico.abrir(p["pergunta"], data_ref, None)
            final: Final | None = None
            partes: list[str] = []
            async for ev in servico.responder(cid, mid, ant, p["pergunta"], data_ref):
                if isinstance(ev, Texto):
                    partes.append(ev.texto)
                elif isinstance(ev, ErroEvento):
                    r.erro = ev.mensagem
                elif isinstance(ev, Final):
                    final = ev
            r.latencia_s = round(time.perf_counter() - t0, 1)
            r.resposta = "".join(partes)
            r.absteve = absteve(r.resposta)
            with eng_sync.begin() as c:
                c.execute(
                    text("UPDATE conversa SET titulo = :t WHERE id = :c"),
                    {"t": f"[eval {p['id']}] {p['pergunta']}"[:200], "c": cid},
                )
                if final and final.mensagem_id:
                    r.recuperados = list(
                        c.execute(
                            text("SELECT trecho_id FROM recuperacao WHERE mensagem_id = :m"),
                            {"m": final.mensagem_id},
                        ).scalars()
                    )
                    for x in c.execute(
                        text("""SELECT trecho_id, documento_id FROM citacao
                                WHERE mensagem_id = :m AND valida"""),
                        {"m": final.mensagem_id},
                    ):
                        if x.trecho_id:
                            r.citados.append(x.trecho_id)
                        if x.documento_id:
                            r.documentos_citados.append(x.documento_id)
            if final:
                r.citacoes_invalidas = final.citacoes_invalidas
                r.ferramentas = int(final.uso.get("ferramentas", 0))
            _conferencia(eng_sync, r, data_ref)
            print(
                f"{r.id}: {r.latencia_s}s rec={r.recuperacao_ok} cit={r.citacao_ok} "
                f"abst={r.absteve}/{r.deve_abster} invalidas={r.citacoes_invalidas} "
                f"sustenta={r.sustenta} nao_sustenta={r.nao_sustenta}",
                flush=True,
            )
            resultados.append(r)
    finally:
        await eng.dispose()
    return resultados


def _taxa(valores: list[bool | None]) -> str:
    v = [x for x in valores if x is not None]
    return f"{sum(v) / len(v):.2f} ({sum(v)}/{len(v)})" if v else "—"


def relatorio(resultados: list[ResultadoLLM], modelo: str, quando: datetime) -> str:
    invalidas = sum(r.citacoes_invalidas for r in resultados)
    com_erro = [r.id for r in resultados if r.erro]
    sust = sum(r.sustenta for r in resultados)
    nsust = sum(r.nao_sustenta for r in resultados)
    linhas = [
        "# Eval do LLM",
        "",
        f"Gerado por `python -m chatrt_ingest avaliar-chat` em {quando:%d/%m/%Y %H:%M}, modelo "
        f"`{modelo}`, {len(resultados)} perguntas. Métricas em `eval/README.md` e no ADR 0021.",
        "",
        "| métrica | valor |",
        "|---|---:|",
        f"| recuperação (fonte esperada devolvida pelas ferramentas) | "
        f"{_taxa([r.recuperacao_ok for r in resultados])} |",
        f"| acerto de citação (fonte esperada citada) | "
        f"{_taxa([r.citacao_ok for r in resultados])} |",
        f"| abstenção correta | {_taxa([r.abstencao_ok for r in resultados])} |",
        f"| **citações alucinadas (precisa ser 0)** | **{invalidas}** |",
        f"| citações sustentadas / conferíveis | "
        f"{sust / (sust + nsust):.2f} ({sust}/{sust + nsust}) |"
        if sust + nsust
        else "| citações sustentadas / conferíveis | — |",
        f"| citações não conferíveis (sem número, data ou código) | "
        f"{sum(r.nao_verificavel for r in resultados)} |",
        f"| frases com número, data ou código sem citação | "
        f"{sum(len(r.sem_citacao) for r in resultados)} |",
        f"| perguntas não avaliadas (erro do LLM) | {len(com_erro)}"
        f"{': ' + ', '.join(com_erro) if com_erro else ''} |",
        "",
        "## Por pergunta",
        "",
        "| id | rec. | cit. | abstenção (fez/esperada) | inválidas | sust. | não sust. | sem cit. "
        "| s |",
        "|---|:-:|:-:|:-:|---:|---:|---:|---:|---:|",
    ]

    def m(v: bool | None) -> str:
        return "—" if v is None else ("✅" if v else "❌")

    linhas[2] += " Perguntas com erro do LLM ficam fora das métricas (não avaliadas)."

    for r in resultados:
        linhas.append(
            f"| {r.id} | {m(r.recuperacao_ok)} | {m(r.citacao_ok)} | "
            f"{'sim' if r.absteve else 'não'}/{'sim' if r.deve_abster else 'não'} "
            f"{m(r.abstencao_ok)} | {r.citacoes_invalidas} | {r.sustenta} | {r.nao_sustenta} | "
            f"{len(r.sem_citacao)} | {r.latencia_s} |"
        )
    problemas = [r for r in resultados if r.nao_sustentadas or r.erro or r.citacoes_invalidas]
    if problemas:
        linhas += ["", "## Citações não sustentadas, inválidas e erros", ""]
        for r in problemas:
            linhas.append(f"**{r.id}**: {r.pergunta}")
            if r.erro:
                linhas.append(f"- erro: {r.erro}")
            if r.citacoes_invalidas:
                linhas.append(f"- {r.citacoes_invalidas} citação(ões) inválida(s) removida(s)")
            linhas += [f"- {x}" for x in r.nao_sustentadas]
            linhas.append("")
    return "\n".join(linhas) + "\n"


_CAMPOS = {f for f in ResultadoLLM.__dataclass_fields__}


def _do_bruto(arquivo: Path) -> dict[str, ResultadoLLM]:
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    return {d["id"]: ResultadoLLM(**{k: v for k, v in d.items() if k in _CAMPOS}) for d in dados}


def avaliar(
    arquivo: Path, ids: list[str] | None = None, reaproveitar: Path | None = None
) -> tuple[str, list[ResultadoLLM]]:
    """Roda o eval. Com `reaproveitar` (um bruto anterior), as perguntas que já têm resposta sem
    erro não chamam o LLM de novo: só a conferência é refeita; as que deram erro rodam de novo."""
    s = get_settings()
    perguntas = yaml.safe_load(arquivo.read_text(encoding="utf-8"))["perguntas"]
    if ids:
        perguntas = [p for p in perguntas if p["id"] in ids]
    anteriores = _do_bruto(reaproveitar) if reaproveitar else {}
    eng_sync = create_engine(url_sync(s.database_url))
    try:
        refazer = [p for p in perguntas if p["id"] not in anteriores or anteriores[p["id"]].erro]
        novos = {r.id: r for r in asyncio.run(_rodar(refazer, eng_sync))} if refazer else {}
        resultados = []
        for p in perguntas:
            if p["id"] in novos:
                resultados.append(novos[p["id"]])
                continue
            r = anteriores[p["id"]]
            r.absteve = absteve(r.resposta)
            _conferencia(eng_sync, r, p["data_referencia"])
            resultados.append(r)
    finally:
        eng_sync.dispose()
    quando = datetime.now()
    bruto = Path("data/eval") / f"llm-{quando:%Y%m%d-%H%M}.json"
    bruto.parent.mkdir(parents=True, exist_ok=True)
    bruto.write_text(
        json.dumps(
            [
                asdict(r)
                | {
                    "recuperacao_ok": r.recuperacao_ok,
                    "citacao_ok": r.citacao_ok,
                    "abstencao_ok": r.abstencao_ok,
                }
                for r in resultados
            ],
            ensure_ascii=False,
            indent=1,
            default=str,
        ),
        encoding="utf-8",
    )
    return relatorio(resultados, s.llm_model, quando), resultados
