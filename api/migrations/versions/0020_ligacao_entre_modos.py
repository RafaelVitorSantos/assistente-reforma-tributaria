"""ligação entre os modos: chamado -> especificação -> solução conhecida

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-23

- `conversa.chamado_id`: conversa do modo Desenvolvimento aberta a partir de um chamado do Suporte.
  O chamado entra no prompt como bloco de DADOS (`<dados_do_chamado>`), nunca como instrução, e a
  especificação registrada nessa conversa herda o chamado.
- `solucao_conhecida`: o que volta para a base do Suporte quando um analista fiscal aprova uma
  especificação ligada a um chamado. Nasce `ativa` (a aprovação já foi do analista); pode ser
  `revogada` (continua na base, fora da busca). `fontes` são as citações válidas da especificação.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE conversa ADD COLUMN chamado_id uuid REFERENCES chamado(id) ON DELETE SET NULL;
    CREATE UNIQUE INDEX conversa_chamado_idx ON conversa (chamado_id) WHERE chamado_id IS NOT NULL;

    CREATE TABLE solucao_conhecida (
        id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        especificacao_id  uuid NOT NULL UNIQUE REFERENCES especificacao(id) ON DELETE CASCADE,
        chamado_id        uuid REFERENCES chamado(id) ON DELETE SET NULL,
        titulo            text NOT NULL,
        sintoma           text NOT NULL,   -- do chamado: causa, resumo e evidência
        solucao           text NOT NULL,   -- da especificação aprovada
        codigos           text[] NOT NULL DEFAULT '{}',  -- cStat e regras citados (busca exata)
        fontes            jsonb NOT NULL DEFAULT '[]'::jsonb,
        status            text NOT NULL DEFAULT 'ativa' CHECK (status IN ('ativa', 'revogada')),
        analista          text NOT NULL,
        aprovado_em       timestamptz NOT NULL,
        revogado_por      text,
        revogado_em       timestamptz,
        motivo_revogacao  text,
        criado_em         timestamptz NOT NULL DEFAULT now(),
        CHECK ((status = 'revogada') = (revogado_por IS NOT NULL AND revogado_em IS NOT NULL))
    );
    CREATE INDEX solucao_conhecida_busca_idx ON solucao_conhecida
        USING gin (to_tsvector('portuguese', titulo || ' ' || sintoma || ' ' || solucao));
    CREATE INDEX solucao_conhecida_codigos_idx ON solucao_conhecida USING gin (codigos);
    """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE IF EXISTS solucao_conhecida;
    ALTER TABLE conversa DROP COLUMN IF EXISTS chamado_id;
    """)
