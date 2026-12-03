"""analise_xml: resultado estruturado da análise de um XML (Fase 3; ADR 0022)

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-03

Guarda só o RESULTADO (achados, resumo com CPF/CNPJ mascarados, recálculo), nunca o XML do
cliente. A ferramenta `analisar_xml` e o botão "Explicar com IA" leem daqui. Linhas expiram em
7 dias.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE analise_xml (
        id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        criado_em       timestamptz NOT NULL DEFAULT now(),
        expira_em       timestamptz NOT NULL DEFAULT now() + interval '7 days',
        modelo          smallint,
        data_referencia date NOT NULL,
        resultado       jsonb NOT NULL
    );
    CREATE INDEX analise_xml_expira_idx ON analise_xml (expira_em);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE analise_xml")
