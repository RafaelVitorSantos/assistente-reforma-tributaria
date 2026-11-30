"""embedding_cache: vetor por (modelo, hash do texto exato embutido)

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-29

Reingestões recriam trechos com o mesmo texto embutido (norma › caminho, caput/ancestrais, texto,
marca de redação). O cache guarda o vetor pelo SHA-256 desse texto e pelo identificador do modelo:
texto idêntico (inclusive o contexto) reaproveita o vetor; qualquer diferença recalcula (ADR 0016).
A coluna é `vector` sem dimensão fixa para aceitar provedores com dimensões diferentes.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE embedding_cache (
        modelo      text        NOT NULL,
        hash_texto  text        NOT NULL CHECK (hash_texto ~ '^[0-9a-f]{64}$'),
        embedding   vector      NOT NULL,
        criado_em   timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (modelo, hash_texto)
    )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE embedding_cache")
