"""Migração 0025: Bloqueios (spec `perfil-social`, ticket 04).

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
from .test_migracao_vinculos_pg import _usuario

ANTERIOR = '0024_vinculos'
NOVA = '0025_bloqueios'

pytestmark = pytest.mark.skipif(
    not TEST_OWNER_DATABASE_URL, reason='TEST_OWNER_DATABASE_URL ausente: sem dono do banco para migrar'
)


def test_um_bloqueio_por_par_sem_bloquear_a_si_mesmo_sai_com_a_conta_e_o_downgrade_volta(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', NOVA)
    ana, bruno = _usuario(nome, 'a@x.test'), _usuario(nome, 'b@x.test')
    inserir = 'INSERT INTO bloqueios (id_autor, id_bloqueado) VALUES (%s, %s)'
    _sql(nome, inserir, (ana, bruno))

    with pytest.raises(psycopg.errors.UniqueViolation):
        _sql(nome, inserir, (ana, bruno))
    with pytest.raises(psycopg.errors.CheckViolation):
        _sql(nome, inserir, (ana, ana))

    _sql(nome, inserir, (bruno, ana))
    assert len(_sql(nome, 'SELECT criado_em FROM bloqueios')) == 2
    _sql(nome, 'DELETE FROM usuarios WHERE id_usuario = %s', (bruno,))
    assert _sql(nome, 'SELECT * FROM bloqueios') == []

    _alembic(nome, 'downgrade', ANTERIOR)
    assert _sql(nome, "SELECT 1 FROM pg_tables WHERE tablename = 'bloqueios'") == []
