"""citacao.documento_id: citação de metadados de um documento ([[doc:ID]], ADR 0021)

Revision ID: 0011
Revises: 0010
Create Date: 2026-11-30

A data da norma, a publicação e o início da vigência de uma versão não estão no texto de nenhum
trecho: o modelo os cita pelo ID do documento devolvido por ferramenta. Uma citação válida aponta
para um trecho OU para um documento.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE citacao ADD COLUMN documento_id bigint REFERENCES documento_fonte(id);
    ALTER TABLE citacao DROP CONSTRAINT citacao_check;
    ALTER TABLE citacao ADD CONSTRAINT citacao_check
        CHECK (NOT valida OR trecho_id IS NOT NULL OR documento_id IS NOT NULL);
    CREATE INDEX citacao_documento_idx ON citacao (documento_id);
    """)


def downgrade() -> None:
    op.execute("""
    DELETE FROM citacao WHERE documento_id IS NOT NULL;
    DROP INDEX citacao_documento_idx;
    ALTER TABLE citacao DROP CONSTRAINT citacao_check;
    ALTER TABLE citacao ADD CONSTRAINT citacao_check CHECK (NOT valida OR trecho_id IS NOT NULL);
    ALTER TABLE citacao DROP COLUMN documento_id;
    """)
