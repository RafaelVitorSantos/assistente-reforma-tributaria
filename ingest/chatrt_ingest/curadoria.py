"""Curadoria automática do coletor (ADR 0026): NT nova e aviso do Portal DF-e sem curadoria manual.

O coletor achava a novidade e parava ("curadoria pendente") até o mantenedor configurar
`FONTES_NT` ou o `efeitos.yaml` e publicar uma versão. Agora o próprio ChatRT resolve:

1. **duas leituras independentes**: o LLM lê a fonte oficial duas vezes, em conversas separadas (a
   segunda não vê a primeira), e responde pela ferramenta `registrar_leitura`, com schema;
2. **conferência**: as duas leituras têm de concordar, e cada citação, número de NT, versão e data
   tem de estar literalmente no texto oficial;
3. **veredito**: tudo bate → `aceita` (aplicada como definitiva, sem confirmação humana); não bate →
   `incerta` (aplicada, mas as regras afetadas ficam `incerta`: atenção, nunca rejeição);
   as duas leituras dizem que a NT não trata da reforma na NF-e/NFC-e → `fora_do_escopo`.

Só o que é decisão vai para o LLM. Na NT: escopo, CRTs e se as datas vêm do histórico (`secoes`, NT
sem regras, sai do leitor de PDF). No aviso: as versões de NT adiadas e as datas.
Sem credencial do Claude, nada muda: o item continua na curadoria pendente.
"""

from __future__ import annotations

import asyncio
import io
import json
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from app.chat.conferencia import _data_presente
from app.chat.orquestrador import dir_prompts
from app.config import Settings, get_settings, recarregar_do_arquivo
from app.llm import criar_llm
from app.llm.base import ErroLLM, Ferramenta, LLMProvider, Mensagem, Recusa
from sqlalchemy import Engine, text

TODOS_CRTS = [1, 2, 3, 4]
MAX_CARACTERES_NT = 60_000  # o começo da NT (objetivo, escopo, histórico, cronograma)
_DATA = {"type": ["string", "null"], "pattern": r"^\d{2}/\d{2}/\d{4}$"}
_CITACAO = {"type": "string", "maxLength": 400}

SCHEMA_NT: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": [
        "escopo_reforma",
        "escopo_citacao",
        "crts",
        "crts_citacao",
        "datas_no_historico",
        "datas_citacao",
    ],
    "properties": {
        "escopo_reforma": {"type": "boolean"},
        "escopo_citacao": _CITACAO,
        "crts": {
            "type": "array",
            "items": {"type": "integer", "enum": TODOS_CRTS},
            "minItems": 1,
            "uniqueItems": True,
        },
        "crts_citacao": _CITACAO,
        "datas_no_historico": {"type": "boolean"},
        "datas_citacao": _CITACAO,
    },
}

SCHEMA_AVISO: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["afeta_nfe", "efeitos"],
    "properties": {
        "afeta_nfe": {"type": "boolean"},
        "efeitos": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["nt", "versao", "efeito", "de", "para", "citacao"],
                "properties": {
                    "nt": {"type": "string", "pattern": r"^NT \d{4}\.\d{3}$"},
                    "versao": {"type": "string", "pattern": r"^\d+\.\d+[a-z]?$"},
                    "efeito": {"enum": ["adia", "suspende"]},
                    "de": _DATA,
                    "para": _DATA,
                    "citacao": _CITACAO,
                },
            },
        },
    },
}


@dataclass
class Veredito:
    veredito: str  # aceita | incerta | fora_do_escopo
    motivos: list[str] = field(default_factory=list)
    aplicado: dict[str, Any] = field(default_factory=dict)

    @property
    def motivo(self) -> str | None:
        return "; ".join(self.motivos) or None


# ---------------------------------------------------------------- LLM


def credencial_disponivel(settings: Settings) -> bool:
    if settings.llm_provider == "api":
        return settings.anthropic_api_key is not None
    return settings.claude_code_oauth_token is not None


