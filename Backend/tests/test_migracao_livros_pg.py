"""Migração 0024: Tipo `livro` e tabela `livros` (spec `livros`, ADR 0018).

Roda o Alembic num banco descartável (usa TEST_OWNER_DATABASE_URL; sem ela, pula).
"""
import pytest

from .test_migracao_email_normalizado_pg import (  # noqa: F401 (fixture)
    TEST_OWNER_DATABASE_URL,
    _alembic,
    _sql,
    banco_descartavel,
)

ANTERIOR = '0023_series'
NOVA = '0024_livros'

pytestmark = pytest.mark.skipif(
    not TEST_OWNER_DATABASE_URL, reason='TEST_OWNER_DATABASE_URL ausente: sem dono do banco para migrar'
)


def _um(nome, sql, params=None):
    [linha] = _sql(nome, sql, params)
    return linha


def test_upgrade_cria_livros_generos_view_e_checks(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', NOVA)

    tipo = _um(nome, "SELECT id_tipo, label FROM tipo_midia WHERE nome_tipo = 'livro'")
    assert tipo['label'] == 'Livro'

    usuario = _um(
        nome,
        "INSERT INTO usuarios (nome_completo, email, senha_hash) "
        "VALUES ('U', 'u@livro.test', 'x') RETURNING id_usuario",
    )['id_usuario']
    midia = _um(
        nome,
        "INSERT INTO midias (id_tipo, titulo_original, titulo_ingles) VALUES (%s, 'Atomic Habits', 'Atomic Habits') "
        'RETURNING id_midia',
        (tipo['id_tipo'],),
    )['id_midia']
    _sql(
        nome,
        "INSERT INTO livros (id_midia, status_livro, numero_paginas, autor, isbn13, openlibrary_key) "
        "VALUES (%s, 'publicado', 322, 'James Clear', '9780593207093', 'OL17930368W')",
        (midia,),
    )
    _sql(
        nome,
        "INSERT INTO lista_usuarios (id_usuario, id_midia, status_consumo, progresso_atual) "
        "VALUES (%s, %s, 'lendo', 120)",
        (usuario, midia),
    )

    perfil = _um(nome, 'SELECT total_livros FROM vw_perfil_usuario WHERE id_usuario = %s', (usuario,))
    assert perfil['total_livros'] == 1

    _sql(nome, "INSERT INTO importacao_cursor (tipo_midia, proxima_pagina) VALUES ('livro', 1)")

    generos_livro = {
        linha['nome_genero']
        for linha in _sql(nome, "SELECT nome_genero FROM generos WHERE 'livro' = ANY(aplicavel_a)")
    }
    assert {'Ficção', 'Biografia', 'Filosofia', 'Psicologia', 'Fantasia'} <= generos_livro


def test_downgrade_desfaz_sem_erro(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', NOVA)
    tipo = _um(nome, "SELECT id_tipo FROM tipo_midia WHERE nome_tipo = 'livro'")
    midia = _um(
        nome,
        "INSERT INTO midias (id_tipo, titulo_original) VALUES (%s, 'Livro Downgrade') RETURNING id_midia",
        (tipo['id_tipo'],),
    )['id_midia']
    _sql(nome, "INSERT INTO livros (id_midia, openlibrary_key) VALUES (%s, 'OL999999W')", (midia,))
    _alembic(nome, 'downgrade', ANTERIOR)

    assert _sql(nome, "SELECT 1 FROM tipo_midia WHERE nome_tipo = 'livro'") == []
    assert _sql(nome, "SELECT 1 FROM information_schema.tables WHERE table_name = 'livros'") == []
