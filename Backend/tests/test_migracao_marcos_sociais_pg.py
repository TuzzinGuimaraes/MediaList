"""Migração 0028: marcos sociais e Seguimento (spec `perfil-social`, correções da revisão).

Roda o Alembic de verdade num banco descartável. Usa TEST_OWNER_DATABASE_URL; sem ela, pula.
"""
import pytest

from .test_migracao_email_normalizado_pg import (  # noqa: F401 (fixture)
    TEST_OWNER_DATABASE_URL,
    _alembic,
    _sql,
    banco_descartavel,
)

ANTERIOR = '0027_atividade_steam'
NOVA = '0028_marcos_sociais'

pytestmark = pytest.mark.skipif(
    not TEST_OWNER_DATABASE_URL, reason='TEST_OWNER_DATABASE_URL ausente: sem dono do banco para migrar'
)


def _um(nome, sql, params=None):
    [linha] = _sql(nome, sql, params)
    return linha


def _usuario(nome, email):
    return _um(nome, "INSERT INTO usuarios (nome_completo, email, senha_hash) VALUES ('U', %s, 'x') "
                     'RETURNING id_usuario', (email,))['id_usuario']


def test_existentes_ganham_marcos_na_ordem_do_horario_e_o_downgrade_volta(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', ANTERIOR)
    ana, bruno = _usuario(nome, 'a@x.test'), _usuario(nome, 'b@x.test')
    midia = _um(nome, "INSERT INTO midias (id_tipo, titulo_original) SELECT id_tipo, 'J' FROM tipo_midia "
                      "WHERE nome_tipo = 'jogo' RETURNING id_midia")['id_midia']
    item = _um(nome, "INSERT INTO lista_usuarios (id_usuario, id_midia, status_consumo) "
                     "VALUES (%s, %s, 'jogando') RETURNING id_lista", (ana, midia))['id_lista']
    atividade = ("INSERT INTO atividades (id_usuario, id_lista, tipo, status_consumo, registrado_em) "
                 "VALUES (%s, %s, 'adicao', 'jogando', %s) RETURNING id_atividade")
    depois = _um(nome, atividade, (ana, item, '2026-12-01 12:00+00'))['id_atividade']
    antes = _um(nome, atividade, (ana, item, '2026-12-01 10:00+00'))['id_atividade']
    empate = _um(nome, atividade, (ana, item, '2026-12-01 11:00+00'))['id_atividade']
    _sql(nome, "INSERT INTO vinculos (id_seguidor, id_seguido, estado, aceito_em) "
               "VALUES (%s, %s, 'aceito', '2026-12-01 11:00+00')", (bruno, ana))
    _sql(nome, "INSERT INTO vinculos (id_seguidor, id_seguido, estado) VALUES (%s, %s, 'pendente')", (ana, bruno))
    _sql(nome, "INSERT INTO atividade_steam (id_usuario, steamid, desde) VALUES (%s, '1', '2026-12-01 09:00+00')",
         (ana,))

    _alembic(nome, 'upgrade', NOVA)
    linhas = _sql(nome, 'SELECT id_atividade, marco FROM atividades')
    marco = {linha['id_atividade']: linha['marco'] for linha in linhas}
    aceito = _um(nome, 'SELECT aceito_marco FROM seguimentos WHERE id_seguidor = %s', (bruno,))['aceito_marco']
    pendente = _um(nome, 'SELECT aceito_marco FROM seguimentos WHERE id_seguidor = %s', (ana,))['aceito_marco']
    steam = _um(nome, 'SELECT desde_marco FROM atividade_steam')['desde_marco']
    assert steam < marco[antes] < aceito < marco[empate] < marco[depois]  # no empate, o aceite vem antes
    assert pendente is None
    nova = _um(nome, "INSERT INTO atividades (id_usuario, id_lista, tipo, status_consumo, registrado_em) "
                     "VALUES (%s, %s, 'adicao', 'jogando', '2000-01-01') RETURNING marco", (ana, item))['marco']
    assert nova > marco[depois]  # o horário não decide o marco de quem chega
    assert _sql(nome, "SELECT to_regclass('vinculos') AS t") == [{'t': None}]

    _alembic(nome, 'downgrade', ANTERIOR)
    assert len(_sql(nome, 'SELECT * FROM vinculos')) == 2
    assert _sql(nome, "SELECT 1 FROM information_schema.columns WHERE column_name IN "
                      "('marco', 'aceito_marco', 'desde_marco')") == []
    assert _sql(nome, "SELECT to_regclass('marcos_sociais') AS s") == [{'s': None}]
