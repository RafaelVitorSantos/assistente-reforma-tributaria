"""coleta_pedido: pedido de coleta manual feito pela tela admin (Fase 4; ADR 0023)

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-04

A API não roda o coletor (ele fica no contêiner `coletor`, com o pacote de ingestão): ela só grava
o pedido, e o agendador o pega em até 1 minuto.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE coleta_pedido (
        id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        pedido_em     timestamptz NOT NULL DEFAULT now(),
        status        text NOT NULL DEFAULT 'pendente'
                      CHECK (status IN ('pendente', 'em_andamento', 'concluido', 'falha')),
        iniciado_em   timestamptz,
        finalizado_em timestamptz
    );
    CREATE UNIQUE INDEX coleta_pedido_aberto_idx ON coleta_pedido ((true))
        WHERE status IN ('pendente', 'em_andamento');
    """)


def downgrade() -> None:
    op.execute("DROP TABLE coleta_pedido")
