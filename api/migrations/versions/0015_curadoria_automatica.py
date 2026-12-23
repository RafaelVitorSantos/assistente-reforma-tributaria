"""curadoria automática: NT nova e aviso do Portal DF-e resolvidos pelo LLM com revalidação

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-22

- `curadoria_automatica`: cada item que o coletor resolveu sozinho (NT nova fora de `FONTES_NT`,
  aviso sem efeito no `efeitos.yaml`). Guarda as duas leituras independentes do LLM, o veredito
  (`aceita`: as leituras concordam e os fatos estão no texto oficial; `incerta`: não; `fora_do_escopo`:
  as duas dizem que a NT não é de NF-e/NFC-e) e o que foi aplicado. `desfeita_em` marca o item
  desfeito na tela de Ingestão: ele volta para a curadoria manual e não é reaplicado.
- `aviso_efeito.origem`: 'yaml' (curadoria manual, `efeitos.yaml`) ou 'automatica'. A sincronização
  com o YAML só apaga as linhas 'yaml'; um efeito do YAML para a mesma NT e versão substitui o
  automático.
- `aviso_efeito.efeito` aceita 'incerto': as leituras não concordaram (ou o efeito é uma suspensão,
  que a base não representa); as regras daquela versão da NT ficam `incerta`.
- `regra_vigencia.antes_do_aviso`: como a linha estava antes do último efeito de aviso que a
  alterou (situação, datas, precisão, fonte, nota). Desfazer um efeito automático restaura daqui.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE curadoria_automatica (
        id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        tipo        text NOT NULL CHECK (tipo IN ('nt', 'aviso')),
        chave       text NOT NULL,                 -- "2026.011" ou o id do aviso ("3030")
        criada_em   timestamptz NOT NULL DEFAULT now(),
        leitura_1   jsonb NOT NULL,
        leitura_2   jsonb NOT NULL,
        veredito    text NOT NULL CHECK (veredito IN ('aceita', 'incerta', 'fora_do_escopo')),
        motivo      text,                          -- por que ficou incerta
        aplicado    jsonb NOT NULL DEFAULT '{}',   -- configuração da NT ou efeitos do aviso
        desfeita_em timestamptz
    );
    CREATE UNIQUE INDEX curadoria_automatica_ativa_idx
        ON curadoria_automatica (tipo, chave) WHERE desfeita_em IS NULL;

    ALTER TABLE regra_vigencia ADD COLUMN antes_do_aviso jsonb;

    ALTER TABLE aviso_efeito
        ADD COLUMN origem text NOT NULL DEFAULT 'yaml' CHECK (origem IN ('yaml', 'automatica'));
    ALTER TABLE aviso_efeito DROP CONSTRAINT aviso_efeito_efeito_check;
    ALTER TABLE aviso_efeito DROP CONSTRAINT aviso_efeito_check;
    ALTER TABLE aviso_efeito ADD CONSTRAINT aviso_efeito_efeito_check
        CHECK (efeito IN ('adia', 'suspende', 'incerto'));
    ALTER TABLE aviso_efeito ADD CONSTRAINT aviso_efeito_check
        CHECK (efeito <> 'adia' OR data_nova IS NOT NULL);
    """)


def downgrade() -> None:
    op.execute("""
    DELETE FROM aviso_efeito WHERE origem = 'automatica' OR efeito = 'incerto';
    ALTER TABLE aviso_efeito DROP CONSTRAINT aviso_efeito_check;
    ALTER TABLE aviso_efeito DROP CONSTRAINT aviso_efeito_efeito_check;
    ALTER TABLE aviso_efeito ADD CONSTRAINT aviso_efeito_efeito_check
        CHECK (efeito IN ('adia', 'suspende'));
    ALTER TABLE aviso_efeito ADD CONSTRAINT aviso_efeito_check
        CHECK (efeito = 'suspende' OR data_nova IS NOT NULL);
    ALTER TABLE aviso_efeito DROP COLUMN origem;
    ALTER TABLE regra_vigencia DROP COLUMN antes_do_aviso;
    DROP TABLE curadoria_automatica;
    """)
