"""Migração 0025: marcação `adulto` em jogos e livros.

Roda o Alembic de verdade num banco descartável. Usa TEST_OWNER_DATABASE_URL (dono do banco,
com CREATEDB); sem ela, pula.
"""
import pytest

from .test_migracao_email_normalizado_pg import (  # noqa: F401 (fixture)
    TEST_OWNER_DATABASE_URL,
    _alembic,
    _sql,
    banco_descartavel,
)

ANTERIOR = '0024_livros'
NOVA = '0025_adulto_jogos_livros'

pytestmark = pytest.mark.skipif(
    not TEST_OWNER_DATABASE_URL, reason='TEST_OWNER_DATABASE_URL ausente: sem dono do banco para migrar'
)


def _colunas(nome, tabela):
    return {
        linha['column_name']
        for linha in _sql(nome, 'SELECT column_name FROM information_schema.columns WHERE table_name = %s', (tabela,))
    }


def test_upgrade_cria_adulto_falso_em_jogos_e_livros_existentes(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', ANTERIOR)

    [jogo] = _sql(
        nome,
        "INSERT INTO midias (id_tipo, titulo_original) SELECT id_tipo, 'Portal' "
        "FROM tipo_midia WHERE nome_tipo = 'jogo' RETURNING id_midia",
    )
    _sql(nome, 'INSERT INTO jogos (id_midia, rawg_slug) VALUES (%s, %s)', (jogo['id_midia'], 'portal'))

    [livro] = _sql(
        nome,
        "INSERT INTO midias (id_tipo, titulo_original) SELECT id_tipo, 'Dune' "
        "FROM tipo_midia WHERE nome_tipo = 'livro' RETURNING id_midia",
    )
    _sql(nome, 'INSERT INTO livros (id_midia, openlibrary_key) VALUES (%s, %s)', (livro['id_midia'], 'OL1W'))

    _alembic(nome, 'upgrade', NOVA)

    [j] = _sql(nome, 'SELECT adulto FROM jogos WHERE id_midia = %s', (jogo['id_midia'],))
    [lv] = _sql(nome, 'SELECT adulto FROM livros WHERE id_midia = %s', (livro['id_midia'],))
    assert j['adulto'] is False
    assert lv['adulto'] is False


def test_downgrade_remove_adulto_de_jogos_e_livros(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', NOVA)

    _alembic(nome, 'downgrade', ANTERIOR)

    assert 'adulto' not in _colunas(nome, 'jogos')
    assert 'adulto' not in _colunas(nome, 'livros')
