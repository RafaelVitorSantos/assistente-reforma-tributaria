"""aliquota_tributo: alíquotas do IBS (UF e município) e da CBS em tabela versionada, com aprovação

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-23

Até aqui as alíquotas que o validador confere (UB18-10, UB37-10, UB56-10) estavam fixas no código
(`app/analise/regras.py`, `_ALIQUOTAS_*`). Passam para esta tabela:

- uma linha por tributo × ambiente × período de emissão `[vigencia_inicio, vigencia_fim)`;
- `ambiente = 'homologacao'` guarda o valor que a NT aceita **além** do de produção nesse ambiente
  (ex.: "Exceção 3: Em Homologação, em 2026, aceitar também a alíquota do IBS da UF de 2027");
- fonte obrigatória: NT, versão, dispositivo e, quando a NT o indica, o artigo da lei;
- `status`: `aguardando_aprovacao` (padrão de toda linha nova) → `aprovada` ou `rejeitada` por um
  analista fiscal; uma aprovada que outra substitui vira `substituida` e continua na tabela. O
  validador e a calculadora só usam linhas `aprovada`.

Carga inicial:
- os valores que já estavam no código, conferidos com o texto das regras da NT 2025.002 v1.61, entram
  `aprovada` (já eram aplicados; o analista reconfirma pela lista de pendências do PROGRESSO.md);
- os de homologação, que o código não tinha, entram `aguardando_aprovacao`.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NOTA_HOMOLOGACAO = (
    "Exceção 3 da regra: em homologação, em 2026, aceitar também a alíquota de 2027 (para testes)"
)
APROVADO_NA_MIGRACAO = (
    "migração 0017: valor que já estava no código do validador, conferido com o texto da regra"
)

# (tributo, ambiente, início, fim, alíquota %, regra, lei citada pela regra, status)
CARGA = [
    ("IBS_UF", "producao", "2025-01-01", "2027-01-01", "0.1000", "UB18-10", "LC 214/2025 art. 343", "aprovada"),
    ("IBS_UF", "producao", "2027-01-01", "2029-01-01", "0.0500", "UB18-10", "LC 214/2025 art. 344", "aprovada"),
    ("IBS_MUN", "producao", "2025-01-01", "2027-01-01", "0.0000", "UB37-10", "LC 214/2025 art. 343", "aprovada"),
    ("IBS_MUN", "producao", "2027-01-01", "2029-01-01", "0.0500", "UB37-10", "LC 214/2025 art. 344", "aprovada"),
    ("CBS", "producao", "2025-01-01", "2027-01-01", "0.9000", "UB56-10", "LC 214/2025 art. 346", "aprovada"),
    ("IBS_UF", "homologacao", "2026-01-01", "2027-01-01", "0.0500", "UB18-10", None, "aguardando_aprovacao"),
    ("IBS_MUN", "homologacao", "2026-01-01", "2027-01-01", "0.0500", "UB37-10", None, "aguardando_aprovacao"),
]  # fmt: skip


def upgrade() -> None:
    op.execute("""
    CREATE TABLE aliquota_tributo (
        id                bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        versao_tabela     integer  NOT NULL,     -- lote em que a linha entrou (1 = carga inicial)
        tributo           text     NOT NULL CHECK (tributo IN ('IBS_UF', 'IBS_MUN', 'CBS')),
        ambiente          text     NOT NULL DEFAULT 'producao'
                              CHECK (ambiente IN ('producao', 'homologacao')),
        vigencia_inicio   date     NOT NULL,     -- data de emissão do documento
        vigencia_fim      date,                  -- exclusivo
        aliquota          numeric(7, 4) NOT NULL CHECK (aliquota >= 0 AND aliquota <= 100),
        fonte_identificador text   NOT NULL,     -- "NT 2025.002"
        fonte_versao      text     NOT NULL,     -- "1.61"
        fonte_dispositivo text     NOT NULL,     -- "regra UB18-10"
        fonte_lei         text,                  -- "LC 214/2025 art. 343" (quando a regra cita)
        status            text     NOT NULL DEFAULT 'aguardando_aprovacao' CHECK (status IN
                              ('aguardando_aprovacao', 'aprovada', 'rejeitada', 'substituida')),
        analista          text,
        decidido_em       timestamptz,
        nota              text,
        substituida_por   bigint   REFERENCES aliquota_tributo(id),
        criado_em         timestamptz NOT NULL DEFAULT now(),
        vigencia daterange GENERATED ALWAYS AS (daterange(vigencia_inicio, vigencia_fim, '[)')) STORED,
        CHECK (vigencia_fim IS NULL OR vigencia_fim > vigencia_inicio),
        CHECK (status NOT IN ('aprovada', 'rejeitada') OR (analista IS NOT NULL
               AND decidido_em IS NOT NULL))
    );
    CREATE INDEX aliquota_tributo_busca_idx ON aliquota_tributo (tributo, ambiente, status);
    -- duas linhas aprovadas do mesmo tributo e ambiente não cobrem o mesmo dia
    ALTER TABLE aliquota_tributo ADD CONSTRAINT aliquota_aprovada_sem_sobreposicao
        EXCLUDE USING gist (tributo WITH =, ambiente WITH =, vigencia WITH &&)
        WHERE (status = 'aprovada');
    """)
    insere = sa.text("""
        INSERT INTO aliquota_tributo (versao_tabela, tributo, ambiente, vigencia_inicio,
            vigencia_fim, aliquota, fonte_identificador, fonte_versao, fonte_dispositivo,
            fonte_lei, status, analista, decidido_em, nota)
        VALUES (1, :trib, :amb, CAST(:ini AS date), CAST(:fim AS date), CAST(:aliq AS numeric),
            'NT 2025.002', '1.61', :disp, :lei, :status, :analista,
            CASE WHEN :status = 'aprovada' THEN now() END, :nota)
    """)
    for trib, amb, ini, fim, aliq, regra, lei, status in CARGA:
        aprovada = status == "aprovada"
        op.get_bind().execute(
            insere,
            {
                "trib": trib,
                "amb": amb,
                "ini": ini,
                "fim": fim,
                "aliq": aliq,
                "disp": f"regra {regra}",
                "lei": lei,
                "status": status,
                "analista": APROVADO_NA_MIGRACAO if aprovada else None,
                "nota": None if aprovada else NOTA_HOMOLOGACAO,
            },
        )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS aliquota_tributo")
