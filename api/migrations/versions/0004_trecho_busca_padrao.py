"""trecho.busca_padrao: trechos visíveis só no explorador/histórico

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-28

Decisão do especialista (28/11/2026): texto revogado sem data de fim conhecida é gravado com
vigencia_incerta, mas FORA da busca padrão do RAG (senão apareceria como vigente). Fica visível no
explorador de fontes e no histórico do dispositivo. Ver docs/adr/0008.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE trecho ADD COLUMN busca_padrao boolean NOT NULL DEFAULT true;
    COMMENT ON COLUMN trecho.busca_padrao IS
        'false = fora da busca padrão do RAG (só explorador/histórico). Ex.: revogado sem data de '
        'fim conhecida, gravado com metadados.vigencia_incerta e metadados.fim_desconhecido.';
    CREATE INDEX trecho_vigencia_busca_idx ON trecho USING gist (vigencia) WHERE busca_padrao;
    """)


def downgrade() -> None:
    op.execute("""
    DROP INDEX IF EXISTS trecho_vigencia_busca_idx;
    ALTER TABLE trecho DROP COLUMN busca_padrao;
    """)
