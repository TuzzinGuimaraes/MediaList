"""Tipo de mídia `filme`, tabela `filmes`, rótulo `assistido` e CHECKs do Letterboxd (spec `filmes`, ADR 0016).

- `tipo_midia`: registra `filme`.
- `filmes`: tabela filha de `midias` com `tmdb_id` (UNIQUE), `imdb_id` (UNIQUE), duração,
  diretor, idioma original, trailer, flag `adulto`, popularidade da fonte e `colecao_tmdb_id`.
- `generos`: amplia `ck_generos_aplicavel_a` para incluir `filme`, habilita gêneros comuns e
  adiciona os gêneros próprios de cinema.
- `lista_usuarios` e `vw_midias_populares`: adicionam o rótulo `assistido` (Concluído de filme).
- `vw_perfil_usuario`: acrescenta `total_filmes` no fim (mantendo grants via CREATE OR REPLACE).
- `importacao_cursor`: aceita `filme`.
- `integracoes`, `importacao_previas` e `vinculos_origem`: aceitam plataforma `letterboxd` e tipo `filme`.

Revision ID: 0022_filmes
Revises: 0021_conquistas
Create Date: 2026-12-15
"""
from alembic import op

revision = '0022_filmes'
down_revision = '0021_conquistas'
branch_labels = None
depends_on = None

_GENEROS_COMUNS = (
    'Ação', 'Aventura', 'Comédia', 'Drama', 'Fantasia',
    'Ficção Científica', 'Romance', 'Mistério', 'Terror', 'Música',
)

_GENEROS_NOVOS = (
    ('Animação', 'Filmes e obras de animação'),
    ('Crime', 'Histórias policiais e de crime'),
    ('Documentário', 'Obras documentais e não-ficção'),
    ('Família', 'Filmes voltados para toda a família'),
    ('Faroeste', 'Histórias ambientadas no Velho Oeste'),
    ('Guerra', 'Conflitos militares e histórias de guerra'),
    ('História', 'Dramas e relatos históricos'),
    ('Suspense', 'Tensão psicológica e thriller'),
)


def _populares(com_assistido: bool) -> str:
    rotulos = "'completo', 'lido', 'zerado', 'platinado', 'assistido'" if com_assistido else (
        "'completo', 'lido', 'zerado', 'platinado'"
    )
    return f"""
        SELECT
            m.id_midia,
            m.codigo_midia,
            tm.nome_tipo AS tipo,
            tm.label AS tipo_label,
            m.titulo_original,
            m.titulo_romaji,
            m.poster_url,
            n.nota_media,
            m.nota_fonte,
            count(DISTINCT lu.id_usuario) AS total_usuarios,
            count(DISTINCT lu.id_usuario) FILTER (
                WHERE lu.status_consumo IN ({rotulos})
            ) AS usuarios_concluiram,
            count(DISTINCT lu.id_usuario) FILTER (WHERE lu.favorito) AS total_favoritos,
            string_agg(DISTINCT g.nome_genero, ', ' ORDER BY g.nome_genero) AS generos,
            m.titulo_ingles
        FROM midias m
        JOIN tipo_midia tm ON tm.id_tipo = m.id_tipo
        JOIN vw_notas_midia n ON n.id_midia = m.id_midia
        JOIN lista_usuarios lu ON lu.id_midia = m.id_midia
        LEFT JOIN midias_generos mg ON mg.id_midia = m.id_midia
        LEFT JOIN generos g ON g.id_genero = mg.id_genero
        GROUP BY m.id_midia, tm.nome_tipo, tm.label, n.nota_media
        ORDER BY total_usuarios DESC, n.nota_media DESC NULLS LAST
    """


