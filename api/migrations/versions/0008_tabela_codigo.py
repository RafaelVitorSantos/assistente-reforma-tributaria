"""tabela_codigo: linhas estruturadas das tabelas do IT 2025.002 (CST, cClassTrib, cCredPres)

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-29

O PDF do Informe Técnico 2025.002 é o documento citável (documento_fonte tipo 'tabela'); as linhas
vêm do JSON/HTML da SVRS, ligadas à versão do IT (docs/fontes-oficiais.md). Cada linha aponta para o
seu trecho citável e, quando houver, para o dispositivo da LC 214 indicado pela própria tabela.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE tabela_codigo (
        id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        documento_id      bigint NOT NULL REFERENCES documento_fonte(id) ON DELETE CASCADE,
        trecho_id         bigint REFERENCES trecho(id),
        tabela            text   NOT NULL CHECK (tabela IN ('cst', 'cclasstrib', 'ccredpres')),
        codigo            text   NOT NULL,
        tributo           text   CHECK (tributo IN ('IBS', 'CBS')),  -- cCredPres: vigência por tributo
        descricao         text   NOT NULL,
        vigencia_inicio   date,
        vigencia_fim      date,
        vigencia daterange GENERATED ALWAYS AS (
            CASE WHEN vigencia_inicio IS NULL THEN 'empty'::daterange
                 ELSE daterange(vigencia_inicio, vigencia_fim, '[)') END) STORED,
        atributos         jsonb  NOT NULL DEFAULT '{}'::jsonb,
        dispositivo_url   text,  -- TexUrlLegislacao (Planalto)
        dispositivo_chave text,  -- chave_dispositivo na LC 214 ("art4")
        CHECK (vigencia_fim IS NULL OR vigencia_inicio IS NULL OR vigencia_fim > vigencia_inicio)
    );
    CREATE UNIQUE INDEX tabela_codigo_unico
        ON tabela_codigo (documento_id, tabela, codigo, coalesce(tributo, ''));
    CREATE INDEX tabela_codigo_busca ON tabela_codigo (tabela, codigo);
    CREATE INDEX tabela_codigo_vigencia ON tabela_codigo USING gist (vigencia);
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS tabela_codigo;")
