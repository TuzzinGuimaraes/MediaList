"""Atividade Steam autorizada (spec `perfil-social`, ticket 06).

- `atividade_steam`: o consentimento do Usuário, com o `steamid` da conta consentida e `desde`. Sem linha,
  desligado (o padrão). Vínculo Steam com outro `steamid` invalida o consentimento.
- `atividade_steam_referencias`: por Item de jogo, as horas da última leitura válida e quando, sob o
  consentimento atual (apagar o consentimento leva as referências; excluir o Item também).
- `atividades.tipo` ganha `horas`: o delta entre duas leituras da Steam (origem Steam, de→para).

Os grants do usuário da aplicação vêm dos default privileges (docker/postgres-init).
O downgrade apaga as entradas `horas` e as duas tabelas.

Revision ID: 0027_atividade_steam
Revises: 0026_atividade_audiencia
Create Date: 2026-12-02
"""
from alembic import op

revision = '0027_atividade_steam'
down_revision = '0026_atividade_audiencia'
branch_labels = None
depends_on = None

_TIPOS = "'adicao', 'estado', 'avanco', 'conclusao'"


def upgrade() -> None:
    op.execute(
        f"""
        ALTER TABLE atividades DROP CONSTRAINT ck_atividades_tipo,
            ADD CONSTRAINT ck_atividades_tipo CHECK (tipo IN ({_TIPOS}, 'horas'));
        CREATE TABLE atividade_steam (
            id_usuario uuid PRIMARY KEY REFERENCES usuarios (id_usuario) ON DELETE CASCADE,
            steamid text NOT NULL,
            desde timestamptz NOT NULL DEFAULT clock_timestamp()
        );
        CREATE TABLE atividade_steam_referencias (
            id_lista uuid PRIMARY KEY REFERENCES lista_usuarios (id_lista) ON DELETE CASCADE,
            id_usuario uuid NOT NULL REFERENCES atividade_steam (id_usuario) ON DELETE CASCADE,
            horas integer NOT NULL CONSTRAINT ck_atividade_steam_referencias_horas CHECK (horas >= 0),
            lido_em timestamptz NOT NULL DEFAULT clock_timestamp()
        );
        CREATE INDEX idx_atividade_steam_referencias_usuario ON atividade_steam_referencias (id_usuario);
        """
    )


def downgrade() -> None:
    op.execute(
        f"""
        DROP TABLE atividade_steam_referencias;
        DROP TABLE atividade_steam;
        DELETE FROM atividades WHERE tipo = 'horas';
        ALTER TABLE atividades DROP CONSTRAINT ck_atividades_tipo,
            ADD CONSTRAINT ck_atividades_tipo CHECK (tipo IN ({_TIPOS}));
        """
    )
