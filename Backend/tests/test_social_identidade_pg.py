"""Identidade social e Perfil de visitante contra o PostgreSQL migrado (spec `perfil-social`, ticket 01).

Atores distintos: dono, outro Usuário logado e anônimo. Confere o JSON das respostas, não só o status.
Sem TEST_DATABASE_URL, pula.
"""
import json
import threading
import uuid

import pytest

import banco
import config
from repositories import Catalogo, ItensLista

from .helpers import criar_usuario
from .test_repositorios_pg import TEST_DATABASE_URL

pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason='TEST_DATABASE_URL ausente: sem PostgreSQL')

IDENTIDADE = '/api/social/identidade'
BUSCA = '/api/social/usuarios'
PERFIS = '/api/social/perfis'


@pytest.fixture(autouse=True)
def social_ativo(monkeypatch):
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', True)


@pytest.fixture
def ator(pg, make_token):
    """`ator()`: (id, headers) de um Usuário novo, sem identidade."""
    def novo():
        id_usuario = criar_usuario(pg)
        return id_usuario, {'Authorization': f'Bearer {make_token(id_usuario)}'}

    return novo


def _arroba():
    return f'u_{uuid.uuid4().hex[:12]}'


def _aderir(client, headers, arroba=None, visibilidade='publico', nome='Ana Souza'):
    arroba = arroba or _arroba()
    resposta = client.post(IDENTIDADE, headers=headers,
                           json={'arroba': arroba, 'nome_exibicao': nome, 'visibilidade': visibilidade})
    assert resposta.status_code == 201, resposta.get_json()
    return arroba


def _midia(pg, tipo, **dados):
    id_midia = Catalogo().criar(tipo, {'titulo_original': f'PG {uuid.uuid4().hex}', **dados})
    pg['midias'].append(id_midia)
    return id_midia


# ============================================
# Adesão
# ============================================

def test_conta_sem_identidade_le_nula(client, ator):
    _, headers = ator()

    resposta = client.get(IDENTIDADE, headers=headers)

    assert resposta.status_code == 200
    assert resposta.get_json() == {'identidade': None}


def test_aderir_grava_arroba_normalizado_nome_e_visibilidade(client, ator):
    _, headers = ator()
    arroba = _arroba()

    criada = client.post(IDENTIDADE, headers=headers,
                         json={'arroba': f' @{arroba.upper()} ', 'nome_exibicao': ' Ana ', 'visibilidade': 'privado'})

    esperado = {'identidade': {'arroba': arroba, 'nome_exibicao': 'Ana', 'visibilidade': 'privado'}}
    assert criada.status_code == 201
    assert criada.get_json() == esperado
    assert client.get(IDENTIDADE, headers=headers).get_json() == esperado


@pytest.mark.parametrize('corpo', [
    {'arroba': 'ab', 'nome_exibicao': 'A', 'visibilidade': 'publico'},
    {'arroba': 'ana-souza', 'nome_exibicao': 'A', 'visibilidade': 'publico'},
    {'arroba': 'a' * 21, 'nome_exibicao': 'A', 'visibilidade': 'publico'},
    {'arroba': 'ana_ok', 'nome_exibicao': '   ', 'visibilidade': 'publico'},
    {'arroba': 'ana_ok', 'nome_exibicao': 'A', 'visibilidade': 'amigos'},
    {'arroba': 'ana_ok', 'nome_exibicao': 'A'},
])
def test_aderir_recusa_dados_invalidos(client, ator, corpo):
    _, headers = ator()

    resposta = client.post(IDENTIDADE, headers=headers, json=corpo)

    assert resposta.status_code == 400
    assert client.get(IDENTIDADE, headers=headers).get_json() == {'identidade': None}


def test_arroba_em_uso_responde_409_com_mensagem(client, ator):
    _, ana = ator()
    _, bruno = ator()
    arroba = _aderir(client, ana)

    resposta = client.post(IDENTIDADE, headers=bruno,
                           json={'arroba': arroba, 'nome_exibicao': 'Bruno', 'visibilidade': 'publico'})

    assert resposta.status_code == 409
    assert resposta.get_json() == {'erro': 'Esse @ já está em uso. Escolha outro.', 'codigo': 'conflito'}


