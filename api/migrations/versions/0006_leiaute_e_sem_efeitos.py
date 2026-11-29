"""leiaute das NTs (campo -> pai -> XPath) e situação sem_efeitos

Revision ID: 0006
Revises: 0005
Create Date: 2026-11-28

- nt_campo: leiaute extraído de cada versão de NT, com o XPath de cada campo. Substitui a heurística
  do "grupo IBSCBS" e será usado pelo validador da Fase 3.
- regra_vigencia.situacao ganha 'sem_efeitos': regra removida antes de produzir efeitos (decisão do
  especialista em 28/11/2026, mesmo tratamento do art. 544): sem datas; a produção prevista e o texto
  ficam em metadados.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE nt_campo (
        documento_id bigint NOT NULL REFERENCES documento_fonte(id) ON DELETE CASCADE,
        id_campo     text   NOT NULL,   -- "UB70"
        numero       text,              -- "324.70"
        campo        text   NOT NULL,   -- tag XML: "cClassTribReg"
        descricao    text,
        elemento     text,              -- E | G | CG | CE…
        pai          text,              -- ID do pai
        tipo         text,
        ocorrencia   text,
        tamanho      text,
        observacao   text,
        pagina       integer,
        xpath        text,              -- NULL se a raiz não é conhecida
        PRIMARY KEY (documento_id, id_campo)
    );
    CREATE INDEX nt_campo_xpath_idx ON nt_campo (xpath);

    ALTER TABLE regra_vigencia DROP CONSTRAINT regra_vigencia_situacao_check;
    ALTER TABLE regra_vigencia ADD CONSTRAINT regra_vigencia_situacao_check CHECK (situacao IN
        ('definida', 'implementacao_futura', 'incerta', 'nao_aplicavel', 'sem_efeitos'));
    """)


def downgrade() -> None:
    op.execute("""
    UPDATE regra_vigencia SET situacao = 'incerta' WHERE situacao = 'sem_efeitos';
    ALTER TABLE regra_vigencia DROP CONSTRAINT regra_vigencia_situacao_check;
    ALTER TABLE regra_vigencia ADD CONSTRAINT regra_vigencia_situacao_check CHECK (situacao IN
        ('definida', 'implementacao_futura', 'incerta', 'nao_aplicavel'));
    DROP TABLE IF EXISTS nt_campo;
    """)
