"""documento_fonte "somente metadados" (normas alteradoras fora do corpus)

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-28

Uma norma que altera o corpus mas não está ingerida (ex.: LC 235/2026 alterando a LC 214) é
registrada só com número, data e link do Planalto, para que `trecho.alterado_por_id` resolva.
Decisão do especialista em 2026-11-28; ver docs/adr/0008-pipeline-de-ingestao-de-leis.md.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE documento_fonte
        ADD COLUMN somente_metadados boolean NOT NULL DEFAULT false,
        ALTER COLUMN hash_conteudo DROP NOT NULL,
        ADD CONSTRAINT documento_fonte_hash_obrigatorio
            CHECK (somente_metadados OR hash_conteudo IS NOT NULL);
    COMMENT ON COLUMN documento_fonte.somente_metadados IS
        'Norma registrada só com metadados (número, data, link), sem trechos: existe para resolver '
        'trecho.alterado_por_id quando a norma alteradora está fora do corpus.';
    CREATE INDEX trecho_alterado_por_idx ON trecho (alterado_por_id);
    """)


def downgrade() -> None:
    op.execute("""
    DROP INDEX IF EXISTS trecho_alterado_por_idx;
    DELETE FROM documento_fonte WHERE somente_metadados;
    ALTER TABLE documento_fonte
        DROP CONSTRAINT documento_fonte_hash_obrigatorio,
        ALTER COLUMN hash_conteudo SET NOT NULL,
        DROP COLUMN somente_metadados;
    """)