def test_arroba_e_estavel_segunda_adesao_responde_409(client, ator):
    _, headers = ator()
    arroba = _aderir(client, headers)

    resposta = client.post(IDENTIDADE, headers=headers,
                           json={'arroba': _arroba(), 'nome_exibicao': 'Outro', 'visibilidade': 'publico'})

    assert resposta.status_code == 409
    assert client.get(IDENTIDADE, headers=headers).get_json()['identidade']['arroba'] == arroba


def test_disputa_simultanea_pelo_mesmo_arroba_tem_um_vencedor(app, ator):
    atores = [ator()[1] for _ in range(4)]
    arroba = _arroba()
    status = []
    barreira = threading.Barrier(len(atores))

    def aderir(headers):
        barreira.wait()
        resposta = app.test_client().post(IDENTIDADE, headers=headers,
                                          json={'arroba': arroba, 'nome_exibicao': 'X', 'visibilidade': 'publico'})
        status.append(resposta.status_code)

    threads = [threading.Thread(target=aderir, args=(h,)) for h in atores]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(status) == [201, 409, 409, 409]


def test_mudar_nome_mantem_o_arroba_e_o_link(client, ator):
    _, ana = ator()
    _, bruno = ator()
    arroba = _aderir(client, ana)

    resposta = client.patch(IDENTIDADE, headers=ana, json={'nome_exibicao': 'Ana S.', 'arroba': 'outro_arroba'})

    assert resposta.status_code == 200
    assert resposta.get_json()['identidade'] == {'arroba': arroba, 'nome_exibicao': 'Ana S.', 'visibilidade': 'publico'}
    assert client.get(f'{PERFIS}/{arroba}', headers=bruno).get_json()['perfil']['nome_exibicao'] == 'Ana S.'


def test_mudar_nome_sem_identidade_responde_404(client, ator):
    _, headers = ator()

    assert client.patch(IDENTIDADE, headers=headers, json={'nome_exibicao': 'Ana'}).status_code == 404


def test_identidade_sai_com_a_conta(client, ator):
    id_ana, ana = ator()
    _, bruno = ator()
    arroba = _aderir(client, ana)

    banco.executar('DELETE FROM usuarios WHERE id_usuario = %s', (id_ana,))

    assert client.get(f'{PERFIS}/{arroba}', headers=bruno).status_code == 404


# ============================================
# Busca por @
# ============================================

def test_busca_por_prefixo_traz_so_identidade_minima(client, ator):
    _, ana = ator()
    _, bruno = ator()
    prefixo = f'p{uuid.uuid4().hex[:8]}'
    _aderir(client, ana, arroba=f'{prefixo}_ana', nome='Ana')
    _aderir(client, bruno, arroba=f'{prefixo}_bia', nome='Bia', visibilidade='privado')
    ator()  # conta sem identidade: não aparece

    resposta = client.get(BUSCA, headers=bruno, query_string={'busca': f'@{prefixo.upper()}'})

    assert resposta.status_code == 200
    assert resposta.get_json() == {'usuarios': [
        {'arroba': f'{prefixo}_ana', 'nome_exibicao': 'Ana', 'visibilidade': 'publico'},
        {'arroba': f'{prefixo}_bia', 'nome_exibicao': 'Bia', 'visibilidade': 'privado'},
    ]}


def test_busca_nao_acha_por_email_nome_de_cadastro_nem_curinga(client, ator):
    _, ana = ator()
    _aderir(client, ana)

    for busca in ('PG', '_'):
        corpo = client.get(BUSCA, headers=ana, query_string={'busca': busca}).get_json()
        assert all(u['arroba'].startswith(busca.lower()) for u in corpo['usuarios']), busca
    for invalido in ('pg-', '%', 'a b', '@', 'x' * 21):  # fora do alfabeto do @: entrada inválida, não busca vazia
        resposta = client.get(BUSCA, headers=ana, query_string={'busca': invalido})
        assert resposta.status_code == 400, invalido
        assert resposta.get_json()['codigo'] == 'dados_invalidos'


