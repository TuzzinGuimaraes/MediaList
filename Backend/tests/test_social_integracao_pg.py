"""Integração do perfil social (ticket 07): migrações, grants, flag desligada e clientes antigos.

- Migração a partir de 0021 com contas e Lista existentes, e do zero (banco descartável, dono do banco).
- Grants do usuário da aplicação nas tabelas novas: só DML (no banco do stack, migrado como em produção).
- `SOCIAL_ATIVO` desligada: toda rota nova responde 404, logado ou não (percorre o `url_map`).
- Cliente antigo (payloads sem os campos novos) segue funcionando com o social ligado.

Usa TEST_DATABASE_URL e TEST_OWNER_DATABASE_URL; sem elas, pula o que depende de cada uma.
"""
import re

import pytest

import banco
import config

from .test_contrato_rotas_pg import catalogo, entrar, prefixo  # noqa: F401 (fixtures)
from .test_migracao_email_normalizado_pg import (  # noqa: F401 (fixture)
    TEST_OWNER_DATABASE_URL,
    _alembic,
    _sql,
    banco_descartavel,
)
from .test_repositorios_pg import TEST_DATABASE_URL, _usuario

ANTES_DO_SOCIAL = '0025_adulto_jogos_livros'
HEAD = '0032_marcos_sociais'
TABELAS_NOVAS = ('identidades_sociais', 'atividades', 'seguimentos', 'bloqueios', 'atividade_steam',
                 'atividade_steam_referencias')

com_dono = pytest.mark.skipif(not TEST_OWNER_DATABASE_URL, reason='TEST_OWNER_DATABASE_URL ausente')
com_banco = pytest.mark.skipif(not TEST_DATABASE_URL, reason='TEST_DATABASE_URL ausente')


def _um(nome, sql, params=None):
    [linha] = _sql(nome, sql, params)
    return linha


# ============================================
# Migrações
# ============================================

@com_dono
def test_a_partir_de_0021_contas_e_lista_ficam_intactas_e_sem_identidade(banco_descartavel):  # noqa: F811
    nome = banco_descartavel
    _alembic(nome, 'upgrade', ANTES_DO_SOCIAL)
    contas = [_um(nome, "INSERT INTO usuarios (nome_completo, email, senha_hash) VALUES (%s, %s, 'x') "
                        'RETURNING id_usuario', (n, f'{n}@x.test'))['id_usuario'] for n in ('ana', 'bruno')]
    midias = [_um(nome, "INSERT INTO midias (id_tipo, titulo_original) SELECT id_tipo, %s FROM tipo_midia "
                        'WHERE nome_tipo = %s RETURNING id_midia', (t, tipo))['id_midia']
              for t, tipo in (('A', 'anime'), ('M', 'manga'), ('J', 'jogo'))]
    for conta in contas:
        for i, midia in enumerate(midias):
            _sql(nome, 'INSERT INTO lista_usuarios (id_usuario, id_midia, status_consumo, progresso_atual, favorito, '
                       "privado, comentario) VALUES (%s, %s, 'assistindo', %s, %s, %s, 'nota pessoal')",
                 (conta, midia, i + 3, i == 0, i == 2))
    lista = _sql(nome, 'SELECT * FROM lista_usuarios ORDER BY id_lista')
    usuarios = _sql(nome, 'SELECT * FROM usuarios ORDER BY id_usuario')

    resultado = _alembic(nome, 'upgrade', 'head')

    assert resultado.returncode == 0
    assert _um(nome, 'SELECT version_num FROM alembic_version')['version_num'] == HEAD
    assert _sql(nome, 'SELECT * FROM lista_usuarios ORDER BY id_lista') == lista
    assert _sql(nome, 'SELECT * FROM usuarios ORDER BY id_usuario') == usuarios
    # Sem identidade: privadas e fora da busca; nada retroativo nas tabelas novas.
    for tabela in TABELAS_NOVAS:
        assert _um(nome, f'SELECT count(*) AS n FROM {tabela}')['n'] == 0, tabela


@com_dono
def test_do_zero_chega_ao_head_com_todas_as_tabelas_novas(banco_descartavel):  # noqa: F811
    nome = banco_descartavel

    _alembic(nome, 'upgrade', 'head')

    assert _um(nome, 'SELECT version_num FROM alembic_version')['version_num'] == HEAD
    existentes = {linha['tablename'] for linha in _sql(nome, 'SELECT tablename FROM pg_tables WHERE schemaname = %s',
                                                     ('public',))}
    assert set(TABELAS_NOVAS) <= existentes


def test_head_do_teste_e_a_ultima_migracao():
    import pathlib

    versoes = sorted(p.name for p in (pathlib.Path(__file__).parents[1] / 'migrations' / 'versions').glob('0*.py'))
    assert versoes[-1].removesuffix('.py') == HEAD


# ============================================
# Grants: o usuário da aplicação só com DML nas tabelas novas
# ============================================

