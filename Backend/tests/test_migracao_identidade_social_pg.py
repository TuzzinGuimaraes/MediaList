"""Migração 0022: a Identidade social (spec `perfil-social`, ticket 01).

Conta sem linha não tem identidade (privada e fora da busca): a migração não cria nenhuma para as contas
existentes. Usa TEST_OWNER_DATABASE_URL; sem ela, pula.
"""
import psycopg
import pytest

from .test_migracao_email_normalizado_pg import (  # noqa: F401 (fixture)
    TEST_OWNER_DATABASE_URL,
    _alembic,
    _sql,
    banco_descartavel,
)

ANTERIOR = '0025_adulto_jogos_livros'
NOVA = '0026_identidade_social'

pytestmark = pytest.mark.skipif(
    not TEST_OWNER_DATABASE_URL, reason='TEST_OWNER_DATABASE_URL ausente: sem dono do banco para migrar'
)


def _usuario(nome, email='u@x.test'):
    [linha] = _sql(nome, "INSERT INTO usuarios (nome_completo, email, senha_hash) VALUES ('U', %s, 'x') "
                         'RETURNING id_usuario', (email,))
    return linha['id_usuario']


def _identidade(nome, id_usuario, arroba='ana_1', visibilidade='publico', exibicao='Ana'):
    _sql(nome, 'INSERT INTO identidades_sociais (id_usuario, arroba, nome_exibicao, visibilidade) '
               'VALUES (%s, %s, %s, %s)', (id_usuario, arroba, exibicao, visibilidade))


def _contar(nome):
    [linha] = _sql(nome, 'SELECT count(*) AS n FROM identidades_sociais')
    return linha['n']


def test_conta_existente_fica_sem_identidade(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', ANTERIOR)
    _usuario(nome)

    _alembic(nome, 'upgrade', NOVA)

    assert _contar(nome) == 0


def test_arroba_e_unico_e_a_identidade_sai_com_a_conta(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', NOVA)
    ana, bruno = _usuario(nome), _usuario(nome, 'b@x.test')
    _identidade(nome, ana)

    with pytest.raises(psycopg.errors.UniqueViolation):
        _identidade(nome, bruno)

    _sql(nome, 'DELETE FROM usuarios WHERE id_usuario = %s', (ana,))
    assert _contar(nome) == 0


@pytest.mark.parametrize('campos', [
    {'arroba': 'An'}, {'arroba': 'ana-1'}, {'arroba': 'a' * 21}, {'arroba': 'ab'},
    {'visibilidade': 'amigos'}, {'exibicao': '  '},
])
def test_recusa_identidade_invalida(banco_descartavel, campos):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', NOVA)

    with pytest.raises(psycopg.errors.CheckViolation):
        _identidade(nome, _usuario(nome), **campos)


def test_downgrade_apaga_a_tabela(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', NOVA)
    _identidade(nome, _usuario(nome))

    _alembic(nome, 'downgrade', ANTERIOR)

    [linha] = _sql(nome, "SELECT to_regclass('identidades_sociais') AS t")
    assert linha['t'] is None
