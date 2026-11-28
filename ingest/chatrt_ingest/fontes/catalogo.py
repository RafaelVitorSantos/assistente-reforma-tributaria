"""Corpus inicial de leis (PROMPT.md, <corpus_inicial>). URLs: páginas oficiais do Planalto.

A ordem importa: uma norma alteradora deve ser ingerida antes da alterada, para que as datas de
efeito das alterações venham do YAML dela e não da data de publicação provisória.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

DIR_VIGENCIA = Path(__file__).resolve().parents[1] / "vigencia" / "dados"
ORGAO_PLANALTO = "Presidência da República"


@dataclass(frozen=True)
class FonteLei:
    slug: str
    identificador: str  # mesmo formato das anotações do Planalto: "LC 214/2025"
    tipo: str  # documento_fonte.tipo
    url: str  # página multivigente (redação atual + anteriores riscadas)
    clausula_efeitos: str  # chave do artigo de vigência/efeitos
    url_compilado: str | None = None  # checagem cruzada da redação atual
    vigencia: Path | None = None  # sobrescreve o YAML padrão (testes)

    @property
    def arquivo_vigencia(self) -> Path:
        return self.vigencia or DIR_VIGENCIA / f"{self.slug}.yaml"


_BASE = "https://www.planalto.gov.br/ccivil_03"

CATALOGO: dict[str, FonteLei] = {
    f.slug: f
    for f in [
        FonteLei(
            "ec132", "EC 132/2023", "ec", f"{_BASE}/constituicao/emendas/emc/emc132.htm", "art23"
        ),
        FonteLei("lc227", "LC 227/2026", "lc", f"{_BASE}/leis/lcp/lcp227.htm", "art182"),
        FonteLei(
            "lc214",
            "LC 214/2025",
            "lc",
            f"{_BASE}/leis/lcp/lcp214.htm",
            "art544",
            url_compilado=f"{_BASE}/leis/lcp/Lcp214compilado.htm",
        ),
    ]
}
ORDEM_CORPUS = ["ec132", "lc227", "lc214"]


def por_identificador(identificador: str) -> FonteLei | None:
    return next((f for f in CATALOGO.values() if f.identificador == identificador), None)
