"""Download de páginas do Planalto. User-Agent genérico (sem dados do usuário), timeout curto."""

from __future__ import annotations

import hashlib
import logging
import urllib.request
from pathlib import Path

from chatrt_ingest.fontes.tls import contexto

log = logging.getLogger(__name__)
UA = "Mozilla/5.0 (compatible; ChatRT-coletor/0.1)"
DIR_BRUTO = Path("data/raw")  # fora do git (.gitignore: data/)


def baixar(url: str, timeout: float = 60.0) -> bytes:
    if not url.startswith("https://"):
        raise ValueError(f"só baixamos de https: {url}")
    req = urllib.request.Request(url, headers={"User-Agent": UA})  # noqa: S310 (https verificado)
    with urllib.request.urlopen(req, timeout=timeout, context=contexto()) as resp:  # noqa: S310
        dados: bytes = resp.read()
    log.info("baixado %s (%d bytes)", url, len(dados))
    return dados


def salvar_bruto(slug: str, conteudo: bytes, extensao: str = "htm") -> Path:
    """Guarda o arquivo baixado para auditoria/reprocessamento (nome = sha256 do conteúdo)."""
    sha = hashlib.sha256(conteudo).hexdigest()[:16]
    destino = DIR_BRUTO / slug / f"{sha}.{extensao}"
    destino.parent.mkdir(parents=True, exist_ok=True)
    if not destino.exists():
        destino.write_bytes(conteudo)
    return destino
