"""Bloqueios (spec `perfil-social`, ticket 04, Q260–262, Q276).

`bloqueios`: quem bloqueou (`id_autor`) e quem foi bloqueado, uma linha por par, nunca a própria conta.
Vale nos dois sentidos enquanto existir: nenhum dos dois acha o outro na busca, lê o perfil ou segue.
Desbloquear apaga a linha; nada é restaurado. Sai com qualquer das duas contas.

Os grants do usuário da aplicação vêm dos default privileges (docker/postgres-init).
O downgrade apaga a tabela.

Revision ID: 0025_bloqueios
Revises: 0024_vinculos
Create Date: 2026-12-02
"""
from alembic import op

revision = '0025_bloqueios'
down_revision = '0024_vinculos'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE bloqueios (
            id_autor uuid NOT NULL REFERENCES usuarios (id_usuario) ON DELETE CASCADE,
            id_bloqueado uuid NOT NULL REFERENCES usuarios (id_usuario) ON DELETE CASCADE,
            criado_em timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT pk_bloqueios PRIMARY KEY (id_autor, id_bloqueado),
            CONSTRAINT ck_bloqueios_a_si_mesmo CHECK (id_autor <> id_bloqueado)
        );
        CREATE INDEX idx_bloqueios_bloqueado ON bloqueios (id_bloqueado);
        """
    )


def downgrade() -> None:
    op.execute('DROP TABLE bloqueios')
