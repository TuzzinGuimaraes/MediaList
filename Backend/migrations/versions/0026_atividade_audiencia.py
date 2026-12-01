"""A audiência da Atividade no registro (spec `perfil-social`, ticket 05).

Dois carimbos na entrada, gravados quando ela é aberta e nunca recalculados:
`perfil_publico` (o autor tinha identidade e estava Público) e `item_compartilhavel` (o Item não
estava privado). Reabrir o perfil ou a obra não republica o que foi registrado fechado. As entradas
existentes ficam `false`: ninguém além do dono as vê sem um vínculo posterior a elas.

O downgrade apaga as colunas.

Revision ID: 0026_atividade_audiencia
Revises: 0025_bloqueios
Create Date: 2026-12-02
"""
from alembic import op

revision = '0026_atividade_audiencia'
down_revision = '0025_bloqueios'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE atividades
            ADD COLUMN perfil_publico boolean NOT NULL DEFAULT false,
            ADD COLUMN item_compartilhavel boolean NOT NULL DEFAULT false
        """
    )


def downgrade() -> None:
    op.execute('ALTER TABLE atividades DROP COLUMN perfil_publico, DROP COLUMN item_compartilhavel')
