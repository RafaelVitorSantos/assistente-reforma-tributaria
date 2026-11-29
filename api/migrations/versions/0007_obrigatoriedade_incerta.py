"""obrigatoriedade_emissao: situação 'incerta' com datas candidatas em metadados

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-28

Simples Nacional x §§ 2º/4º do Ato Conjunto RFB/CGIBS 4/2026: o § 1º e os §§ 2º/4º dão datas
diferentes e o ato não diz qual prevalece. Decisão do especialista (28/11/2026): não escolher;
a linha fica 'incerta', sem início, com as duas datas candidatas e os dispositivos em metadados.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE obrigatoriedade_emissao
        ADD COLUMN situacao text NOT NULL DEFAULT 'definida'
            CHECK (situacao IN ('definida', 'incerta')),
        ADD COLUMN metadados jsonb NOT NULL DEFAULT '{}'::jsonb,
        ALTER COLUMN vigencia_inicio DROP NOT NULL,
        ALTER COLUMN precisao DROP NOT NULL,
        ALTER COLUMN precisao DROP DEFAULT;
    ALTER TABLE obrigatoriedade_emissao
        ADD CONSTRAINT obrigatoriedade_definida_tem_inicio
            CHECK ((situacao = 'definida') = (vigencia_inicio IS NOT NULL)),
        ADD CONSTRAINT obrigatoriedade_inicio_tem_precisao
            CHECK ((vigencia_inicio IS NULL) = (precisao IS NULL));
    -- coluna gerada: sem início, intervalo VAZIO (não ilimitado à esquerda)
    ALTER TABLE obrigatoriedade_emissao DROP COLUMN vigencia;
    ALTER TABLE obrigatoriedade_emissao ADD COLUMN vigencia daterange GENERATED ALWAYS AS (
        CASE WHEN vigencia_inicio IS NULL THEN 'empty'::daterange
             ELSE daterange(vigencia_inicio, vigencia_fim, '[)') END) STORED;
    COMMENT ON COLUMN obrigatoriedade_emissao.metadados IS
        'incerta: {"candidatas": [{"dispositivo", "trecho_id", "inicio"}, ...], "motivo"}';
    """)


def downgrade() -> None:
    op.execute("""
    DELETE FROM obrigatoriedade_emissao WHERE situacao = 'incerta';
    ALTER TABLE obrigatoriedade_emissao DROP COLUMN vigencia;
    ALTER TABLE obrigatoriedade_emissao
        DROP CONSTRAINT obrigatoriedade_definida_tem_inicio,
        DROP CONSTRAINT obrigatoriedade_inicio_tem_precisao,
        DROP COLUMN situacao,
        DROP COLUMN metadados,
        ALTER COLUMN vigencia_inicio SET NOT NULL,
        ALTER COLUMN precisao SET DEFAULT 'dia',
        ALTER COLUMN precisao SET NOT NULL;
    ALTER TABLE obrigatoriedade_emissao ADD COLUMN vigencia daterange
        GENERATED ALWAYS AS (daterange(vigencia_inicio, vigencia_fim, '[)')) STORED;
    """)
