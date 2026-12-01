"""Atividade: o histórico próprio de mudanças confirmadas na Lista (spec `perfil-social`, ticket 02).

`atividades` guarda uma entrada por obra e confirmação (adição, mudança de estado, avanço de
Progresso, conclusão), com o autor, o Item e quando foi registrada e atualizada (o agrupamento
de avanços atualiza a entrada aberta). A visibilidade a terceiros é decidida na leitura, pelo
estado atual do Item; aqui só fica `oculta`, a escolha do dono. A FK para o Item leva as
entradas junto: excluir o Item ou a conta (que exclui os Itens) remove o histórico dele.

Os grants do usuário da aplicação vêm dos default privileges (docker/postgres-init).
O downgrade apaga a tabela.

Revision ID: 0023_atividade
Revises: 0022_identidade_social
Create Date: 2026-12-01
"""
from alembic import op

revision = '0023_atividade'
down_revision = '0022_identidade_social'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE atividades (
            id_atividade uuid PRIMARY KEY DEFAULT uuidv7(),
            id_usuario uuid NOT NULL REFERENCES usuarios (id_usuario) ON DELETE CASCADE,
            id_lista uuid NOT NULL REFERENCES lista_usuarios (id_lista) ON DELETE CASCADE,
            tipo text NOT NULL
                CONSTRAINT ck_atividades_tipo CHECK (tipo IN ('adicao', 'estado', 'avanco', 'conclusao')),
            status_consumo text NOT NULL,
            progresso_de integer CONSTRAINT ck_atividades_progresso_de CHECK (progresso_de >= 0),
            progresso_para integer CONSTRAINT ck_atividades_progresso_para CHECK (progresso_para >= 0),
            oculta boolean NOT NULL DEFAULT false,
            registrado_em timestamptz NOT NULL DEFAULT clock_timestamp(),
            atualizado_em timestamptz NOT NULL DEFAULT clock_timestamp()
        );
        CREATE INDEX idx_atividades_usuario_registro ON atividades (id_usuario, registrado_em DESC, id_atividade DESC);
        CREATE INDEX idx_atividades_lista ON atividades (id_lista, registrado_em, id_atividade);
        """
    )


def downgrade() -> None:
    op.execute('DROP TABLE atividades')