async def _ler(
    llm: LLMProvider, system: str, conteudo: str, schema: dict[str, Any]
) -> dict[str, Any]:
    """Uma leitura: conversa nova, uma ferramenta com schema; a entrada dela é a leitura."""
    leitura: dict[str, Any] = {}

    async def registrar(entrada: dict[str, Any]) -> str:
        leitura.clear()
        leitura.update(entrada)
        return "registrado"

    ferramenta = Ferramenta(
        "registrar_leitura", "Registra a leitura da fonte oficial.", schema, registrar
    )
    async for ev in llm.responder(system, [Mensagem("user", conteudo)], [ferramenta]):
        if isinstance(ev, Recusa):
            raise ErroLLM(f"o modelo recusou a leitura ({ev.categoria})")
    if not leitura:
        raise ErroLLM("o modelo não registrou a leitura")
    return leitura


def duas_leituras(
    llm: LLMProvider, prompt: str, conteudo: str, schema: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Duas conversas separadas: a segunda não vê a primeira (revalidação independente)."""
    system = (dir_prompts(get_settings()) / prompt).read_text(encoding="utf-8")
    return (
        asyncio.run(_ler(llm, system, conteudo, schema)),
        asyncio.run(_ler(llm, system, conteudo, schema)),
    )


# ---------------------------------------------------------------- conferência


def _normalizar(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).replace("\u00ad", "")
    s = re.sub(r"[\u2018\u2019\u201a\u2032]", "'", s)
    s = re.sub(r"[\u201c\u201d\u201e\u2033]", '"', s)
    s = re.sub(r"[\u2010-\u2015\u2212]", "-", s)
    s = re.sub(r"-\s*\n\s*", "", s)  # hifenização de fim de linha do PDF
    return re.sub(r"\s+", " ", s).strip().casefold()


def citacao_no_texto(citacao: str, texto: str, minimo: int = 15) -> bool:
    c = _normalizar(citacao)
    return len(c) >= minimo and c in _normalizar(texto)


def _versao_no_texto(versao: str, texto: str) -> bool:
    return re.search(rf"(?<![\d.]){re.escape(versao)}(?![\d])", texto) is not None


def conferir_nt(l1: dict[str, Any], l2: dict[str, Any], texto: str) -> Veredito:
    v = Veredito("aceita")
    for campo in ("escopo_reforma", "datas_no_historico"):
        if l1[campo] != l2[campo]:
            v.motivos.append(f"as leituras divergem em {campo}")
    if sorted(l1["crts"]) != sorted(l2["crts"]):
        v.motivos.append("as leituras divergem nos CRTs")
    for i, leitura in enumerate((l1, l2), 1):
        exigidas = ["escopo_citacao", "datas_citacao"]
        if sorted(leitura["crts"]) != TODOS_CRTS:
            exigidas.append("crts_citacao")  # restrição de regime precisa de texto que a diga
        for c in exigidas:
            if not citacao_no_texto(leitura[c], texto):
                v.motivos.append(f"leitura {i}: {c} não está no texto da NT")
    if v.motivos:
        v.veredito = "incerta"
    elif not l1["escopo_reforma"]:
        v.veredito = "fora_do_escopo"
        return v
    aceita = v.veredito == "aceita"
    v.aplicado = {
        "escopo": "nfe",
        # incerta: todos os regimes e as regras em atenção, até alguém conferir
        "crts": sorted(l1["crts"]) if aceita else TODOS_CRTS,
        "historico": bool(l1["datas_no_historico"]),
        "incerta": not aceita,
    }
    return v


def _chave_efeito(e: dict[str, Any]) -> tuple[Any, ...]:
    return (e["nt"], e["versao"], e["efeito"], e["de"], e["para"])


def conferir_aviso(l1: dict[str, Any], l2: dict[str, Any], texto: str) -> Veredito:
    v = Veredito("aceita")
    if l1["afeta_nfe"] != l2["afeta_nfe"]:
        v.motivos.append("as leituras divergem sobre o aviso afetar a NF-e/NFC-e")
    if sorted(map(_chave_efeito, l1["efeitos"])) != sorted(map(_chave_efeito, l2["efeitos"])):
        v.motivos.append("as leituras divergem nos efeitos")
    for i, leitura in enumerate((l1, l2), 1):
        for e in leitura["efeitos"]:
            onde = f"leitura {i}, {e['nt']} v{e['versao']}"
            if e["nt"].removeprefix("NT ") not in texto:
                v.motivos.append(f"{onde}: a NT não aparece no aviso")
            if not _versao_no_texto(e["versao"], texto):
                v.motivos.append(f"{onde}: a versão não aparece no aviso")
            for campo in ("de", "para"):
                if e[campo] and not _data_presente(e[campo], texto):
                    v.motivos.append(f"{onde}: a data {e[campo]} não aparece no aviso")
            if e["efeito"] == "adia" and not e["para"]:
                v.motivos.append(f"{onde}: adiamento sem a nova data")
            if not citacao_no_texto(e["citacao"], texto):
                v.motivos.append(f"{onde}: a citação não está no aviso")
    if v.motivos:
        v.veredito = "incerta"
    efeitos: list[dict[str, Any]] = []
    if v.veredito == "aceita":
        for e in l1["efeitos"]:
            # suspensão sem data: a base não representa; as regras daquela versão ficam incerta
            efeito = "adia" if e["efeito"] == "adia" else "incerto"
            efeitos.append(
                {
                    "nt": e["nt"],
                    "versao": e["versao"],
                    "efeito": efeito,
                    "de": e["de"],
                    "para": e["para"] if efeito == "adia" else None,
                }
            )
    else:
        # versões citadas por qualquer leitura: incerta até alguém conferir (nenhuma data muda)
        citadas = sorted({(e["nt"], e["versao"]) for x in (l1, l2) for e in x["efeitos"]})
        efeitos = [
            {"nt": nt, "versao": ver, "efeito": "incerto", "de": None, "para": None}
            for nt, ver in citadas
        ]
    v.aplicado = {"efeitos": efeitos}
    return v


# ---------------------------------------------------------------- registro


def ativa(engine: Engine, tipo: str, chave: str) -> dict[str, Any] | None:
    with engine.connect() as c:
        linha = c.execute(
            text("""SELECT id, veredito, aplicado FROM curadoria_automatica
                    WHERE tipo = :t AND chave = :k AND desfeita_em IS NULL"""),
            {"t": tipo, "k": chave},
        ).first()
    return dict(linha._mapping) if linha else None


def desfeita(engine: Engine, tipo: str, chave: str) -> bool:
    """Item desfeito na tela: volta para a curadoria manual e não é reaplicado sozinho."""
    with engine.connect() as c:
        return (
            c.execute(
                text("""SELECT 1 FROM curadoria_automatica WHERE tipo = :t AND chave = :k
                        AND desfeita_em IS NOT NULL LIMIT 1"""),
                {"t": tipo, "k": chave},
            ).first()
            is not None
        )


def registrar(
    engine: Engine, tipo: str, chave: str, l1: dict[str, Any], l2: dict[str, Any], v: Veredito
) -> int:
    with engine.begin() as c:
        return int(
            c.execute(
                text("""INSERT INTO curadoria_automatica
                        (tipo, chave, leitura_1, leitura_2, veredito, motivo, aplicado)
                        VALUES (:t, :k, CAST(:l1 AS jsonb), CAST(:l2 AS jsonb), :v, :m,
                                CAST(:a AS jsonb)) RETURNING id"""),
                {
                    "t": tipo,
                    "k": chave,
                    "l1": json.dumps(l1, ensure_ascii=False),
                    "l2": json.dumps(l2, ensure_ascii=False),
                    "v": v.veredito,
                    "m": v.motivo,
                    "a": json.dumps(v.aplicado, ensure_ascii=False),
                },
            ).scalar_one()
        )


def configuracoes_nt(engine: Engine) -> dict[str, dict[str, Any]]:
    """NTs configuradas pela curadoria automática (aceitas ou incertas, não desfeitas)."""
    with engine.connect() as c:
        return {
            r.chave: dict(r.aplicado)
            for r in c.execute(
                text("""SELECT chave, aplicado FROM curadoria_automatica
                        WHERE tipo = 'nt' AND desfeita_em IS NULL
                          AND veredito IN ('aceita', 'incerta') ORDER BY id""")
            )
        }


def fora_do_escopo(engine: Engine) -> set[str]:
    with engine.connect() as c:
        return {
            r.chave
            for r in c.execute(
                text("""SELECT chave FROM curadoria_automatica WHERE tipo = 'nt'
                        AND veredito = 'fora_do_escopo' AND desfeita_em IS NULL""")
            )
        }


# ---------------------------------------------------------------- NT e aviso


def texto_do_pdf(conteudo: bytes, maximo: int = MAX_CARACTERES_NT) -> str:
    import pdfplumber

    partes: list[str] = []
    total = 0
    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        for pagina in pdf.pages:
            t = pagina.extract_text() or ""
            partes.append(t)
            total += len(t)
            if total >= maximo:
                break
    return "\n".join(partes)[:maximo]


def curar_nt(engine: Engine, numero: str, pdf: bytes, llm: LLMProvider | None = None) -> Veredito:
    """Lê a versão mais recente da NT e registra a configuração. Levanta ErroLLM sem credencial."""
    llm = llm or _llm()
    texto = texto_do_pdf(pdf)
    conteudo = f"NT {numero} (versão mais recente), texto extraído do PDF oficial:\n\n{texto}"
    l1, l2 = duas_leituras(llm, "curadoria_nt.md", conteudo, SCHEMA_NT)
    v = conferir_nt(l1, l2, texto)
    if v.aplicado:
        from chatrt_ingest.nt.pipeline_nt import processar_pdf

        # NT sem regras de validação (ex.: DANFE): trechos por seção, sem regra_vigencia
        v.aplicado["secoes"] = not processar_pdf(pdf)[0]
    registrar(engine, "nt", numero, l1, l2, v)
    return v


def curar_aviso(
    engine: Engine, aviso_id: str, data_aviso: date, texto: str, llm: LLMProvider | None = None
) -> Veredito:
    llm = llm or _llm()
    conteudo = f"Aviso {aviso_id} do Portal DF-e, de {data_aviso:%d/%m/%Y}:\n\n{texto}"
    l1, l2 = duas_leituras(llm, "curadoria_aviso.md", conteudo, SCHEMA_AVISO)
    v = conferir_aviso(l1, l2, texto)
    registrar(engine, "aviso", aviso_id, l1, l2, v)
    return v


def _llm() -> LLMProvider:
    # a credencial pode ter sido configurada na tela depois que o coletor subiu
    recarregar_do_arquivo()
    settings = get_settings()
    if not credencial_disponivel(settings):
        raise ErroLLM("sem credencial do Claude: a curadoria fica para o mantenedor")
    return criar_llm(settings)


def data_br(s: str | None) -> date | None:
    return datetime.strptime(s, "%d/%m/%Y").date() if s else None


def listar(engine: Engine, limite: int = 50) -> Sequence[dict[str, Any]]:
    with engine.connect() as c:
        return [
            dict(r._mapping)
            for r in c.execute(
                text("""SELECT id, tipo, chave, criada_em, veredito, motivo, aplicado, desfeita_em
                        FROM curadoria_automatica ORDER BY criada_em DESC LIMIT :n"""),
                {"n": limite},
            )
        ]
