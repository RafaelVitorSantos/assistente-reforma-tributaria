"""Seções de uma resposta ("## Causa", "## Correção"…) para montar chamado e especificação.

O texto é a resposta já gravada (sem citações inválidas). Determinístico: títulos comparados sem
acento e sem caixa; o que estiver antes do primeiro título fica em `""`. Marcadores de citação são
mantidos no corpo (o backend guarda as fontes à parte, a partir da tabela `citacao`).
"""

from __future__ import annotations

import re
import unicodedata

_RX_TITULO = re.compile(r"^\s{0,3}#{2,3}\s+(.+?)\s*#*\s*$")
_RX_MARCADOR = re.compile(r"\s*\[\[\s*(?:fonte|doc)\s*:[^\[\]]*\]\]")
_RX_CAMPO = re.compile(r"^\s*(?:[-*]\s*)?\*\*(?P<k>[^*:]{2,60}):?\*\*:?\s*(?P<v>.*)$")


def normalizar(titulo: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", titulo).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "_", sem_acento.lower()).strip("_")


def extrair_secoes(texto: str) -> dict[str, str]:
    """{título normalizado: corpo}. Título repetido: os corpos são juntados."""
    secoes: dict[str, list[str]] = {"": []}
    atual = ""
    em_codigo = False
    for linha in texto.splitlines():
        if linha.lstrip().startswith("```"):
            em_codigo = not em_codigo
        m = None if em_codigo else _RX_TITULO.match(linha)
        if m:
            atual = normalizar(m.group(1))
            secoes.setdefault(atual, [])
            continue
        secoes.setdefault(atual, []).append(linha)
    return {k: "\n".join(v).strip() for k, v in secoes.items() if "\n".join(v).strip() or k}


def sem_marcadores(texto: str) -> str:
    return _RX_MARCADOR.sub("", texto).strip()


def campos_em_negrito(corpo: str) -> dict[str, str]:
    """Linhas "**Título:** valor" de uma seção -> {título normalizado: valor (com continuação)}."""
    campos: dict[str, list[str]] = {}
    atual: str | None = None
    for linha in corpo.splitlines():
        m = _RX_CAMPO.match(linha)
        if m:
            atual = normalizar(m.group("k"))
            campos[atual] = [m.group("v").strip()]
        elif atual is not None and linha.strip():
            campos[atual].append(linha.strip())
    return {k: "\n".join(v).strip() for k, v in campos.items()}
