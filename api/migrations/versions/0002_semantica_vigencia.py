"""documenta no schema a semântica de vigência (produção de efeitos)

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-28

Decisão: docs/adr/0002-modelo-de-dados-e-vigencia.md (seção "Semântica da vigência").
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COMENTARIOS = {
    "trecho.vigencia_inicio": (
        "Início da PRODUÇÃO DE EFEITOS deste dispositivo (não da lei inteira). Lei: data em que o "
        "artigo/parágrafo/inciso passa a produzir efeitos. NT: data de implantação em PRODUÇÃO. "
        "Vigência formal fica em metadados.vigencia_formal_inicio; homologação da NT em "
        "metadados.data_homologacao."
    ),
    "trecho.vigencia_fim": (
        "Primeiro dia em que o dispositivo DEIXA de produzir efeitos (exclusivo). NULL = sem fim."
    ),
    "trecho.vigencia": "Intervalo [vigencia_inicio, vigencia_fim). Filtro: vigencia @> data_ref.",
    "regra_validacao.vigencia_inicio": (
        "Início da exigência da regra no ambiente de PRODUÇÃO. Homologação em "
        "metadados.data_homologacao."
    ),
    "regra_validacao.vigencia_fim": "Primeiro dia sem a exigência em produção (exclusivo).",
    "documento_fonte.vigencia_inicio": (
        "Informativo (explorador de fontes): início da produção de efeitos desta versão do "
        "documento. A busca filtra SEMPRE pela vigência do trecho, nunca por esta."
    ),
    "documento_fonte.vigencia_fim": "Informativo; exclusivo. Ver trecho.vigencia_fim.",
}


def _sql_str(valor: str) -> str:
    return "'" + valor.replace("'", "''") + "'"


def upgrade() -> None:
    for coluna, texto in COMENTARIOS.items():
        op.execute(f"COMMENT ON COLUMN {coluna} IS {_sql_str(texto)}")


def downgrade() -> None:
    for coluna in COMENTARIOS:
        op.execute(f"COMMENT ON COLUMN {coluna} IS NULL")
