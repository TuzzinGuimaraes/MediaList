"""Vínculos: seguir e solicitações (spec `perfil-social`, ticket 03, Q250, Q259, Q266, Q270, Q274, Q276).

`vinculos`: uma linha por par (seguidor, seguido), nunca a própria conta. `estado`: `pendente`
(pedido a um perfil privado), `aceito` (seguindo) ou `recusado`. `aceito_em` é o início do acesso
(o feed não mostra o que veio antes); `recusado_em` conta os sete dias sem novo pedido. Cancelar
apaga a linha. Sai com qualquer das duas contas.

Os grants do usuário da aplicação vêm dos default privileges (docker/postgres-init).
O downgrade apaga a tabela.

Revision ID: 0024_vinculos
Revises: 0023_atividade
Create Date: 2026-12-01
"""
from alembic import op

revision = '0024_vinculos'
down_revision = '0023_atividade'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE vinculos (
            id_seguidor uuid NOT NULL REFERENCES usuarios (id_usuario) ON DELETE CASCADE,
            id_seguido uuid NOT NULL REFERENCES usuarios (id_usuario) ON DELETE CASCADE,
            estado text NOT NULL
                CONSTRAINT ck_vinculos_estado CHECK (estado IN ('pendente', 'aceito', 'recusado')),
            pedido_em timestamptz NOT NULL DEFAULT now(),
            aceito_em timestamptz,
            recusado_em timestamptz,
            CONSTRAINT pk_vinculos PRIMARY KEY (id_seguidor, id_seguido),
            CONSTRAINT ck_vinculos_a_si_mesmo CHECK (id_seguidor <> id_seguido)
        );
        CREATE INDEX idx_vinculos_seguido ON vinculos (id_seguido, estado);
        """
    )


def downgrade() -> None:
    op.execute('DROP TABLE vinculos')
