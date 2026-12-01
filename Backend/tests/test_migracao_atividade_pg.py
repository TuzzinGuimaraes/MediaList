"""Migração 0023: Atividade (spec `perfil-social`, ticket 02).

Roda o Alembic de verdade num banco descartável. Usa TEST_OWNER_DATABASE_URL; sem ela, pula.
"""
import pytest

from .test_migracao_email_normalizado_pg import (  # noqa: F401 (fixture)
    TEST_OWNER_DATABASE_URL,
    _alembic,
    _sql,
    banco_descartavel,
)

ANTERIOR = '0022_identidade_social'
NOVA = '0023_atividade'

pytestmark = pytest.mark.skipif(
    not TEST_OWNER_DATABASE_URL, reason='TEST_OWNER_DATABASE_URL ausente: sem dono do banco para migrar'
)


def _um(nome, sql, params=None):
    [linha] = _sql(nome, sql, params)
    return linha


def test_excluir_o_item_ou_a_conta_leva_a_atividade_e_o_downgrade_volta(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', NOVA)
    usuario = _um(nome, "INSERT INTO usuarios (nome_completo, email, senha_hash) VALUES ('U', 'u@x.test', 'x') "
                        'RETURNING id_usuario')['id_usuario']
    midias = [_um(nome, "INSERT INTO midias (id_tipo, titulo_original) SELECT id_tipo, %s FROM tipo_midia "
                        "WHERE nome_tipo = 'anime' RETURNING id_midia", (t,))['id_midia'] for t in ('A', 'B')]
    itens = [_um(nome, "INSERT INTO lista_usuarios (id_usuario, id_midia, status_consumo) "
                       "VALUES (%s, %s, 'assistindo') RETURNING id_lista", (usuario, m))['id_lista'] for m in midias]
    for id_lista in itens:
        _sql(nome, "INSERT INTO atividades (id_usuario, id_lista, tipo, status_consumo) "
                   "VALUES (%s, %s, 'adicao', 'assistindo')", (usuario, id_lista))

    _sql(nome, 'DELETE FROM lista_usuarios WHERE id_lista = %s', (itens[0],))
    assert _um(nome, 'SELECT count(*) AS n FROM atividades')['n'] == 1
    _sql(nome, 'DELETE FROM usuarios WHERE id_usuario = %s', (usuario,))
    assert _um(nome, 'SELECT count(*) AS n FROM atividades')['n'] == 0

    _alembic(nome, 'downgrade', ANTERIOR)
    assert _sql(nome, "SELECT 1 FROM pg_tables WHERE tablename = 'atividades'") == []
