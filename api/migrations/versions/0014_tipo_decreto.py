"""documento_fonte.tipo aceita 'decreto' (Decreto 12.955/2026, regulamento da CBS)

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-04

Só amplia a lista de valores aceitos: nenhuma linha existente muda.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE documento_fonte DROP CONSTRAINT documento_fonte_tipo_check;
    ALTER TABLE documento_fonte ADD CONSTRAINT documento_fonte_tipo_check CHECK (tipo IN
        ('lei','lc','ec','decreto','nt','ato','ajuste_sinief','convenio','tabela','aviso'));
    """)


def downgrade() -> None:
    op.execute("""
    DELETE FROM documento_fonte WHERE tipo = 'decreto';
    ALTER TABLE documento_fonte DROP CONSTRAINT documento_fonte_tipo_check;
    ALTER TABLE documento_fonte ADD CONSTRAINT documento_fonte_tipo_check CHECK (tipo IN
        ('lei','lc','ec','nt','ato','ajuste_sinief','convenio','tabela','aviso'));
    """)
