"""Tipo de mídia `serie` e tabela `series` (spec `series`, ADR 0017).

- `tipo_midia`: registra `serie`.
- `series`: tabela filha de `midias` com `tmdb_id` (UNIQUE), `imdb_id` (UNIQUE), temporadas,
  episódios, episódios lançados, próximo episódio, duração do episódio, emissora, criador,
  idioma original, trailer, flag `adulto` e popularidade da fonte.
- `generos`: amplia `ck_generos_aplicavel_a` para incluir `serie` e habilita gêneros compatíveis.
- `vw_perfil_usuario`: acrescenta `total_series` no fim (mantendo grants via CREATE OR REPLACE).
- `importacao_cursor` e `vinculos_origem`: aceitam `serie`.

Revision ID: 0023_series
Revises: 0022_filmes
Create Date: 2026-12-16
"""
from alembic import op

revision = '0023_series'
down_revision = '0022_filmes'
branch_labels = None
depends_on = None

_GENEROS_SERIES = (
    'Ação', 'Aventura', 'Comédia', 'Drama', 'Fantasia', 'Ficção Científica',
    'Romance', 'Mistério', 'Terror', 'Música', 'Animação', 'Crime',
    'Documentário', 'Família', 'Faroeste', 'Guerra', 'História', 'Suspense',
)


def _perfil(com_series: bool) -> str:
    extra = (
        ",\n            count(DISTINCT lu.id_midia) FILTER (WHERE tm.nome_tipo = 'serie') AS total_series"
        if com_series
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
            count(DISTINCT lu.id_midia) FILTER (WHERE tm.nome_tipo = 'filme') AS total_filmes{extra}
        FROM usuarios u
        LEFT JOIN lista_usuarios lu ON lu.id_usuario = u.id_usuario
        LEFT JOIN midias m ON m.id_midia = lu.id_midia
        LEFT JOIN tipo_midia tm ON tm.id_tipo = m.id_tipo
        GROUP BY u.id_usuario
    """


def upgrade() -> None:
    generos_sql = ', '.join(f"'{g}'" for g in _GENEROS_SERIES)
    op.execute(
        f"""
        INSERT INTO tipo_midia (nome_tipo, label) VALUES ('serie', 'Série')
        ON CONFLICT (nome_tipo) DO NOTHING;

        CREATE TABLE series (
            id_midia uuid PRIMARY KEY REFERENCES midias (id_midia) ON DELETE CASCADE,
            status_serie text NOT NULL DEFAULT 'em_exibicao'
                CONSTRAINT ck_series_status_serie CHECK (status_serie IN (
                    'em_exibicao', 'finalizado', 'cancelado', 'em_producao', 'anunciado'
                )),
            numero_temporadas integer CONSTRAINT ck_series_numero_temporadas CHECK (numero_temporadas >= 0),
            numero_episodios integer CONSTRAINT ck_series_numero_episodios CHECK (numero_episodios >= 0),
            episodios_lancados integer CONSTRAINT ck_series_episodios_lancados CHECK (episodios_lancados >= 0),
            proximo_episodio_em timestamptz,
            duracao_episodio integer CONSTRAINT ck_series_duracao_episodio CHECK (duracao_episodio >= 0),
            emissora text,
            criador text,
            idioma_original text,
            trailer_url text,
            adulto boolean NOT NULL DEFAULT false,
            popularidade_fonte double precision
                CONSTRAINT ck_series_popularidade_fonte CHECK (popularidade_fonte >= 0),
            tmdb_id integer CONSTRAINT uk_series_tmdb_id UNIQUE,
            imdb_id text CONSTRAINT uk_series_imdb_id UNIQUE
        );
        CREATE INDEX idx_series_status_serie ON series (status_serie);
        CREATE INDEX idx_series_emissora ON series (emissora);

        ALTER TABLE generos DROP CONSTRAINT ck_generos_aplicavel_a;
        ALTER TABLE generos ADD CONSTRAINT ck_generos_aplicavel_a
            CHECK (aplicavel_a <@ ARRAY['anime', 'manga', 'jogo', 'filme', 'serie']::text[]);

        UPDATE generos
        SET aplicavel_a = array_append(aplicavel_a, 'serie')
        WHERE nome_genero IN ({generos_sql}) AND NOT ('serie' = ANY(aplicavel_a));

        CREATE OR REPLACE VIEW vw_perfil_usuario AS {_perfil(com_series=True)};

        ALTER TABLE importacao_cursor DROP CONSTRAINT ck_importacao_cursor_tipo;
        ALTER TABLE importacao_cursor ADD CONSTRAINT ck_importacao_cursor_tipo
            CHECK (tipo_midia IN ('anime', 'manga', 'jogo', 'filme', 'serie'));

        ALTER TABLE vinculos_origem DROP CONSTRAINT ck_vinculos_origem_tipo;
        ALTER TABLE vinculos_origem ADD CONSTRAINT ck_vinculos_origem_tipo
            CHECK (tipo IN ('anime', 'manga', 'jogo', 'filme', 'serie'));
        """
    )


def downgrade() -> None:
    op.execute(
        f"""
        DELETE FROM vinculos_origem WHERE tipo = 'serie';
        ALTER TABLE vinculos_origem DROP CONSTRAINT ck_vinculos_origem_tipo;
        ALTER TABLE vinculos_origem ADD CONSTRAINT ck_vinculos_origem_tipo
            CHECK (tipo IN ('anime', 'manga', 'jogo', 'filme'));

        DELETE FROM importacao_cursor WHERE tipo_midia = 'serie';
        ALTER TABLE importacao_cursor DROP CONSTRAINT ck_importacao_cursor_tipo;
        ALTER TABLE importacao_cursor ADD CONSTRAINT ck_importacao_cursor_tipo
            CHECK (tipo_midia IN ('anime', 'manga', 'jogo', 'filme'));

        DROP VIEW vw_perfil_usuario;
        CREATE VIEW vw_perfil_usuario AS {_perfil(com_series=False)};

        UPDATE generos SET aplicavel_a = array_remove(aplicavel_a, 'serie')
        WHERE 'serie' = ANY(aplicavel_a);

        ALTER TABLE generos DROP CONSTRAINT ck_generos_aplicavel_a;
        ALTER TABLE generos ADD CONSTRAINT ck_generos_aplicavel_a
            CHECK (aplicavel_a <@ ARRAY['anime', 'manga', 'jogo', 'filme']::text[]);

        DELETE FROM midias WHERE id_tipo = (SELECT id_tipo FROM tipo_midia WHERE nome_tipo = 'serie');
        DROP TABLE series;
        DELETE FROM tipo_midia WHERE nome_tipo = 'serie';
        """
    )
