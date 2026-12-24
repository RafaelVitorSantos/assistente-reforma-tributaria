"""especificação (registrada a partir de uma resposta do modo Desenvolvimento)

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-23

- `especificacao`: as seções da especificação (campos, regras, cálculos, exceções, critérios de
  aceite, casos de teste, fonte) vêm da resposta do modelo e são DADO; as `fontes` vêm das citações
  VÁLIDAS daquela resposta, gravadas pelo backend. `impacto_sistema` é sempre "impacto a confirmar
  no Delphi" enquanto o ConectorSistema não estiver integrado.
- Status: `rascunho` (editável) -> `aguardando_aprovacao` -> `aprovada` | `rejeitada` (decisão de
  um analista fiscal, com nome e data). Aprovada não se edita: mudança vira nova especificação.
- `chamado_id`: quando a especificação nasce de um chamado do Suporte (Etapa 5).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE especificacao (
        id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        numero           bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
        conversa_id      uuid   REFERENCES conversa(id) ON DELETE SET NULL,
        mensagem_id      bigint REFERENCES mensagem(id) ON DELETE SET NULL,
        chamado_id       uuid   REFERENCES chamado(id) ON DELETE SET NULL,
        status           text   NOT NULL DEFAULT 'rascunho' CHECK (status IN
                             ('rascunho', 'aguardando_aprovacao', 'aprovada', 'rejeitada')),
        titulo           text   NOT NULL CHECK (length(titulo) BETWEEN 1 AND 200),
        secoes           jsonb  NOT NULL DEFAULT '{}'::jsonb,
        fontes           jsonb  NOT NULL DEFAULT '[]'::jsonb,  -- citações válidas (backend)
        impacto_sistema  text   NOT NULL DEFAULT 'impacto a confirmar no Delphi',
        analista         text,
        decidido_em      timestamptz,
        nota_decisao     text,
        criado_em        timestamptz NOT NULL DEFAULT now(),
        atualizado_em    timestamptz NOT NULL DEFAULT now(),
        CHECK ((status IN ('aprovada', 'rejeitada')) = (analista IS NOT NULL AND decidido_em IS NOT NULL))
    );
    CREATE UNIQUE INDEX especificacao_mensagem_idx ON especificacao (mensagem_id)
        WHERE mensagem_id IS NOT NULL;
    CREATE INDEX especificacao_status_idx ON especificacao (status, criado_em DESC);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS especificacao;")