def test_busca_tem_limite_pequeno(client, ator):
    prefixo = f'l{uuid.uuid4().hex[:8]}'
    for i in range(12):
        _aderir(client, ator()[1], arroba=f'{prefixo}_{i:02}')

    corpo = client.get(BUSCA, headers=ator()[1], query_string={'busca': prefixo}).get_json()

    assert len(corpo['usuarios']) == 10


def test_conta_desativada_some_da_busca_e_do_perfil(client, ator):
    id_ana, ana = ator()
    _, bruno = ator()
    arroba = _aderir(client, ana)
    banco.executar('UPDATE usuarios SET ativo = false WHERE id_usuario = %s', (id_ana,))

    assert client.get(BUSCA, headers=bruno, query_string={'busca': arroba}).get_json() == {'usuarios': []}
    assert client.get(f'{PERFIS}/{arroba}', headers=bruno).status_code == 404


# ============================================
# Perfil de visitante
# ============================================

def test_perfil_publico_mostra_so_itens_visiveis_com_a_projecao_do_visitante(client, ator, pg):
    id_ana, ana = ator()
    _, bruno = ator()
    arroba = _aderir(client, ana)
    anime = _midia(pg, 'anime', numero_episodios=12, poster_url='https://capa/a.jpg')
    jogo = _midia(pg, 'jogo')
    escondido = _midia(pg, 'manga', numero_capitulos=100)
    itens = ItensLista()
    itens.criar_item(id_ana, anime, {'status_consumo': 'assistindo', 'progresso_atual': 3, 'favorito': True,
                                     'nota_usuario': 9, 'comentario': 'segredo-do-comentario',
                                     'data_inicio': '2026-01-02', 'total_rewatches': 2})
    itens.criar_item(id_ana, jogo, {'status_consumo': 'jogando'})
    itens.criar_item(id_ana, escondido, {'status_consumo': 'lendo', 'privado': True, 'favorito': True})

    resposta = client.get(f'{PERFIS}/{arroba.upper()}', headers=bruno)

    assert resposta.status_code == 200
    corpo = resposta.get_json()
    assert corpo['perfil'] == {'arroba': arroba, 'nome_exibicao': 'Ana Souza', 'visibilidade': 'publico',
                               'proprio': False, 'relacao': 'nenhuma'}
    por_midia = {i['id_midia']: i for i in corpo['lista']}
    assert set(por_midia) == {anime, jogo}
    assert set(corpo) == {'perfil', 'lista'}
    titulo_anime = banco.consultar_um('SELECT titulo_original FROM midias WHERE id_midia = %s', (anime,))
    assert por_midia[anime] == {
        'id_midia': anime, 'titulo': titulo_anime['titulo_original'], 'tipo': 'anime',
        'capa': 'https://capa/a.jpg', 'total': 12,
        'status_consumo': 'assistindo', 'progresso_atual': 3, 'favorito': True,
    }
    assert por_midia[jogo]['total'] is None
    texto = json.dumps(corpo)
    for proibido in ('segredo-do-comentario', '@exemplo.test', 'nota_usuario', 'data_', 'rewatch', 'id_lista',
                     'total_midias', escondido):
        assert proibido not in texto


def test_perfil_privado_so_revela_identidade_minima(client, ator, pg):
    id_ana, ana = ator()
    _, bruno = ator()
    arroba = _aderir(client, ana, visibilidade='privado')
    ItensLista().criar_item(id_ana, _midia(pg, 'anime'), {'status_consumo': 'assistindo', 'favorito': True})

    corpo = client.get(f'{PERFIS}/{arroba}', headers=bruno).get_json()

    assert corpo == {'perfil': {'arroba': arroba, 'nome_exibicao': 'Ana Souza', 'visibilidade': 'privado',
                                'proprio': False, 'relacao': 'nenhuma'}, 'lista': None}


def test_proprio_arroba_e_marcado(client, ator):
    _, ana = ator()
    arroba = _aderir(client, ana, visibilidade='privado')

    assert client.get(f'{PERFIS}/{arroba}', headers=ana).get_json()['perfil']['proprio'] is True


