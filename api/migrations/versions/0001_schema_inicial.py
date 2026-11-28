"""schema inicial: fontes, trechos, regras, conversas, ingestão

Revision ID: 0001
Revises:
Create Date: 2026-11-28

Decisões: docs/adr/0002-modelo-de-dados-e-vigencia.md e docs/adr/0003-indices-de-busca.md
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# A dimensão precisa casar com EMBEDDING_DIM. Trocar de modelo com outra dimensão = nova migration.
EMBEDDING_DIM = 1024


def upgrade() -> None:
    op.execute("""
    CREATE EXTENSION IF NOT EXISTS vector;
    CREATE EXTENSION IF NOT EXISTS unaccent;
    CREATE EXTENSION IF NOT EXISTS btree_gist;
    CREATE EXTENSION IF NOT EXISTS pgcrypto;

    -- Português com stemming e sem acento: "alíquota" == "aliquota" == "alíquotas".
    CREATE TEXT SEARCH CONFIGURATION pt_unaccent (COPY = pg_catalog.portuguese);
    ALTER TEXT SEARCH CONFIGURATION pt_unaccent
        ALTER MAPPING FOR hword, hword_part, word WITH unaccent, portuguese_stem;

    -- Sem stemming: para termos exatos ("cClassTrib", "VC02-50", "CST 410").
    CREATE TEXT SEARCH CONFIGURATION pt_simples (COPY = pg_catalog.simple);
    ALTER TEXT SEARCH CONFIGURATION pt_simples
        ALTER MAPPING FOR hword, hword_part, word WITH unaccent, simple;
    """)

    op.execute("""
    CREATE TABLE documento_fonte (
        id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        tipo            text NOT NULL CHECK (tipo IN
                            ('lei','lc','ec','nt','ato','ajuste_sinief','convenio','tabela')),
        identificador   text NOT NULL,          -- "LC 214/2025", "NT 2025.002"
        versao          text NOT NULL,          -- "1.30" (NT) | data da compilação (lei)
        titulo          text,
        orgao           text NOT NULL,
        url_oficial     text NOT NULL,
        data_publicacao date,
        vigencia_inicio date,
        vigencia_fim    date,                   -- exclusivo: [inicio, fim)
        hash_conteudo   text NOT NULL CHECK (hash_conteudo ~ '^[0-9a-f]{64}$'),  -- sha256
        -- Ciclo de vida editorial. "vigente/futura" é calculado pela data de referência,
        -- não armazenado (ficaria desatualizado sozinho).
        status          text NOT NULL DEFAULT 'ativo'
                            CHECK (status IN ('ativo','substituido','revogado')),
        substitui_id    bigint REFERENCES documento_fonte(id),
        metadados       jsonb NOT NULL DEFAULT '{}'::jsonb,
        criado_em       timestamptz NOT NULL DEFAULT now(),
        UNIQUE (identificador, versao),
        UNIQUE (identificador, hash_conteudo),
        CHECK (vigencia_fim IS NULL OR vigencia_inicio IS NULL OR vigencia_fim > vigencia_inicio)
    );
    CREATE INDEX documento_fonte_identificador_idx ON documento_fonte (identificador);
    """)

    op.execute(f"""
    CREATE TABLE trecho (
        id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        documento_id        bigint NOT NULL REFERENCES documento_fonte(id) ON DELETE RESTRICT,
        -- Chave estável do dispositivo entre versões ("art138.par2.inc1", "regra:UB12-10").
        chave_dispositivo   text NOT NULL,
        caminho_hierarquico text NOT NULL,      -- "art. 138 > §2º > inciso I"
        tipo_trecho         text NOT NULL CHECK (tipo_trecho IN
                                ('artigo','paragrafo','inciso','alinea','item','secao',
                                 'campo_leiaute','regra_validacao','tabela_linha','anexo','outro')),
        ordem               integer NOT NULL,
        contexto            text,               -- caput do artigo / título da seção
        texto               text NOT NULL,
        vigencia_inicio     date NOT NULL,
        vigencia_fim        date,               -- exclusivo
        vigencia            daterange GENERATED ALWAYS AS
                                (daterange(vigencia_inicio, vigencia_fim, '[)')) STORED,
        alterado_por_id     bigint REFERENCES documento_fonte(id),
        versao_anterior_id  bigint REFERENCES trecho(id),
        embedding           vector({EMBEDDING_DIM}),
        embedding_modelo    text,
        tsv tsvector GENERATED ALWAYS AS (
            setweight(to_tsvector('pt_unaccent', replace(caminho_hierarquico, '/', ' ')), 'A') ||
            setweight(to_tsvector('pt_unaccent', replace(texto, '/', ' ')), 'B') ||
            setweight(to_tsvector('pt_unaccent', replace(coalesce(contexto, ''), '/', ' ')), 'C')
        ) STORED,
        tsv_simples tsvector GENERATED ALWAYS AS (
            to_tsvector('pt_simples', replace(caminho_hierarquico || ' ' || texto, '/', ' '))
        ) STORED,
        metadados           jsonb NOT NULL DEFAULT '{{}}'::jsonb,
        criado_em           timestamptz NOT NULL DEFAULT now(),
        CHECK (vigencia_fim IS NULL OR vigencia_fim > vigencia_inicio),
        CHECK ((embedding IS NULL) = (embedding_modelo IS NULL)),
        -- Dentro de uma versão do documento, um dispositivo não tem dois textos no mesmo dia.
        CONSTRAINT trecho_sem_sobreposicao EXCLUDE USING gist
            (documento_id WITH =, chave_dispositivo WITH =, vigencia WITH &&)
    );
    CREATE INDEX trecho_documento_idx ON trecho (documento_id, ordem);
    CREATE INDEX trecho_chave_idx ON trecho (chave_dispositivo);
    CREATE INDEX trecho_vigencia_idx ON trecho USING gist (vigencia);
    CREATE INDEX trecho_tsv_idx ON trecho USING gin (tsv);
    CREATE INDEX trecho_tsv_simples_idx ON trecho USING gin (tsv_simples);
    CREATE INDEX trecho_embedding_idx ON trecho USING hnsw (embedding vector_cosine_ops);
    """)

    op.execute("""
    CREATE TABLE regra_validacao (
        id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        nt_id            bigint NOT NULL REFERENCES documento_fonte(id) ON DELETE RESTRICT,
        trecho_id        bigint REFERENCES trecho(id),   -- uma regra = um trecho citável
        codigo           text NOT NULL,                  -- código da regra na NT
        campo_xpath      text,
        descricao        text NOT NULL,
        condicao         text,
        efeito           text CHECK (efeito IN ('rejeicao','alerta')),
        rejeicao_codigo  text,                           -- cStat
        vigencia_inicio  date NOT NULL,
        vigencia_fim     date,
        vigencia         daterange GENERATED ALWAYS AS
                             (daterange(vigencia_inicio, vigencia_fim, '[)')) STORED,
        implementada     boolean NOT NULL DEFAULT false,
        metadados        jsonb NOT NULL DEFAULT '{}'::jsonb,
        UNIQUE (nt_id, codigo),
        CHECK (vigencia_fim IS NULL OR vigencia_fim > vigencia_inicio)
    );
    CREATE INDEX regra_validacao_codigo_idx ON regra_validacao (codigo);
    CREATE INDEX regra_validacao_vigencia_idx ON regra_validacao USING gist (vigencia);
    """)

    op.execute("""
    CREATE TABLE conversa (
        id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        titulo        text,
        criado_em     timestamptz NOT NULL DEFAULT now(),
        atualizado_em timestamptz NOT NULL DEFAULT now()
    );

    CREATE TABLE mensagem (
        id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        conversa_id     uuid NOT NULL REFERENCES conversa(id) ON DELETE CASCADE,
        papel           text NOT NULL CHECK (papel IN ('user','assistant')),
        conteudo        text NOT NULL,
        data_referencia date NOT NULL,
        modelo          text,
        uso             jsonb,              -- tokens, latência
        criado_em       timestamptz NOT NULL DEFAULT now()
    );
    CREATE INDEX mensagem_conversa_idx ON mensagem (conversa_id, criado_em);

    -- Trechos recuperados para gerar a resposta (auditoria + base da validação de citações).
    CREATE TABLE recuperacao (
        mensagem_id bigint NOT NULL REFERENCES mensagem(id) ON DELETE CASCADE,
        trecho_id   bigint NOT NULL REFERENCES trecho(id),
        posicao     integer NOT NULL,
        score       double precision,
        origem      text NOT NULL CHECK (origem IN ('fts','vetor','hibrida','ferramenta')),
        PRIMARY KEY (mensagem_id, trecho_id)
    );

    -- Citações emitidas pelo LLM. `valida = false` => citou um ID fora da recuperação.
    CREATE TABLE citacao (
        id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        mensagem_id bigint NOT NULL REFERENCES mensagem(id) ON DELETE CASCADE,
        marcador    text NOT NULL,          -- ID bruto como o LLM escreveu
        trecho_id   bigint REFERENCES trecho(id),
        valida      boolean NOT NULL,
        UNIQUE (mensagem_id, marcador),
        CHECK (NOT valida OR trecho_id IS NOT NULL)
    );
    CREATE INDEX citacao_trecho_idx ON citacao (trecho_id);
    """)

    op.execute("""
    CREATE TABLE ingestao_log (
        id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        iniciado_em    timestamptz NOT NULL DEFAULT now(),
        finalizado_em  timestamptz,
        origem         text NOT NULL CHECK (origem IN ('agendada','manual')),
        fonte          text NOT NULL,       -- "planalto:lc214", "portal_nfe:nt2025.002"
        url            text,
        status         text NOT NULL DEFAULT 'em_andamento'
                           CHECK (status IN ('em_andamento','sucesso','sem_novidade','falha')),
        documento_id   bigint REFERENCES documento_fonte(id),
        hash_conteudo  text,
        mensagem       text,
        detalhes       jsonb NOT NULL DEFAULT '{}'::jsonb
    );
    CREATE INDEX ingestao_log_iniciado_idx ON ingestao_log (iniciado_em DESC);
    """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE IF EXISTS ingestao_log, citacao, recuperacao, mensagem, conversa,
                         regra_validacao, trecho, documento_fonte;
    DROP TEXT SEARCH CONFIGURATION IF EXISTS pt_simples;
    DROP TEXT SEARCH CONFIGURATION IF EXISTS pt_unaccent;
    """)
