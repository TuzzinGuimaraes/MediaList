"""Marcos sociais e Seguimento (spec `perfil-social`, correções da revisão; ADR-0016).

- `vinculos` vira `seguimentos` (o Vínculo do glossário é o das Integrações).
- Uma sequência só, `marcos_sociais`, ordena o que decide as janelas de audiência: `atividades.marco`
  (ao abrir a entrada), `seguimentos.aceito_marco` (no aceite; nulo fora de `aceito`) e
  `atividade_steam.desde_marco` (no consentimento). As janelas comparam marcos, não relógio: um relógio
  que volta não esconde um avanço depois do aceite nem revela uma entrada de antes dele.
  Ordenação e cursor continuam por `(registrado_em, id)`.
- Os existentes recebem marcos na ordem do horário; no empate, aceite e consentimento antes da entrada
  (como o `>=` de antes). Depois, a sequência continua dali.

Os grants do usuário da aplicação (sequência inclusive) vêm dos default privileges (docker/postgres-init).
O downgrade apaga as colunas e a sequência e devolve o nome `vinculos`.

Revision ID: 0028_marcos_sociais
Revises: 0027_atividade_steam
Create Date: 2026-12-03
"""
from alembic import op

revision = '0028_marcos_sociais'
down_revision = '0027_atividade_steam'
branch_labels = None
depends_on = None

#: As restrições da tabela de seguir, pelo nome dela.
_RESTRICOES = ('pk_{}', 'ck_{}_estado', 'ck_{}_a_si_mesmo', '{}_id_seguidor_fkey', '{}_id_seguido_fkey')


def _renomear(de: str, para: str) -> str:
    return '\n'.join([
        f'ALTER TABLE {de} RENAME TO {para};',
        *(f'ALTER TABLE {para} RENAME CONSTRAINT {r.format(de)} TO {r.format(para)};' for r in _RESTRICOES),
        f'ALTER INDEX idx_{de}_seguido RENAME TO idx_{para}_seguido;',
    ])


def upgrade() -> None:
    op.execute(_renomear('vinculos', 'seguimentos'))
    op.execute(
        """
        CREATE SEQUENCE marcos_sociais AS bigint;
        ALTER TABLE atividades ADD COLUMN marco bigint;
        ALTER TABLE seguimentos ADD COLUMN aceito_marco bigint;
        ALTER TABLE atividade_steam ADD COLUMN desde_marco bigint;

        CREATE TEMPORARY TABLE marcos ON COMMIT DROP AS
        SELECT tabela, chave, row_number() OVER (ORDER BY em, prioridade, chave) AS marco FROM (
            SELECT 'a' AS tabela, id_atividade::text AS chave, registrado_em AS em, 1 AS prioridade FROM atividades
            UNION ALL
            SELECT 's', id_seguidor || '/' || id_seguido, aceito_em, 0 FROM seguimentos
            WHERE estado = 'aceito' AND aceito_em IS NOT NULL
            UNION ALL
            SELECT 'c', id_usuario::text, desde, 0 FROM atividade_steam
        ) eventos;
        UPDATE atividades a SET marco = m.marco FROM marcos m
        WHERE m.tabela = 'a' AND m.chave = a.id_atividade::text;
        UPDATE seguimentos s SET aceito_marco = m.marco FROM marcos m
        WHERE m.tabela = 's' AND m.chave = s.id_seguidor || '/' || s.id_seguido;
        UPDATE atividade_steam c SET desde_marco = m.marco FROM marcos m
        WHERE m.tabela = 'c' AND m.chave = c.id_usuario::text;
        SELECT setval('marcos_sociais', COALESCE((SELECT max(marco) FROM marcos), 0) + 1, false);

        ALTER TABLE atividades ALTER COLUMN marco SET DEFAULT nextval('marcos_sociais'),
                               ALTER COLUMN marco SET NOT NULL;
        ALTER TABLE atividade_steam ALTER COLUMN desde_marco SET DEFAULT nextval('marcos_sociais'),
                                    ALTER COLUMN desde_marco SET NOT NULL;
        CREATE INDEX idx_atividades_usuario_marco ON atividades (id_usuario, marco DESC);
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE atividades DROP COLUMN marco;
        ALTER TABLE seguimentos DROP COLUMN aceito_marco;
        ALTER TABLE atividade_steam DROP COLUMN desde_marco;
        DROP SEQUENCE marcos_sociais;
        """
    )
    op.execute(_renomear('seguimentos', 'vinculos'))