def test_inexistente_e_sem_identidade_dao_o_mesmo_nao_encontrado(client, ator):
    _, bruno = ator()

    inexistente = client.get(f'{PERFIS}/{_arroba()}', headers=bruno)
    invalido = client.get(f'{PERFIS}/a-b', headers=bruno)

    assert inexistente.status_code == invalido.status_code == 404
    assert inexistente.get_json() == invalido.get_json() == {
        'erro': 'Perfil não encontrado', 'codigo': 'nao_encontrado',
    }


@pytest.mark.parametrize('rota', [IDENTIDADE, f'{BUSCA}?busca=ana', f'{PERFIS}/ana_souza'])
def test_anonimo_recebe_401(client, rota):
    assert client.get(rota).status_code == 401


@pytest.mark.parametrize('metodo,rota', [
    ('get', IDENTIDADE), ('post', IDENTIDADE), ('patch', IDENTIDADE),
    ('get', f'{BUSCA}?busca=ana'), ('get', f'{PERFIS}/ana_souza'),
])
def test_flag_desligada_responde_404(client, ator, monkeypatch, metodo, rota):
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', False)
    _, headers = ator()

    assert getattr(client, metodo)(rota, headers=headers, json={}).status_code == 404


# ============================================
# Cadastro
# ============================================

def _registrar(client, pg, **social):
    email = f'reg-{uuid.uuid4().hex}@exemplo.test'
    resposta = client.post('/api/auth/registro', json={
        'nome_completo': 'Nome De Cadastro', 'email': email, 'senha': 'segredo1', **social,
    })
    if resposta.status_code == 201:
        pg['usuarios'].append(resposta.get_json()['id_usuario'])
    return resposta, email


def _identidade_de(client, make_token, id_usuario):
    headers = {'Authorization': f'Bearer {make_token(id_usuario)}'}
    return client.get(IDENTIDADE, headers=headers).get_json()['identidade']


def test_cadastro_com_identidade_cria_conta_e_identidade(client, pg, make_token):
    arroba = _arroba()

    resposta, _ = _registrar(client, pg, arroba=arroba, nome_exibicao='Ana', visibilidade='publico')

    assert resposta.status_code == 201
    assert _identidade_de(client, make_token, resposta.get_json()['id_usuario']) == {
        'arroba': arroba, 'nome_exibicao': 'Ana', 'visibilidade': 'publico',
    }


def test_cadastro_de_cliente_antigo_cria_conta_sem_identidade(client, pg, make_token):
    resposta, _ = _registrar(client, pg)

    assert resposta.status_code == 201
    assert _identidade_de(client, make_token, resposta.get_json()['id_usuario']) is None


def test_cadastro_com_arroba_em_uso_nao_cria_a_conta(client, pg, ator):
    arroba = _aderir(client, ator()[1])

    resposta, email = _registrar(client, pg, arroba=arroba, nome_exibicao='Ana', visibilidade='publico')

    assert resposta.status_code == 409
    assert resposta.get_json()['erro'] == 'Esse @ já está em uso. Escolha outro.'
    assert banco.consultar_um('SELECT 1 FROM usuarios WHERE email = %s', (email,)) is None


def test_cadastro_com_identidade_incompleta_responde_400(client, pg):
    resposta, email = _registrar(client, pg, arroba=_arroba())

    assert resposta.status_code == 400
    assert banco.consultar_um('SELECT 1 FROM usuarios WHERE email = %s', (email,)) is None


def test_cadastro_com_flag_desligada_ignora_a_identidade(client, pg, make_token, monkeypatch):
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', False)

    resposta, _ = _registrar(client, pg, arroba=_arroba(), nome_exibicao='Ana', visibilidade='publico')

    assert resposta.status_code == 201
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', True)
    assert _identidade_de(client, make_token, resposta.get_json()['id_usuario']) is None


# ============================================
# A flag para os clientes
# ============================================

@pytest.mark.parametrize('ligado', [True, False])
def test_perfil_do_dono_e_ping_dizem_se_o_social_esta_ativo(client, ator, monkeypatch, ligado):
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', ligado)
    _, headers = ator()

    assert client.get('/api/usuario/perfil', headers=headers).get_json()['perfil']['social_ativo'] is ligado
    assert client.get('/api/ping').get_json()['social_ativo'] is ligado
