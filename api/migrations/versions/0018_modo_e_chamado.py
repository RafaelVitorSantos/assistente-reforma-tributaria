"""modo da conversa (suporte | desenvolvimento) e chamado (rascunho gerado pelo modo Suporte)

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-23

- `conversa.modo`: fixado na criação da conversa. Conversas antigas ficam `suporte` (era o uso mais
  próximo: dúvida, XML, rejeição).
- `chamado`: rascunho de chamado a partir de uma resposta do modo Suporte. O texto das seções vem da
  resposta do modelo (dado, nunca instrução); as `fontes` vêm das citações VÁLIDAS daquela resposta,
  gravadas pelo backend, não do texto do modelo. `impacto_sistema` começa com "impacto a confirmar
  no Delphi" (o ConectorSistema ainda não está integrado).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE conversa ADD COLUMN modo text NOT NULL DEFAULT 'suporte'
        CHECK (modo IN ('suporte', 'desenvolvimento'));

    CREATE TABLE chamado (
        id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        numero            bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
        conversa_id       uuid   REFERENCES conversa(id) ON DELETE SET NULL,
        mensagem_id       bigint REFERENCES mensagem(id) ON DELETE SET NULL,
        status            text   NOT NULL DEFAULT 'rascunho' CHECK (status IN
                              ('rascunho', 'aberto', 'em_especificacao', 'resolvido', 'descartado')),
        titulo            text   NOT NULL CHECK (length(titulo) BETWEEN 1 AND 200),
        resumo            text,
        causa             text,
        evidencia         text,
        correcao          text,
        fonte_texto       text,      -- seção "Fonte" como o modelo escreveu
        mensagem_cliente  text,
        provavel_bug      boolean NOT NULL DEFAULT false,
        impacto_sistema   text    NOT NULL DEFAULT 'impacto a confirmar no Delphi',
        fontes            jsonb   NOT NULL DEFAULT '[]'::jsonb,  -- citações válidas (backend)
        criado_em         timestamptz NOT NULL DEFAULT now(),
        atualizado_em     timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX chamado_status_idx ON chamado (status, criado_em DESC);
    """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE IF EXISTS chamado;
    ALTER TABLE conversa DROP COLUMN IF EXISTS modo;
    """)
