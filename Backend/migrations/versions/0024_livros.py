"""Tipo de mídia `livro` e tabela `livros` (spec `livros`, ADR 0018).

- `tipo_midia`: registra `livro`.
- `livros`: tabela filha de `midias` com `openlibrary_key` (UNIQUE, ex.: `OL17930368W`),
  `isbn13` (UNIQUE), páginas, autor, idioma original e popularidade da fonte (`readinglog_count`).
- `generos`: amplia `ck_generos_aplicavel_a` para incluir `livro`, habilita gêneros compatíveis
  e adiciona gêneros literários essenciais.
- `vw_perfil_usuario`: acrescenta `total_livros` no fim (mantendo grants via CREATE OR REPLACE).
- `importacao_cursor` e `vinculos_origem`: aceitam `livro`.

Revision ID: 0024_livros
Revises: 0023_series
Create Date: 2026-12-16
"""
from alembic import op

revision = '0024_livros'
down_revision = '0023_series'
branch_labels = None
depends_on = None

_GENEROS_COMUNS = (
    'Ação', 'Aventura', 'Comédia', 'Crime', 'Drama', 'Fantasia',
    'Ficção Científica', 'Guerra', 'História', 'Mistério', 'Música',
    'Romance', 'Suspense', 'Terror',
)

_GENEROS_NOVOS = (
    ('Biografia', 'Biografias, autobiografias e memórias'),
    ('Clássico', 'Obras clássicas da literatura'),
    ('Desenvolvimento Pessoal', 'Hábitos, produtividade e autoconhecimento'),
    ('Ficção', 'Obras literárias de ficção'),
    ('Filosofia', 'Ensaios e tratados filosóficos'),
    ('Infantil', 'Literatura voltada ao público infantil'),
    ('Jovem Adulto', 'Literatura voltada ao público jovem adulto'),
    ('Não-ficção', 'Obras informativas, ensaios e relatos reais'),
    ('Negócios', 'Administração, finanças e empreendedorismo'),
    ('Poesia', 'Livros de poemas e antologias poéticas'),
    ('Psicologia', 'Comportamento humano e psicologia'),
)


def _perfil(com_livros: bool) -> str:
    extra = (
        ",\n            count(DISTINCT lu.id_midia) FILTER (WHERE tm.nome_tipo = 'livro') AS total_livros"
        if com_livros
        else ''
    )
    return f"""
        SELECT
            u.id_usuario,
            u.nome_completo,
            u.email,
            u.foto_perfil,
            u.biografia,
            u.data_cadastro,
            count(DISTINCT lu.id_midia) AS total_midias,
            count(DISTINCT lu.id_midia) FILTER (WHERE tm.nome_tipo = 'anime') AS total_animes,
            count(DISTINCT lu.id_midia) FILTER (WHERE tm.nome_tipo = 'manga') AS total_mangas,
            count(DISTINCT lu.id_midia) FILTER (WHERE tm.nome_tipo = 'jogo') AS total_jogos,
            round(avg(lu.nota_usuario), 2) AS nota_media_usuario,
            count(DISTINCT lu.id_midia) FILTER (WHERE lu.favorito) AS total_favoritos,
            u.nivel_acesso,
            count(DISTINCT lu.id_midia) FILTER (WHERE tm.nome_tipo = 'filme') AS total_filmes,
            count(DISTINCT lu.id_midia) FILTER (WHERE tm.nome_tipo = 'serie') AS total_series{extra}
        FROM usuarios u
        LEFT JOIN lista_usuarios lu ON lu.id_usuario = u.id_usuario
        LEFT JOIN midias m ON m.id_midia = lu.id_midia
        LEFT JOIN tipo_midia tm ON tm.id_tipo = m.id_tipo
        GROUP BY u.id_usuario
    """


