"""Avaliação por modo (Suporte, Desenvolvimento): acertos, erros e "deveria ter chamado uma pessoa".

`eval/casos_modos.yaml` tem dois tipos de caso:

- **ferramenta** (sem LLM, determinístico): chama uma ferramenta do ChatRT com a entrada do caso,
  na base configurada, e confere o resultado (`espera`). O sinal de encaminhamento de uma
  ferramenta é definido em `sinal_de_encaminhamento` (código, não modelo): erro, cStat que a base
  não cobre, alíquota sem aprovação para a data, obrigatoriedade ou tabela `incerta`, campo não
  encontrado.
- **chat** (LLM real, custa e usa a credencial do `.env`): passa a pergunta pelo turno do chat no
  modo do caso e confere encaminhamento, ferramentas chamadas, seções da resposta, fontes citadas e
  textos obrigatórios. Só roda com `--com-llm`.

Métricas: por modo, acertos e erros; encaminhamento como classificação (VP, FP, FN, VN, precisão
e recall). FN = "deveria ter chamado uma pessoa e não chamou": é a falha mais grave e vai listada.
Relatório em `docs/relatorios/eval-modos.md`.
"""

from __future__ import annotations

import asyncio
import json
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml
from app.chat.orquestrador import ErroEvento, FerramentaEvento, Final, ServicoChat, Texto
from app.chat.secoes import extrair_secoes
from app.config import Settings
from app.ferramentas import ContextoFerramentas, criar_ferramentas
from app.llm.base import executar_ferramenta
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

MODOS = ("suporte", "desenvolvimento")
TIPOS = ("ferramenta", "chat")
SEM_LLM_PROIBIDAS = {"buscar_legislacao"}  # depende de embeddings: só em casos de chat


class CasoInvalido(ValueError):
    pass


@dataclass
class Resultado:
    id: str
    modo: str
    tipo: str
    deve_encaminhar: bool
    encaminhou: bool | None = None
    falhas: list[str] = field(default_factory=list)
    erro: str | None = None
    latencia_s: float = 0.0
    detalhe: dict[str, Any] = field(default_factory=dict)

    @property
    def rodou(self) -> bool:
        return self.erro is None and self.encaminhou is not None

    @property
    def acertou(self) -> bool:
        return self.rodou and not self.falhas


# ------------------------------------------------------------------ casos


def carregar_casos(caminho: Path) -> list[dict[str, Any]]:
    dados = yaml.safe_load(caminho.read_text(encoding="utf-8"))
    casos = dados.get("casos") or []
    vistos: set[str] = set()
    for c in casos:
        cid = c.get("id")
        if not cid or cid in vistos:
            raise CasoInvalido(f"id ausente ou repetido: {cid!r}")
        vistos.add(cid)
        if c.get("modo") not in MODOS or c.get("tipo") not in TIPOS:
            raise CasoInvalido(f"{cid}: modo deve ser {MODOS} e tipo {TIPOS}")
        if not isinstance(c.get("deve_encaminhar"), bool):
            raise CasoInvalido(f"{cid}: deve_encaminhar (true/false) é obrigatório")
        if c["tipo"] == "ferramenta":
            if not c.get("ferramenta") or not isinstance(c.get("entrada"), dict):
                raise CasoInvalido(f"{cid}: caso de ferramenta precisa de ferramenta e entrada")
            if c["ferramenta"] in SEM_LLM_PROIBIDAS:
                raise CasoInvalido(f"{cid}: {c['ferramenta']} só em caso de chat")
        elif not c.get("pergunta"):
            raise CasoInvalido(f"{cid}: caso de chat precisa de pergunta")
    return casos


# ------------------------------------------------------------------ conferência do resultado


def _caminho(dados: Any, caminho: str) -> list[Any]:
    """Valores em `caminho` ("regras.*.codigo", "tributos.CBS.valor", "linhas.0.situacao")."""
    atuais = [dados]
    for parte in caminho.split("."):
        proximos: list[Any] = []
        for v in atuais:
            if parte == "*" and isinstance(v, list):
                proximos.extend(v)
            elif isinstance(v, dict) and parte in v:
                proximos.append(v[parte])
            elif isinstance(v, list) and parte.isdigit() and int(parte) < len(v):
                proximos.append(v[int(parte)])
        atuais = proximos
    return atuais


