"""Migração 0023: Tipo `serie` e tabela `series` (spec `series`, ADR 0017).

Roda o Alembic num banco descartável (usa TEST_OWNER_DATABASE_URL; sem ela, pula).
"""
import pytest

from .test_migracao_email_normalizado_pg import (  # noqa: F401 (fixture)
    TEST_OWNER_DATABASE_URL,
    _alembic,
    _sql,
    banco_descartavel,
)

ANTERIOR = '0022_filmes'
NOVA = '0023_series'

pytestmark = pytest.mark.skipif(
    not TEST_OWNER_DATABASE_URL, reason='TEST_OWNER_DATABASE_URL ausente: sem dono do banco para migrar'
)


def _um(nome, sql, params=None):
    [linha] = _sql(nome, sql, params)
    return linha


def test_upgrade_cria_series_generos_view_e_checks(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', NOVA)

    tipo = _um(nome, "SELECT id_tipo, label FROM tipo_midia WHERE nome_tipo = 'serie'")
    assert tipo['label'] == 'Série'

    usuario = _um(
        nome,
        "INSERT INTO usuarios (nome_completo, email, senha_hash) "
        "VALUES ('U', 'u@serie.test', 'x') RETURNING id_usuario",
    )['id_usuario']
    midia = _um(
        nome,
        "INSERT INTO midias (id_tipo, titulo_original, titulo_ingles) VALUES (%s, 'Breaking Bad', 'Breaking Bad') "
        'RETURNING id_midia',
        (tipo['id_tipo'],),
    )['id_midia']
    _sql(
        nome,
        "INSERT INTO series (id_midia, status_serie, numero_temporadas, numero_episodios, "
        "episodios_lancados, duracao_episodio, emissora, criador, idioma_original, tmdb_id) "
        "VALUES (%s, 'em_exibicao', 5, 62, 14, 47, 'AMC', 'Vince Gilligan', 'en', 1396)",
        (midia,),
    )
    _sql(
        nome,
        "INSERT INTO lista_usuarios (id_usuario, id_midia, status_consumo, progresso_atual) "
        "VALUES (%s, %s, 'assistindo', 10)",
        (usuario, midia),
    )

    perfil = _um(nome, 'SELECT total_series FROM vw_perfil_usuario WHERE id_usuario = %s', (usuario,))
    assert perfil['total_series'] == 1

    _sql(nome, "INSERT INTO importacao_cursor (tipo_midia, proxima_pagina) VALUES ('serie', 1)")

    generos_serie = {
        linha['nome_genero']
        for linha in _sql(nome, "SELECT nome_genero FROM generos WHERE 'serie' = ANY(aplicavel_a)")
    }
    assert {'Drama', 'Crime', 'Ficção Científica', 'Suspense'} <= generos_serie


def test_downgrade_desfaz_sem_erro(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', NOVA)
    tipo = _um(nome, "SELECT id_tipo FROM tipo_midia WHERE nome_tipo = 'serie'")
    midia = _um(
        nome,
        "INSERT INTO midias (id_tipo, titulo_original) VALUES (%s, 'Serie Downgrade') RETURNING id_midia",
        (tipo['id_tipo'],),
    )['id_midia']
    _sql(nome, "INSERT INTO series (id_midia, tmdb_id) VALUES (%s, 777001)", (midia,))
    _alembic(nome, 'downgrade', ANTERIOR)

    assert _sql(nome, "SELECT 1 FROM tipo_midia WHERE nome_tipo = 'serie'") == []
    assert _sql(nome, "SELECT 1 FROM information_schema.tables WHERE table_name = 'series'") == []