def _perfil(com_filmes: bool) -> str:
    extra = (
        ",\n            count(DISTINCT lu.id_midia) FILTER (WHERE tm.nome_tipo = 'filme') AS total_filmes"
        if com_filmes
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
            u.nivel_acesso{extra}
        FROM usuarios u
        LEFT JOIN lista_usuarios lu ON lu.id_usuario = u.id_usuario
        LEFT JOIN midias m ON m.id_midia = lu.id_midia
        LEFT JOIN tipo_midia tm ON tm.id_tipo = m.id_tipo
        GROUP BY u.id_usuario
    """


def upgrade() -> None:
    comuns_sql = ', '.join(f"'{g}'" for g in _GENEROS_COMUNS)
    novos_sql = ',\n            '.join(f"('{nome}', '{desc}', '{{filme}}')" for nome, desc in _GENEROS_NOVOS)
    op.execute(
        f"""
        INSERT INTO tipo_midia (nome_tipo, label) VALUES ('filme', 'Filme')
        ON CONFLICT (nome_tipo) DO NOTHING;

        CREATE TABLE filmes (
            id_midia uuid PRIMARY KEY REFERENCES midias (id_midia) ON DELETE CASCADE,
            status_filme text NOT NULL DEFAULT 'lancado'
                CONSTRAINT ck_filmes_status_filme CHECK (status_filme IN (
                    'lancado', 'em_producao', 'anunciado', 'cancelado'
                )),
            duracao_minutos integer CONSTRAINT ck_filmes_duracao_minutos CHECK (duracao_minutos >= 0),
            diretor text,
            idioma_original text,
            trailer_url text,
            adulto boolean NOT NULL DEFAULT false,
            popularidade_fonte double precision
                CONSTRAINT ck_filmes_popularidade_fonte CHECK (popularidade_fonte >= 0),
            tmdb_id integer CONSTRAINT uk_filmes_tmdb_id UNIQUE,
            imdb_id text CONSTRAINT uk_filmes_imdb_id UNIQUE,
            colecao_tmdb_id integer
        );
        CREATE INDEX idx_filmes_status_filme ON filmes (status_filme);
        CREATE INDEX idx_filmes_diretor ON filmes (diretor);
        CREATE INDEX idx_filmes_colecao_tmdb_id ON filmes (colecao_tmdb_id);

        ALTER TABLE generos DROP CONSTRAINT ck_generos_aplicavel_a;
        ALTER TABLE generos ADD CONSTRAINT ck_generos_aplicavel_a
            CHECK (aplicavel_a <@ ARRAY['anime', 'manga', 'jogo', 'filme']::text[]);

        UPDATE generos
        SET aplicavel_a = array_append(aplicavel_a, 'filme')
        WHERE nome_genero IN ({comuns_sql}) AND NOT ('filme' = ANY(aplicavel_a));

        INSERT INTO generos (nome_genero, descricao, aplicavel_a) VALUES
            {novos_sql}
        ON CONFLICT (nome_genero) DO UPDATE
            SET aplicavel_a = CASE
                WHEN 'filme' = ANY(generos.aplicavel_a) THEN generos.aplicavel_a
                ELSE array_append(generos.aplicavel_a, 'filme')
            END;

        ALTER TABLE lista_usuarios DROP CONSTRAINT ck_lista_usuarios_status_consumo;
        ALTER TABLE lista_usuarios ADD CONSTRAINT ck_lista_usuarios_status_consumo CHECK (status_consumo IN (
            'assistindo', 'completo', 'planejado', 'pausado', 'abandonado',
            'lendo', 'lido',
            'jogando', 'zerado', 'platinado', 'na_fila',
            'assistido'
        ));

        CREATE OR REPLACE VIEW vw_midias_populares AS {_populares(com_assistido=True)};
        CREATE OR REPLACE VIEW vw_perfil_usuario AS {_perfil(com_filmes=True)};

        ALTER TABLE importacao_cursor DROP CONSTRAINT ck_importacao_cursor_tipo;
        ALTER TABLE importacao_cursor ADD CONSTRAINT ck_importacao_cursor_tipo
            CHECK (tipo_midia IN ('anime', 'manga', 'jogo', 'filme'));

        ALTER TABLE integracoes DROP CONSTRAINT ck_integracoes_plataforma;
        ALTER TABLE integracoes ADD CONSTRAINT ck_integracoes_plataforma
            CHECK (plataforma IN ('anilist', 'mal', 'steam', 'letterboxd'));

        ALTER TABLE importacao_previas DROP CONSTRAINT ck_importacao_previas_plataforma;
        ALTER TABLE importacao_previas ADD CONSTRAINT ck_importacao_previas_plataforma
            CHECK (plataforma IN ('anilist', 'mal', 'steam', 'letterboxd'));

        ALTER TABLE vinculos_origem DROP CONSTRAINT ck_vinculos_origem_plataforma;
        ALTER TABLE vinculos_origem ADD CONSTRAINT ck_vinculos_origem_plataforma
            CHECK (plataforma IN ('anilist', 'mal', 'steam', 'letterboxd'));

        ALTER TABLE vinculos_origem DROP CONSTRAINT ck_vinculos_origem_tipo;
        ALTER TABLE vinculos_origem ADD CONSTRAINT ck_vinculos_origem_tipo
            CHECK (tipo IN ('anime', 'manga', 'jogo', 'filme'));
        """
    )


def downgrade() -> None:
    novos_nomes = ', '.join(f"'{nome}'" for nome, _ in _GENEROS_NOVOS)
    op.execute(
        f"""
        DELETE FROM vinculos_origem WHERE plataforma = 'letterboxd' OR tipo = 'filme';
        ALTER TABLE vinculos_origem DROP CONSTRAINT ck_vinculos_origem_tipo;
        ALTER TABLE vinculos_origem ADD CONSTRAINT ck_vinculos_origem_tipo
            CHECK (tipo IN ('anime', 'manga', 'jogo'));

        ALTER TABLE vinculos_origem DROP CONSTRAINT ck_vinculos_origem_plataforma;
        ALTER TABLE vinculos_origem ADD CONSTRAINT ck_vinculos_origem_plataforma
            CHECK (plataforma IN ('anilist', 'mal', 'steam'));

        DELETE FROM importacao_previas WHERE plataforma = 'letterboxd';
        ALTER TABLE importacao_previas DROP CONSTRAINT ck_importacao_previas_plataforma;
        ALTER TABLE importacao_previas ADD CONSTRAINT ck_importacao_previas_plataforma
            CHECK (plataforma IN ('anilist', 'mal', 'steam'));

        DELETE FROM integracoes WHERE plataforma = 'letterboxd';
        ALTER TABLE integracoes DROP CONSTRAINT ck_integracoes_plataforma;
        ALTER TABLE integracoes ADD CONSTRAINT ck_integracoes_plataforma
            CHECK (plataforma IN ('anilist', 'mal', 'steam'));

        DELETE FROM importacao_cursor WHERE tipo_midia = 'filme';
        ALTER TABLE importacao_cursor DROP CONSTRAINT ck_importacao_cursor_tipo;
        ALTER TABLE importacao_cursor ADD CONSTRAINT ck_importacao_cursor_tipo
            CHECK (tipo_midia IN ('anime', 'manga', 'jogo'));

        DROP VIEW vw_perfil_usuario;
        CREATE VIEW vw_perfil_usuario AS {_perfil(com_filmes=False)};
        CREATE OR REPLACE VIEW vw_midias_populares AS {_populares(com_assistido=False)};

        DELETE FROM lista_usuarios WHERE status_consumo = 'assistido';
        ALTER TABLE lista_usuarios DROP CONSTRAINT ck_lista_usuarios_status_consumo;
        ALTER TABLE lista_usuarios ADD CONSTRAINT ck_lista_usuarios_status_consumo CHECK (status_consumo IN (
            'assistindo', 'completo', 'planejado', 'pausado', 'abandonado',
            'lendo', 'lido',
            'jogando', 'zerado', 'platinado', 'na_fila'
        ));

        UPDATE generos SET aplicavel_a = array_remove(aplicavel_a, 'filme')
        WHERE 'filme' = ANY(aplicavel_a);
        DELETE FROM generos WHERE nome_genero IN ({novos_nomes}) AND aplicavel_a = '{{}}';

        ALTER TABLE generos DROP CONSTRAINT ck_generos_aplicavel_a;
        ALTER TABLE generos ADD CONSTRAINT ck_generos_aplicavel_a
            CHECK (aplicavel_a <@ ARRAY['anime', 'manga', 'jogo']::text[]);

        DROP TABLE filmes;
        DELETE FROM tipo_midia WHERE nome_tipo = 'filme';
        """
    )
