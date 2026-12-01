"""Migração 0026: a audiência da Atividade (spec `perfil-social`, ticket 05).

Roda o Alembic de verdade num banco descartável. Usa TEST_OWNER_DATABASE_URL; sem ela, pula.
"""
import pytest

from .test_migracao_email_normalizado_pg import (  # noqa: F401 (fixture)
    TEST_OWNER_DATABASE_URL,
    _alembic,
    _sql,
    banco_descartavel,
)

ANTERIOR = '0025_bloqueios'
NOVA = '0026_atividade_audiencia'

pytestmark = pytest.mark.skipif(
    not TEST_OWNER_DATABASE_URL, reason='TEST_OWNER_DATABASE_URL ausente: sem dono do banco para migrar'
)


def _um(nome, sql, params=None):
    [linha] = _sql(nome, sql, params)
    return linha


def test_entradas_existentes_ficam_sem_audiencia_e_o_downgrade_volta(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', ANTERIOR)
    usuario = _um(nome, "INSERT INTO usuarios (nome_completo, email, senha_hash) VALUES ('U', 'u@x.test', 'x') "
                        'RETURNING id_usuario')['id_usuario']
    _sql(nome, "INSERT INTO identidades_sociais (id_usuario, arroba, nome_exibicao, visibilidade) "
               "VALUES (%s, 'u_publico', 'U', 'publico')", (usuario,))
    midia = _um(nome, "INSERT INTO midias (id_tipo, titulo_original) SELECT id_tipo, 'A' FROM tipo_midia "
                      "WHERE nome_tipo = 'anime' RETURNING id_midia")['id_midia']
    item = _um(nome, "INSERT INTO lista_usuarios (id_usuario, id_midia, status_consumo) "
                     "VALUES (%s, %s, 'assistindo') RETURNING id_lista", (usuario, midia))['id_lista']
    _sql(nome, "INSERT INTO atividades (id_usuario, id_lista, tipo, status_consumo) "
               "VALUES (%s, %s, 'adicao', 'assistindo')", (usuario, item))

    _alembic(nome, 'upgrade', NOVA)
    assert _um(nome, 'SELECT perfil_publico, item_compartilhavel FROM atividades') == {
        'perfil_publico': False, 'item_compartilhavel': False}

    _alembic(nome, 'downgrade', ANTERIOR)
    colunas = _sql(nome, "SELECT column_name FROM information_schema.columns WHERE table_name = 'atividades' "
                         "AND column_name IN ('perfil_publico', 'item_compartilhavel')")
    assert colunas == []
