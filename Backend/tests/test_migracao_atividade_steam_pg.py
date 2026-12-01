"""Migração 0027: Atividade Steam autorizada (spec `perfil-social`, ticket 06).

Roda o Alembic de verdade num banco descartável. Usa TEST_OWNER_DATABASE_URL; sem ela, pula.
"""
import pytest

from .test_migracao_email_normalizado_pg import (  # noqa: F401 (fixture)
    TEST_OWNER_DATABASE_URL,
    _alembic,
    _sql,
    banco_descartavel,
)

ANTERIOR = '0026_atividade_audiencia'
NOVA = '0027_atividade_steam'

pytestmark = pytest.mark.skipif(
    not TEST_OWNER_DATABASE_URL, reason='TEST_OWNER_DATABASE_URL ausente: sem dono do banco para migrar'
)


def _um(nome, sql, params=None):
    [linha] = _sql(nome, sql, params)
    return linha


def test_ninguem_comeca_consentido_desligar_leva_as_referencias_e_o_downgrade_volta(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', ANTERIOR)
    usuario = _um(nome, "INSERT INTO usuarios (nome_completo, email, senha_hash) VALUES ('U', 'u@x.test', 'x') "
                        'RETURNING id_usuario')['id_usuario']
    midia = _um(nome, "INSERT INTO midias (id_tipo, titulo_original) SELECT id_tipo, 'J' FROM tipo_midia "
                      "WHERE nome_tipo = 'jogo' RETURNING id_midia")['id_midia']
    item = _um(nome, "INSERT INTO lista_usuarios (id_usuario, id_midia, status_consumo) "
                     "VALUES (%s, %s, 'jogando') RETURNING id_lista", (usuario, midia))['id_lista']
    _sql(nome, "INSERT INTO atividades (id_usuario, id_lista, tipo, status_consumo) "
               "VALUES (%s, %s, 'adicao', 'jogando')", (usuario, item))

    _alembic(nome, 'upgrade', NOVA)
    assert _sql(nome, 'SELECT * FROM atividade_steam') == []
    _sql(nome, "INSERT INTO atividade_steam (id_usuario, steamid) VALUES (%s, '1')", (usuario,))
    _sql(nome, 'INSERT INTO atividade_steam_referencias (id_lista, id_usuario, horas) VALUES (%s, %s, 40)',
         (item, usuario))
    _sql(nome, "INSERT INTO atividades (id_usuario, id_lista, tipo, status_consumo, progresso_de, progresso_para) "
               "VALUES (%s, %s, 'horas', 'jogando', 40, 43)", (usuario, item))
    _sql(nome, 'DELETE FROM atividade_steam WHERE id_usuario = %s', (usuario,))
    assert _sql(nome, 'SELECT * FROM atividade_steam_referencias') == []

    _alembic(nome, 'downgrade', ANTERIOR)
    assert [linha['tipo'] for linha in _sql(nome, 'SELECT tipo FROM atividades')] == ['adicao']
    assert _sql(nome, "SELECT to_regclass('atividade_steam') AS t") == [{'t': None}]
