"""avisos do Portal DF-e, data da norma, ementa e estrutura como trechos

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-30

- `documento_fonte.tipo` aceita 'aviso' (avisos do Portal DF-e da SVRS, ADR 0019).
- `documento_fonte.data_norma`: a data da própria norma ("LC 227/2026, de 13 de janeiro de 2026"),
  distinta da publicação (`data_publicacao`) e do início da vigência (`vigencia_inicio`). Nas NTs,
  avisos e tabelas, a data da norma é a da publicação da versão.
- `trecho.tipo_trecho` aceita 'ementa', 'estrutura' (títulos e capítulos com os intervalos de
  artigos) e 'aviso'.
- `aviso_efeito`: o efeito de um aviso sobre a produção de uma versão de NT (adia ou suspende),
  na camada mais alta da precedência técnica (ato ou aviso que adia/suspende > observação da regra
  > cronograma > histórico/derivada).
- `regra_vigencia.aviso_efeito_id`: a linha cuja data veio de um aviso aponta para ele (o aviso é
  citável ao lado da regra).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE documento_fonte DROP CONSTRAINT documento_fonte_tipo_check;
    ALTER TABLE documento_fonte ADD CONSTRAINT documento_fonte_tipo_check CHECK (tipo IN
        ('lei','lc','ec','nt','ato','ajuste_sinief','convenio','tabela','aviso'));
    ALTER TABLE documento_fonte ADD COLUMN data_norma date;
    UPDATE documento_fonte SET data_norma = data_publicacao WHERE tipo IN ('nt', 'tabela');

    ALTER TABLE trecho DROP CONSTRAINT trecho_tipo_trecho_check;
    ALTER TABLE trecho ADD CONSTRAINT trecho_tipo_trecho_check CHECK (tipo_trecho IN
        ('artigo','paragrafo','inciso','alinea','item','secao','campo_leiaute','regra_validacao',
         'tabela_linha','anexo','outro','ementa','estrutura','aviso'));

    CREATE TABLE aviso_efeito (
        id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        documento_id    bigint NOT NULL REFERENCES documento_fonte(id) ON DELETE CASCADE,
        trecho_id       bigint REFERENCES trecho(id) ON DELETE SET NULL,
        nt_identificador text  NOT NULL,      -- "NT 2026.008"
        nt_versao       text   NOT NULL,      -- "1.01"
        efeito          text   NOT NULL CHECK (efeito IN ('adia', 'suspende')),
        data_anterior   date,                 -- produção prevista antes do aviso
        data_nova       date,                 -- nova produção (NULL quando suspende sem data)
        observacao      text,
        CHECK (efeito = 'suspende' OR data_nova IS NOT NULL),
        UNIQUE (documento_id, nt_identificador, nt_versao)
    );
    CREATE INDEX aviso_efeito_nt_idx ON aviso_efeito (nt_identificador, nt_versao);

    ALTER TABLE regra_vigencia
        ADD COLUMN aviso_efeito_id bigint REFERENCES aviso_efeito(id) ON DELETE SET NULL;
    """)


def downgrade() -> None:
    op.execute("""
    ALTER TABLE regra_vigencia DROP COLUMN aviso_efeito_id;
    DROP TABLE aviso_efeito;
    DELETE FROM trecho WHERE tipo_trecho IN ('ementa', 'estrutura', 'aviso');
    ALTER TABLE trecho DROP CONSTRAINT trecho_tipo_trecho_check;
    ALTER TABLE trecho ADD CONSTRAINT trecho_tipo_trecho_check CHECK (tipo_trecho IN
        ('artigo','paragrafo','inciso','alinea','item','secao','campo_leiaute','regra_validacao',
         'tabela_linha','anexo','outro'));
    ALTER TABLE documento_fonte DROP COLUMN data_norma;
    DELETE FROM documento_fonte WHERE tipo = 'aviso';
    ALTER TABLE documento_fonte DROP CONSTRAINT documento_fonte_tipo_check;
    ALTER TABLE documento_fonte ADD CONSTRAINT documento_fonte_tipo_check CHECK (tipo IN
        ('lei','lc','ec','nt','ato','ajuste_sinief','convenio','tabela'));
    """)
