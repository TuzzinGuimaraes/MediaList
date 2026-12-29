"""Identidade social (spec `perfil-social`, ticket 01, Q248–Q252 e Q271).

`identidades_sociais`: uma linha por Usuário que aderiu ao perfil social, com o @ (único, estável,
minúsculas, letras, dígitos e `_`, de 3 a 20), o nome de exibição e a visibilidade do perfil. Sem
linha, a conta não tem identidade: é privada e fica fora da busca. Nenhuma conta existente ganha
linha aqui (adesão é escolha expressa). Sai com o Usuário.

O downgrade apaga a tabela.

Revision ID: 0026_identidade_social
Revises: 0025_adulto_jogos_livros
Create Date: 2026-12-01
"""
from alembic import op

revision = '0026_identidade_social'
down_revision = '0025_adulto_jogos_livros'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE identidades_sociais (
            id_usuario uuid PRIMARY KEY REFERENCES usuarios (id_usuario) ON DELETE CASCADE,
            arroba text NOT NULL
                CONSTRAINT uq_identidades_sociais_arroba UNIQUE
                CONSTRAINT ck_identidades_sociais_arroba CHECK (arroba ~ '^[a-z0-9_]{3,20}$'),
            nome_exibicao text NOT NULL
                CONSTRAINT ck_identidades_sociais_nome CHECK (btrim(nome_exibicao) <> ''),
            visibilidade text NOT NULL
                CONSTRAINT ck_identidades_sociais_visibilidade CHECK (visibilidade IN ('publico', 'privado')),
            criada_em timestamptz NOT NULL DEFAULT now()
        );
        """
    )


def downgrade() -> None:
    op.execute('DROP TABLE identidades_sociais;')