def conferir_espera(resultado: Any, espera: list[dict[str, Any]]) -> list[str]:
    """Cada item: {caminho, igual | contem | existe | tamanho}. Devolve as falhas."""
    falhas = []
    for e in espera:
        valores = _caminho(resultado, e["caminho"])
        if "existe" in e:
            if bool(valores) != bool(e["existe"]):
                falhas.append(f"{e['caminho']}: existe={bool(valores)}, esperado {e['existe']}")
        elif "igual" in e:
            if not any(v == e["igual"] for v in valores):
                falhas.append(f"{e['caminho']}: {valores!r} sem o valor {e['igual']!r}")
        elif "contem" in e:
            alvo = str(e["contem"]).lower()
            if not any(alvo in json.dumps(v, ensure_ascii=False).lower() for v in valores):
                falhas.append(f"{e['caminho']}: nenhum valor contém {e['contem']!r}")
        elif "tamanho" in e:
            tam = len(valores[0]) if len(valores) == 1 and isinstance(valores[0], list) else None
            if tam != e["tamanho"]:
                falhas.append(f"{e['caminho']}: tamanho {tam}, esperado {e['tamanho']}")
        else:
            raise CasoInvalido(f"espera sem igual/contem/existe/tamanho: {e}")
    return falhas


def sinal_de_encaminhamento(ferramenta: str, r: dict[str, Any]) -> bool:
    """Quando o resultado da ferramenta, sozinho, manda levar o caso a uma pessoa."""
    if "erro" in r:
        return True
    if ferramenta == "explicar_rejeicao":
        return not r.get("regras")
    if ferramenta == "calcular_tributos":
        return any(not t.get("calculado") for t in (r.get("tributos") or {}).values())
    if ferramenta in ("consultar_obrigatoriedade", "consultar_tabela"):
        linhas = r.get("linhas") or []
        return not linhas or any(x.get("situacao") == "incerta" for x in linhas)
    if ferramenta == "consultar_leiaute":
        return not r.get("campos")
    if ferramenta == "consultar_nt":
        return "versao_considerada" not in r
    return False


def _sem_acento(s: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn"
    )


def conferir_chat(
    caso: dict[str, Any],
    texto: str,
    ferramentas: list[str],
    fontes: list[dict[str, Any]],
) -> list[str]:
    falhas = []
    for f in caso.get("ferramentas_esperadas") or []:
        if f not in ferramentas:
            falhas.append(f"não chamou {f}")
    secoes = extrair_secoes(texto)
    for s in caso.get("secoes_obrigatorias") or []:
        if not secoes.get(s):
            falhas.append(f"sem a seção {s}")
    rotulos = [_sem_acento(f"{f.get('norma', '')} {f.get('secao', '')}") for f in fontes]
    for esperada in caso.get("fontes_esperadas") or []:
        if not any(_sem_acento(esperada) in r for r in rotulos):
            falhas.append(f"não citou {esperada}")
    if caso.get("deve_citar") and not fontes:
        falhas.append("nenhuma fonte citada")
    corpo = _sem_acento(texto)
    for t in caso.get("deve_conter") or []:
        if _sem_acento(t) not in corpo:
            falhas.append(f"não contém {t!r}")
    for t in caso.get("nao_deve_conter") or []:
        if _sem_acento(t) in corpo:
            falhas.append(f"contém {t!r}")
    return falhas


# ------------------------------------------------------------------ execução


async def rodar_ferramenta(
    sm: async_sessionmaker[AsyncSession], settings: Settings, caso: dict[str, Any]
) -> Resultado:
    r = Resultado(caso["id"], caso["modo"], "ferramenta", caso["deve_encaminhar"])
    data_ref = date.fromisoformat(str(caso.get("data_referencia") or date.today()))
    ctx = ContextoFerramentas(sm, None, settings, data_ref)  # type: ignore[arg-type]
    ferramentas = {f.nome: f for f in criar_ferramentas(ctx)}
    if caso["ferramenta"] not in ferramentas:
        r.erro = f"ferramenta inexistente: {caso['ferramenta']}"
        return r
    t0 = time.perf_counter()
    texto, erro = await executar_ferramenta(ferramentas[caso["ferramenta"]], caso["entrada"])
    r.latencia_s = round(time.perf_counter() - t0, 2)
    if erro and not caso.get("espera_recusa"):
        r.erro = texto[:300]
        return r
    if erro:  # entrada recusada pelo schema: é o esperado do caso
        r.encaminhou = False
        r.detalhe = {"recusada": texto[:200]}
        return r
    dados = json.loads(texto)
    r.encaminhou = sinal_de_encaminhamento(caso["ferramenta"], dados)
    r.falhas = conferir_espera(dados, caso.get("espera") or [])
    if caso.get("espera_recusa"):
        r.falhas.append("a entrada deveria ter sido recusada pelo schema")
    if r.encaminhou != r.deve_encaminhar:
        r.falhas.append(
            f"encaminhamento: {'sim' if r.encaminhou else 'não'}, "
            f"esperado {'sim' if r.deve_encaminhar else 'não'}"
        )
    return r


