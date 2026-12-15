"""Migração 0022: Tipo `filme`, tabela `filmes`, rótulo `assistido` e CHECKs do Letterboxd.

Roda o Alembic num banco descartável (usa TEST_OWNER_DATABASE_URL; sem ela, pula).
"""
import pytest

from .test_migracao_email_normalizado_pg import (  # noqa: F401 (fixture)
    TEST_OWNER_DATABASE_URL,
    _alembic,
    _sql,
    banco_descartavel,
)

ANTERIOR = '0021_conquistas'
NOVA = '0022_filmes'

pytestmark = pytest.mark.skipif(
    not TEST_OWNER_DATABASE_URL, reason='TEST_OWNER_DATABASE_URL ausente: sem dono do banco para migrar'
)


def _um(nome, sql, params=None):
    [linha] = _sql(nome, sql, params)
    return linha


def test_upgrade_cria_filmes_rotulo_assistido_generos_e_checks_letterboxd(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', NOVA)

    tipo = _um(nome, "SELECT id_tipo, label FROM tipo_midia WHERE nome_tipo = 'filme'")
    assert tipo['label'] == 'Filme'

    usuario = _um(
        nome,
        "INSERT INTO usuarios (nome_completo, email, senha_hash) "
        "VALUES ('U', 'u@filme.test', 'x') RETURNING id_usuario",
    )['id_usuario']
    midia = _um(
        nome,
        "INSERT INTO midias (id_tipo, titulo_original, titulo_ingles) VALUES (%s, 'La Haine', 'La Haine') "
        'RETURNING id_midia',
        (tipo['id_tipo'],),
    )['id_midia']
    _sql(
        nome,
        "INSERT INTO filmes (id_midia, status_filme, duracao_minutos, diretor, idioma_original, tmdb_id) "
        "VALUES (%s, 'lancado', 98, 'Mathieu Kassovitz', 'fr', 406)",
        (midia,),
    )
    _sql(
        nome,
        "INSERT INTO lista_usuarios (id_usuario, id_midia, status_consumo) VALUES (%s, %s, 'assistido')",
        (usuario, midia),
    )

    perfil = _um(nome, 'SELECT total_filmes FROM vw_perfil_usuario WHERE id_usuario = %s', (usuario,))
    assert perfil['total_filmes'] == 1

    popular = _um(nome, 'SELECT usuarios_concluiram FROM vw_midias_populares WHERE id_midia = %s', (midia,))
    assert popular['usuarios_concluiram'] == 1

    _sql(
        nome,
        "INSERT INTO vinculos_origem (plataforma, origem_id, tipo, id_midia, id_usuario) "
        "VALUES ('letterboxd', 'boxd-406', 'filme', %s, %s)",
        (midia, usuario),
    )
    _sql(nome, "INSERT INTO importacao_cursor (tipo_midia, proxima_pagina) VALUES ('filme', 1)")

    generos_filme = {
        linha['nome_genero']
        for linha in _sql(nome, "SELECT nome_genero FROM generos WHERE 'filme' = ANY(aplicavel_a)")
    }
    assert {'Drama', 'Crime', 'Documentário', 'Suspense'} <= generos_filme


def test_downgrade_desfaz_sem_erro(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', NOVA)
    _alembic(nome, 'downgrade', ANTERIOR)

    assert _sql(nome, "SELECT 1 FROM tipo_midia WHERE nome_tipo = 'filme'") == []
    assert _sql(nome, "SELECT 1 FROM information_schema.tables WHERE table_name = 'filmes'") == []