def upgrade() -> None:
    comuns_sql = ', '.join(f"'{g}'" for g in _GENEROS_COMUNS)
    novos_sql = ',\n            '.join(f"('{nome}', '{desc}', '{{livro}}')" for nome, desc in _GENEROS_NOVOS)
    op.execute(
        f"""
        INSERT INTO tipo_midia (nome_tipo, label) VALUES ('livro', 'Livro')
        ON CONFLICT (nome_tipo) DO NOTHING;

        CREATE TABLE livros (
            id_midia uuid PRIMARY KEY REFERENCES midias (id_midia) ON DELETE CASCADE,
            status_livro text NOT NULL DEFAULT 'publicado'
                CONSTRAINT ck_livros_status_livro CHECK (status_livro IN (
                    'publicado', 'anunciado', 'cancelado'
                )),
            numero_paginas integer CONSTRAINT ck_livros_numero_paginas CHECK (numero_paginas >= 0),
            autor text,
            idioma_original text,
            isbn13 text CONSTRAINT uk_livros_isbn13 UNIQUE,
            openlibrary_key text CONSTRAINT uk_livros_openlibrary_key UNIQUE,
            popularidade_fonte double precision
                CONSTRAINT ck_livros_popularidade_fonte CHECK (popularidade_fonte >= 0)
        );
        CREATE INDEX idx_livros_status_livro ON livros (status_livro);
        CREATE INDEX idx_livros_autor ON livros (autor);

        ALTER TABLE generos DROP CONSTRAINT ck_generos_aplicavel_a;
        ALTER TABLE generos ADD CONSTRAINT ck_generos_aplicavel_a
            CHECK (aplicavel_a <@ ARRAY['anime', 'manga', 'jogo', 'filme', 'serie', 'livro']::text[]);

        UPDATE generos
        SET aplicavel_a = array_append(aplicavel_a, 'livro')
        WHERE nome_genero IN ({comuns_sql}) AND NOT ('livro' = ANY(aplicavel_a));

        INSERT INTO generos (nome_genero, descricao, aplicavel_a) VALUES
            {novos_sql}
        ON CONFLICT (nome_genero) DO UPDATE
            SET aplicavel_a = CASE
                WHEN 'livro' = ANY(generos.aplicavel_a) THEN generos.aplicavel_a
                ELSE array_append(generos.aplicavel_a, 'livro')
            END;

        CREATE OR REPLACE VIEW vw_perfil_usuario AS {_perfil(com_livros=True)};

        ALTER TABLE importacao_cursor DROP CONSTRAINT ck_importacao_cursor_tipo;
        ALTER TABLE importacao_cursor ADD CONSTRAINT ck_importacao_cursor_tipo
            CHECK (tipo_midia IN ('anime', 'manga', 'jogo', 'filme', 'serie', 'livro'));

        ALTER TABLE vinculos_origem DROP CONSTRAINT ck_vinculos_origem_tipo;
        ALTER TABLE vinculos_origem ADD CONSTRAINT ck_vinculos_origem_tipo
            CHECK (tipo IN ('anime', 'manga', 'jogo', 'filme', 'serie', 'livro'));
        """
    )


def downgrade() -> None:
    novos_nomes = ', '.join(f"'{nome}'" for nome, _ in _GENEROS_NOVOS)
    op.execute(
        f"""
        DELETE FROM vinculos_origem WHERE tipo = 'livro';
        ALTER TABLE vinculos_origem DROP CONSTRAINT ck_vinculos_origem_tipo;
        ALTER TABLE vinculos_origem ADD CONSTRAINT ck_vinculos_origem_tipo
            CHECK (tipo IN ('anime', 'manga', 'jogo', 'filme', 'serie'));

        DELETE FROM importacao_cursor WHERE tipo_midia = 'livro';
        ALTER TABLE importacao_cursor DROP CONSTRAINT ck_importacao_cursor_tipo;
        ALTER TABLE importacao_cursor ADD CONSTRAINT ck_importacao_cursor_tipo
            CHECK (tipo_midia IN ('anime', 'manga', 'jogo', 'filme', 'serie'));

        DROP VIEW vw_perfil_usuario;
        CREATE VIEW vw_perfil_usuario AS {_perfil(com_livros=False)};

        UPDATE generos SET aplicavel_a = array_remove(aplicavel_a, 'livro')
        WHERE 'livro' = ANY(aplicavel_a);
        DELETE FROM generos WHERE nome_genero IN ({novos_nomes}) AND aplicavel_a = '{{}}';

        ALTER TABLE generos DROP CONSTRAINT ck_generos_aplicavel_a;
        ALTER TABLE generos ADD CONSTRAINT ck_generos_aplicavel_a
            CHECK (aplicavel_a <@ ARRAY['anime', 'manga', 'jogo', 'filme', 'serie']::text[]);

        DELETE FROM midias WHERE id_tipo = (SELECT id_tipo FROM tipo_midia WHERE nome_tipo = 'livro');
        DROP TABLE livros;
        DELETE FROM tipo_midia WHERE nome_tipo = 'livro';
        """
    )
