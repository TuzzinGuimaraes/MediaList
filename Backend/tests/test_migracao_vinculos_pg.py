"""Migração 0024: Vínculos (spec `perfil-social`, ticket 03).

Roda o Alembic de verdade num banco descartável. Usa TEST_OWNER_DATABASE_URL; sem ela, pula.
"""
import psycopg
import pytest

from .test_migracao_email_normalizado_pg import (  # noqa: F401 (fixture)
    TEST_OWNER_DATABASE_URL,
    _alembic,
    _sql,
    banco_descartavel,
)

ANTERIOR = '0023_atividade'
NOVA = '0024_vinculos'

pytestmark = pytest.mark.skipif(
    not TEST_OWNER_DATABASE_URL, reason='TEST_OWNER_DATABASE_URL ausente: sem dono do banco para migrar'
)


def _usuario(nome, email):
    [linha] = _sql(nome, "INSERT INTO usuarios (nome_completo, email, senha_hash) VALUES ('U', %s, 'x') "
                         'RETURNING id_usuario', (email,))
    return linha['id_usuario']


def test_um_vinculo_por_par_sem_seguir_a_si_mesmo_sai_com_a_conta_e_o_downgrade_volta(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', NOVA)
    ana, bruno = _usuario(nome, 'a@x.test'), _usuario(nome, 'b@x.test')
    inserir = 'INSERT INTO vinculos (id_seguidor, id_seguido, estado) VALUES (%s, %s, %s)'
    _sql(nome, inserir, (bruno, ana, 'pendente'))

    with pytest.raises(psycopg.errors.UniqueViolation):
        _sql(nome, inserir, (bruno, ana, 'aceito'))
    with pytest.raises(psycopg.errors.CheckViolation):
        _sql(nome, inserir, (ana, ana, 'aceito'))
    with pytest.raises(psycopg.errors.CheckViolation):
        _sql(nome, inserir, (ana, bruno, 'amigo'))

    _sql(nome, inserir, (ana, bruno, 'aceito'))
    _sql(nome, 'DELETE FROM usuarios WHERE id_usuario = %s', (ana,))
    assert _sql(nome, 'SELECT * FROM vinculos') == []

    _alembic(nome, 'downgrade', ANTERIOR)
    assert _sql(nome, "SELECT 1 FROM pg_tables WHERE tablename = 'vinculos'") == []