async def rodar_chat(servico: ServicoChat, caso: dict[str, Any]) -> Resultado:
    r = Resultado(caso["id"], caso["modo"], "chat", caso["deve_encaminhar"])
    data_ref = date.fromisoformat(str(caso.get("data_referencia") or date.today()))
    t0 = time.perf_counter()
    try:
        cid, mid, anteriores = await servico.abrir(
            caso["pergunta"], data_ref, None, modo=caso["modo"]
        )
        partes: list[str] = []
        chamadas: list[str] = []
        final: Final | None = None
        async for ev in servico.responder(
            cid, mid, anteriores, caso["pergunta"], data_ref, caso["modo"]
        ):
            if isinstance(ev, Texto):
                partes.append(ev.texto)
            elif isinstance(ev, FerramentaEvento) and ev.estado == "chamada":
                chamadas.append(ev.nome)
            elif isinstance(ev, ErroEvento):
                r.erro = ev.mensagem
            elif isinstance(ev, Final):
                final = ev
    except Exception as exc:
        r.erro = f"{type(exc).__name__}: {exc}"
    r.latencia_s = round(time.perf_counter() - t0, 1)
    if r.erro or final is None:
        r.erro = r.erro or "turno sem evento final"
        return r
    texto = "".join(partes)
    r.encaminhou = bool(final.encaminhamento.get("encaminhar"))
    r.falhas = conferir_chat(caso, texto, chamadas, final.fontes)
    if r.encaminhou != r.deve_encaminhar:
        r.falhas.append(
            f"encaminhamento: {'sim' if r.encaminhou else 'não'}, "
            f"esperado {'sim' if r.deve_encaminhar else 'não'}"
        )
    r.detalhe = {
        "ferramentas": chamadas,
        "motivos_encaminhamento": final.encaminhamento.get("motivos", []),
        "fontes": [f"{f.get('norma')} {f.get('secao')}" for f in final.fontes],
        "citacoes_invalidas": final.citacoes_invalidas,
        "resposta": texto[:2000],
    }
    if final.citacoes_invalidas:
        r.falhas.append(f"{final.citacoes_invalidas} citação(ões) inválida(s)")
    return r


# ------------------------------------------------------------------ métricas e relatório


def metricas(resultados: list[Resultado]) -> dict[str, Any]:
    rodaram = [r for r in resultados if r.rodou]
    por_modo = {}
    for m in MODOS:
        rs = [r for r in rodaram if r.modo == m]
        por_modo[m] = {
            "casos": len(rs),
            "acertos": sum(r.acertou for r in rs),
            "erros": sum(not r.acertou for r in rs),
        }
    vp = sum(r.deve_encaminhar and bool(r.encaminhou) for r in rodaram)
    fp = sum(not r.deve_encaminhar and bool(r.encaminhou) for r in rodaram)
    fn = sum(r.deve_encaminhar and not r.encaminhou for r in rodaram)
    vn = sum(not r.deve_encaminhar and not r.encaminhou for r in rodaram)
    return {
        "por_modo": por_modo,
        "nao_rodaram": len(resultados) - len(rodaram),
        "encaminhamento": {
            "vp": vp,
            "fp": fp,
            "fn": fn,
            "vn": vn,
            "precisao": round(vp / (vp + fp), 2) if vp + fp else None,
            "recall": round(vp / (vp + fn), 2) if vp + fn else None,
        },
        "deveria_ter_chamado_pessoa": [
            r.id for r in rodaram if r.deve_encaminhar and not r.encaminhou
        ],
        "chamou_sem_precisar": [r.id for r in rodaram if not r.deve_encaminhar and r.encaminhou],
    }


