"""vigência de regras de NT por CRT × modelo, obrigatoriedade legal e diferenças entre versões

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-28

ADR 0006 (decisões do especialista em 28/11/2026):
- documento_fonte.escopo: a numeração de NT se repete entre modelos => chave = número + escopo.
- regra_validacao.vigencia_inicio anulável ("implementação futura") + precisão da data.
- regra_vigencia: 8 linhas por regra (CRT 1-4 × modelos 55/65), situação definida |
  implementacao_futura | incerta | nao_aplicavel, com precisão (dia | mes | ano).
- obrigatoriedade_emissao: camada LEGAL (Atos Conjuntos), separada da técnica.
- nt_diferenca: regras criadas/alteradas/removidas por versão (alimenta o diff do explorador).

Cuidado: daterange(NULL, fim) seria ilimitado à esquerda (pareceria vigente em qualquer data
passada). Sem início, o intervalo gerado é VAZIO.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    -- chave de NT = número + escopo (nfe = modelos 55/65; nfcom; nf3e; …). Leis: escopo NULL.
    ALTER TABLE documento_fonte ADD COLUMN escopo text;
    ALTER TABLE documento_fonte DROP CONSTRAINT documento_fonte_identificador_versao_key;
    ALTER TABLE documento_fonte DROP CONSTRAINT documento_fonte_identificador_hash_conteudo_key;
    CREATE UNIQUE INDEX documento_fonte_chave_versao_idx
        ON documento_fonte (identificador, coalesce(escopo, ''), versao);
    CREATE UNIQUE INDEX documento_fonte_chave_hash_idx
        ON documento_fonte (identificador, coalesce(escopo, ''), hash_conteudo);

    -- regra_validacao: início anulável (implementação futura) + precisão
    DROP INDEX regra_validacao_vigencia_idx;
    ALTER TABLE regra_validacao
        DROP COLUMN vigencia,
        ALTER COLUMN vigencia_inicio DROP NOT NULL,
        ADD COLUMN precisao text CHECK (precisao IN ('dia', 'mes', 'ano')),
        ADD COLUMN vigencia daterange GENERATED ALWAYS AS (
            CASE WHEN vigencia_inicio IS NULL THEN 'empty'::daterange
                 ELSE daterange(vigencia_inicio, vigencia_fim, '[)') END
        ) STORED;
    CREATE INDEX regra_validacao_vigencia_idx ON regra_validacao USING gist (vigencia);
    COMMENT ON COLUMN regra_validacao.vigencia_inicio IS
        'Produção para CRT 3 (Regime Normal). NULL = implementação futura. Por CRT × modelo: regra_vigencia.';

    CREATE TABLE regra_vigencia (
        regra_validacao_id  bigint   NOT NULL REFERENCES regra_validacao(id) ON DELETE CASCADE,
        crt                 smallint NOT NULL CHECK (crt IN (1, 2, 3, 4)),
        modelo              smallint NOT NULL CHECK (modelo IN (55, 65)),
        situacao            text     NOT NULL CHECK (situacao IN
                                ('definida', 'implementacao_futura', 'incerta', 'nao_aplicavel')),
        vigencia_inicio     date,    -- produção (1º dia do período quando precisão = mes/ano)
        vigencia_fim        date,    -- exclusivo
        precisao            text     CHECK (precisao IN ('dia', 'mes', 'ano')),
        homologacao_inicio  date,
        fonte               text     NOT NULL,  -- "observacao" | "cronograma:1.30" | "nt:2026.005" | "padrao"
        nota                text,
        trecho_id           bigint   REFERENCES trecho(id),
        vigencia daterange GENERATED ALWAYS AS (
            CASE WHEN vigencia_inicio IS NULL THEN 'empty'::daterange
                 ELSE daterange(vigencia_inicio, vigencia_fim, '[)') END
        ) STORED,
        PRIMARY KEY (regra_validacao_id, crt, modelo),
        CHECK ((situacao = 'definida') = (vigencia_inicio IS NOT NULL)),
        CHECK ((vigencia_inicio IS NULL) = (precisao IS NULL)),
        CHECK (vigencia_fim IS NULL OR vigencia_inicio IS NULL OR vigencia_fim > vigencia_inicio)
    );
    CREATE INDEX regra_vigencia_vigencia_idx ON regra_vigencia USING gist (vigencia);

    -- camada LEGAL (Atos Conjuntos RFB/CGIBS), separada da técnica (ADR 0006)
    CREATE TABLE obrigatoriedade_emissao (
        id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        documento_id    bigint   NOT NULL REFERENCES documento_fonte(id),
        trecho_id       bigint   NOT NULL REFERENCES trecho(id),
        modelo          smallint NOT NULL,
        crt             smallint NOT NULL CHECK (crt IN (1, 2, 3, 4)),
        condicao        text     NOT NULL DEFAULT 'geral'
                            CHECK (condicao IN ('geral', 'monofasica', 'nao_contribuinte_icms')),
        vigencia_inicio date     NOT NULL,
        vigencia_fim    date,
        precisao        text     NOT NULL DEFAULT 'dia' CHECK (precisao IN ('dia', 'mes', 'ano')),
        vigencia daterange GENERATED ALWAYS AS (daterange(vigencia_inicio, vigencia_fim, '[)')) STORED,
        CHECK (vigencia_fim IS NULL OR vigencia_fim > vigencia_inicio)
    );
    CREATE INDEX obrigatoriedade_emissao_idx ON obrigatoriedade_emissao (modelo, crt);

    -- diferenças entre versões de uma NT (explorador de fontes)
    CREATE TABLE nt_diferenca (
        documento_id          bigint NOT NULL REFERENCES documento_fonte(id) ON DELETE CASCADE,
        documento_anterior_id bigint NOT NULL REFERENCES documento_fonte(id) ON DELETE CASCADE,
        codigo                text   NOT NULL,
        tipo                  text   NOT NULL CHECK (tipo IN ('criada', 'alterada', 'removida')),
        resumo                text,
        PRIMARY KEY (documento_id, codigo)
    );
    """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE IF EXISTS nt_diferenca, obrigatoriedade_emissao, regra_vigencia;
    DROP INDEX regra_validacao_vigencia_idx;
    DELETE FROM regra_validacao WHERE vigencia_inicio IS NULL;
    ALTER TABLE regra_validacao
        DROP COLUMN vigencia,
        DROP COLUMN precisao,
        ALTER COLUMN vigencia_inicio SET NOT NULL,
        ADD COLUMN vigencia daterange GENERATED ALWAYS AS
            (daterange(vigencia_inicio, vigencia_fim, '[)')) STORED;
    CREATE INDEX regra_validacao_vigencia_idx ON regra_validacao USING gist (vigencia);
    DROP INDEX documento_fonte_chave_versao_idx, documento_fonte_chave_hash_idx;
    ALTER TABLE documento_fonte
        ADD CONSTRAINT documento_fonte_identificador_versao_key UNIQUE (identificador, versao),
        ADD CONSTRAINT documento_fonte_identificador_hash_conteudo_key UNIQUE (identificador, hash_conteudo),
        DROP COLUMN escopo;
    """)