@com_banco
def test_usuario_da_aplicacao_so_tem_dml_nas_tabelas_novas(pg):
    linhas = banco.consultar(
        """
        SELECT table_name, array_agg(privilege_type::text ORDER BY privilege_type) AS privilegios
        FROM information_schema.role_table_grants
        WHERE grantee = current_user AND table_schema = 'public' AND table_name = ANY(%s)
        GROUP BY table_name
        """,
        (list(TABELAS_NOVAS),),
    )
    assert {linha['table_name']: linha['privilegios'] for linha in linhas} == {
        tabela: ['DELETE', 'INSERT', 'SELECT', 'UPDATE'] for tabela in TABELAS_NOVAS
    }
    donos = banco.consultar('SELECT tablename FROM pg_tables WHERE tablename = ANY(%s) AND tableowner = current_user',
                            (list(TABELAS_NOVAS),))
    assert donos == []
    assert banco.consultar_um(
        "SELECT has_sequence_privilege(current_user, 'marcos_sociais', 'USAGE') AS uso")['uso'] is True
    assert banco.consultar_um(
        "SELECT has_schema_privilege(current_user, 'public', 'CREATE') AS ddl")['ddl'] is False


# ============================================
# SOCIAL_ATIVO desligada: toda rota nova é 404
# ============================================

def _rotas_novas(app):
    """(método, URL) de toda rota dos blueprints sociais, com valores de mentira nos parâmetros."""
    for regra in app.url_map.iter_rules():
        if regra.endpoint.split('.')[0] not in {'social', 'atividade'}:
            continue
        url = re.sub(r'<(?:[^:<>]+:)?([^<>]+)>', 'x0', regra.rule)
        for metodo in sorted(regra.methods - {'HEAD', 'OPTIONS'}):
            yield metodo, url


def test_ha_rotas_sociais_para_percorrer(app):
    assert len(list(_rotas_novas(app))) >= 15


@com_banco
def test_social_desligado_toda_rota_nova_responde_404_logado_ou_nao(app, client, usuario, monkeypatch):
    _, cabecalho = usuario
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', False)

    for metodo, url in _rotas_novas(app):
        for headers in (cabecalho, {}):
            resposta = client.open(url, method=metodo, headers=headers, json={})
            assert resposta.status_code == 404, (metodo, url, bool(headers), resposta.get_json())
    assert client.get('/api/usuario/perfil', headers=cabecalho).get_json()['perfil']['social_ativo'] is False
    assert client.get('/api/ping').get_json()['social_ativo'] is False


@com_banco
def test_social_desligado_cadastro_ignora_o_arroba(client, pg, monkeypatch):
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', False)
    email = f'antigo-{prefixo_unico()}@exemplo.test'

    resposta = client.post('/api/auth/registro', json={
        'nome_completo': 'Cliente Antigo', 'email': email, 'senha': 'segredo123',
        'arroba': f'a{prefixo_unico()}', 'nome_exibicao': 'X', 'visibilidade': 'publico',
    })

    assert resposta.status_code == 201, resposta.get_json()
    pg['usuarios'].append(resposta.get_json()['id_usuario'])
    assert banco.consultar('SELECT 1 FROM identidades_sociais WHERE id_usuario = %s',
                           (resposta.get_json()['id_usuario'],)) == []


def prefixo_unico():
    import uuid

    return uuid.uuid4().hex[:10]


# ============================================
# Cliente antigo com o social ligado
# ============================================

@com_banco
def test_cliente_antigo_cadastra_e_usa_a_lista_sem_campos_novos(client, pg, catalogo, entrar, monkeypatch):  # noqa: F811
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', True)
    email = f'antigo-{prefixo_unico()}@exemplo.test'

    registro = client.post('/api/auth/registro', json={
        'nome_completo': 'Cliente Antigo', 'email': email, 'senha': 'segredo123'})
    assert registro.status_code == 201, registro.get_json()
    id_usuario = registro.get_json()['id_usuario']
    pg['usuarios'].append(id_usuario)
    cabecalho = entrar(id_usuario)

    item = client.post('/api/lista', headers=cabecalho, json={'id_midia': catalogo['anime'],
                                                                'status_consumo': 'assistindo'})
    assert item.status_code == 201, item.get_json()
    id_lista = item.get_json()['id_lista']
    assert client.put(f'/api/lista/{id_lista}', headers=cabecalho, json={'nota_usuario': 8}).status_code == 200
    assert client.put(f'/api/lista/{id_lista}/progresso', headers=cabecalho,
                      json={'progresso_atual': 2}).status_code == 200
    [linha] = client.get('/api/lista', headers=cabecalho).get_json()['lista']
    assert (linha['progresso_atual'], linha['nota_usuario']) == (2, 8)
    # Conta nova sem escolher identidade: privada e fora da busca (sem linha).
    assert banco.consultar('SELECT 1 FROM identidades_sociais WHERE id_usuario = %s', (id_usuario,)) == []
    # O perfil só ganhou o campo aditivo.
    perfil = client.get('/api/usuario/perfil', headers=cabecalho).get_json()['perfil']
    assert perfil['social_ativo'] is True


@com_banco
def test_conta_antiga_continua_entrando_com_o_social_ligado(client, pg, monkeypatch):
    """Login de quem existia antes (sem identidade): mesmo contrato de antes."""
    from werkzeug.security import generate_password_hash

    monkeypatch.setattr(config, 'SOCIAL_ATIVO', True)
    id_usuario = _usuario(pg)
    email = banco.consultar_um('SELECT email FROM usuarios WHERE id_usuario = %s', (id_usuario,))['email']
    banco.executar('UPDATE usuarios SET senha_hash = %s WHERE id_usuario = %s',
                   (generate_password_hash('segredo123'), id_usuario))

    resposta = client.post('/api/auth/login', json={'email': email, 'senha': 'segredo123'})

    assert resposta.status_code == 200
    assert resposta.get_json()['usuario']['id'] == str(id_usuario)
