"""nt_cronograma: datas de homologação (teste) e de produção de cada alteração de uma versão de NT

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-23

O cronograma de cada versão de NT já era extraído do PDF oficial (tabela "Histórico de alterações /
cronograma"), mas ficava só em JSON (`documento_fonte.metadados->'cronograma'`) e num trecho citável
(`chave_dispositivo = 'cronograma'`). Esta tabela o torna consultável por ambiente:

- uma linha por (alteração do cronograma × ambiente × data escrita na NT);
- `ambiente`: 'homologacao' (a coluna "teste" da NT) ou 'producao';
- `valor_fonte`: a data como a NT a escreve; `inicio` + `precisao` é a leitura dela; `ate = true`
  quando a NT diz "até <data>" (prazo, não início: quem consulta não deve tratar como início);
- `trecho_id`: o trecho `cronograma` da mesma versão, que é o que se cita.

Nada é apagado nem sobrescrito: cada versão da NT tem o próprio cronograma, e a versão antiga
continua com o dela (o documento antigo fica `substituido`). O preenchimento inicial vem do JSON
que já está na base; a ingestão grava as linhas das versões novas (`chatrt_ingest.nt.pipeline_nt`).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Mesma leitura usada pela ingestão (chatrt_ingest/nt/pipeline_nt.py, CRONOGRAMA_SQL).
PREENCHER = """
INSERT INTO nt_cronograma (documento_id, linha, versao_alteracao, descricao, regras, excecoes,
    ambiente, valor_fonte, inicio, precisao, ate, pagina, trecho_id)
SELECT d.id, l.ord::smallint, coalesce(l.item->>'versao', d.versao), nullif(l.item->>'descricao', ''),
       coalesce(ARRAY(SELECT jsonb_array_elements_text(l.item->'regras')), '{}'),
       coalesce(ARRAY(SELECT jsonb_array_elements_text(l.item->'excecoes')), '{}'),
       a.ambiente, dt->>'valor', nullif(dt->>'inicio', '')::date, nullif(dt->>'precisao', ''),
       coalesce((dt->>'ate')::boolean, false), (l.item->>'pagina')::int,
       (SELECT min(t.id) FROM trecho t
         WHERE t.documento_id = d.id AND t.chave_dispositivo = 'cronograma')
FROM documento_fonte d
CROSS JOIN LATERAL jsonb_array_elements(coalesce(d.metadados->'cronograma', '[]'::jsonb))
     WITH ORDINALITY AS l(item, ord)
CROSS JOIN LATERAL (VALUES ('homologacao', 'teste'), ('producao', 'producao')) AS a(ambiente, chave)
CROSS JOIN LATERAL jsonb_array_elements(coalesce(l.item->a.chave, '[]'::jsonb)) AS dt
WHERE d.tipo = 'nt' AND dt->>'valor' IS NOT NULL
ON CONFLICT DO NOTHING
"""


def upgrade() -> None:
    op.execute("""
    CREATE TABLE nt_cronograma (
        id               bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        documento_id     bigint   NOT NULL REFERENCES documento_fonte(id) ON DELETE CASCADE,
        linha            smallint NOT NULL,      -- ordem da alteração no cronograma da versão
        versao_alteracao text     NOT NULL,      -- versão da NT que introduziu a alteração
        descricao        text,
        regras           text[]   NOT NULL DEFAULT '{}',
        excecoes         text[]   NOT NULL DEFAULT '{}',
        ambiente         text     NOT NULL CHECK (ambiente IN ('homologacao', 'producao')),
        valor_fonte      text     NOT NULL,      -- a data como está na NT ("01/07/2026")
        inicio           date,
        precisao         text     CHECK (precisao IN ('dia', 'mes', 'ano')),
        ate              boolean  NOT NULL DEFAULT false,  -- a NT diz "até <data>"
        pagina           integer,
        trecho_id        bigint   REFERENCES trecho(id),
        UNIQUE (documento_id, linha, ambiente, valor_fonte),
        CHECK ((inicio IS NULL) = (precisao IS NULL))
    );
    CREATE INDEX nt_cronograma_documento_idx ON nt_cronograma (documento_id, linha);
    CREATE INDEX nt_cronograma_regras_idx ON nt_cronograma USING gin (regras);
    COMMENT ON TABLE nt_cronograma IS
        'Cronograma de cada versão de NT por ambiente (homologação = coluna "teste" da NT).';
    """)
    op.execute(PREENCHER)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS nt_cronograma")