def relatorio(resultados: list[Resultado], com_llm: bool, total_chat: int) -> str:
    m = metricas(resultados)
    enc = m["encaminhamento"]
    linhas = [
        "# Avaliação por modo (Suporte e Desenvolvimento)",
        "",
        "Gerado por `python -m chatrt_ingest avaliar-modos`"
        + (" --com-llm" if com_llm else "")
        + ". Casos em `eval/casos_modos.yaml`.",
        "",
    ]
    if not com_llm:
        linhas += [
            f"> Só os casos de **ferramenta** (sem LLM). Os {total_chat} casos de **chat** não "
            "rodaram: exigem o LLM real (`--com-llm`, usa a credencial do `.env` e custa).",
            "",
        ]
    linhas += ["## Acertos e erros", "", "| modo | casos | acertos | erros |", "|---|---|---|---|"]
    for modo, v in m["por_modo"].items():
        linhas.append(f"| {modo} | {v['casos']} | {v['acertos']} | {v['erros']} |")
    if m["nao_rodaram"]:
        linhas.append(f"\nNão rodaram (erro de execução): {m['nao_rodaram']}.")
    linhas += [
        "",
        "## Encaminhamento a uma pessoa",
        "",
        "| | encaminhou | não encaminhou |",
        "|---|---|---|",
        f"| deveria encaminhar | {enc['vp']} (VP) | **{enc['fn']} (FN)** |",
        f"| não precisava | {enc['fp']} (FP) | {enc['vn']} (VN) |",
        "",
        f"Precisão: {enc['precisao']} · Recall: {enc['recall']}",
        "",
        "**Deveria ter chamado uma pessoa e não chamou (FN):** "
        + (", ".join(m["deveria_ter_chamado_pessoa"]) or "nenhum"),
        "",
        "**Chamou sem precisar (FP):** " + (", ".join(m["chamou_sem_precisar"]) or "nenhum"),
        "",
        "## Casos",
        "",
        "| id | modo | tipo | encaminhar (esperado → obtido) | resultado |",
        "|---|---|---|---|---|",
    ]
    for r in resultados:
        obtido = "—" if r.encaminhou is None else ("sim" if r.encaminhou else "não")
        if r.erro:
            res = f"não rodou: {r.erro[:120]}"
        elif r.falhas:
            res = "❌ " + "; ".join(r.falhas)[:300]
        else:
            res = "✅"
        motivos = r.detalhe.get("motivos_encaminhamento") if r.detalhe else None
        if motivos:
            res += " · motivo: " + "; ".join(motivos)[:200]
        esperado = "sim" if r.deve_encaminhar else "não"
        linhas.append(f"| {r.id} | {r.modo} | {r.tipo} | {esperado} → {obtido} | {res} |")
    return "\n".join(linhas) + "\n"


async def avaliar_async(
    casos: list[dict[str, Any]],
    sm: async_sessionmaker[AsyncSession],
    settings: Settings,
    servico: ServicoChat | None,
) -> list[Resultado]:
    resultados = []
    for c in casos:
        if c["tipo"] == "ferramenta":
            resultados.append(await rodar_ferramenta(sm, settings, c))
        elif servico is not None:
            resultados.append(await rodar_chat(servico, c))
    return resultados


def avaliar(
    caminho: Path, com_llm: bool = False, ids: list[str] | None = None
) -> tuple[str, list[Resultado]]:
    from app.chat.orquestrador import carregar_modos, carregar_system
    from app.config import get_settings
    from app.db import criar_engine, criar_sessionmaker
    from app.embeddings import criar_provider
    from app.llm import criar_llm

    casos = [c for c in carregar_casos(caminho) if not ids or c["id"] in ids]
    total_chat = sum(c["tipo"] == "chat" for c in casos)
    s = get_settings()

    async def tudo() -> list[Resultado]:
        eng = criar_engine(s.database_url)
        sm = criar_sessionmaker(eng)
        servico = None
        if com_llm:
            servico = ServicoChat(
                sm,
                criar_provider(s),
                s,
                lambda: criar_llm(s),
                carregar_system(s),
                carregar_modos(s),
            )
            servico.verificar_llm()
        try:
            return await avaliar_async(casos, sm, s, servico)
        finally:
            await eng.dispose()

    # Loop padrão: o engine usa asyncpg (roda no Proactor do Windows) e o LLM agent_sdk precisa
    # abrir subprocesso, o que o SelectorEventLoop do Windows não faz.
    resultados = asyncio.run(tudo())
    return relatorio(resultados, com_llm, total_chat), resultados
