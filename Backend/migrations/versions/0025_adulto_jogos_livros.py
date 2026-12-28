"""Marcação de conteúdo adulto em jogos e livros.

- `jogos.adulto`: conteúdo sexual explícito/NSFW vindo das tags do RAWG, ESRB Adults Only
  ou descritor da loja Steam (`content_descriptors.ids` = 3).
- `livros.adulto`: conteúdo erótico/adulto identificado pelos `subjects` do Open Library.

Usadas com as marcações já existentes de anime, mangá, filme e série para ocultar obras
adultas/sexuais do Início (e de Sugestões/Relações).

O downgrade apaga as colunas.

Revision ID: 0025_adulto_jogos_livros
Revises: 0024_livros
Create Date: 2026-12-28
"""
from alembic import op

revision = '0025_adulto_jogos_livros'
down_revision = '0024_livros'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        ALTER TABLE jogos ADD COLUMN adulto boolean NOT NULL DEFAULT false;

        ALTER TABLE livros ADD COLUMN adulto boolean NOT NULL DEFAULT false;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        ALTER TABLE livros DROP COLUMN adulto;

        ALTER TABLE jogos DROP COLUMN adulto;
        """
    )
