"""Seguir, solicitar e decidir pedidos contra o PostgreSQL migrado (spec `perfil-social`, ticket 03).

Atores distintos: Ana (seguida), Bruno (seguidor) e Carla (terceira sem autorização). Confere o JSON das
respostas. Os pedidos têm rota e tabela próprias: nada vem das Notificações. Sem TEST_DATABASE_URL, pula.
"""
import threading
import uuid

import pytest

import banco
import config
from repositories import Catalogo, ItensLista

from .helpers import criar_usuario
from .test_repositorios_pg import TEST_DATABASE_URL

pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason='TEST_DATABASE_URL ausente: sem PostgreSQL')

PERFIS = '/api/social/perfis'
PEDIDOS = '/api/social/pedidos'
PENDENTE = {'erro': 'Este pedido não está mais pendente.', 'codigo': 'nao_encontrado'}


@pytest.fixture(autouse=True)
def social_ativo(monkeypatch):
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', True)


@pytest.fixture
def pessoa(client, pg, make_token):
    """`pessoa(visibilidade)`: (id, headers, arroba) de um Usuário novo com identidade social."""
    def nova(visibilidade='publico', nome='Pessoa', identidade=True):
        id_usuario = criar_usuario(pg)
        headers = {'Authorization': f'Bearer {make_token(id_usuario)}'}
        arroba = f'v_{uuid.uuid4().hex[:12]}'
        if identidade:
            resposta = client.post('/api/social/identidade', headers=headers,
                                   json={'arroba': arroba, 'nome_exibicao': nome, 'visibilidade': visibilidade})
            assert resposta.status_code == 201, resposta.get_json()
        return id_usuario, headers, arroba

    return nova


def _seguir(client, headers, arroba):
    return client.post(f'{PERFIS}/{arroba}/seguir', headers=headers)


def _perfil(client, headers, arroba):
    resposta = client.get(f'{PERFIS}/{arroba}', headers=headers)
    assert resposta.status_code == 200
    return resposta.get_json()


def _decidir(client, headers, arroba, decisao):
    return client.post(f'{PEDIDOS}/{arroba}', headers=headers, json={'decisao': decisao})


def _pedidos(client, headers):
    resposta = client.get(PEDIDOS, headers=headers)
    assert resposta.status_code == 200
    return [p['arroba'] for p in resposta.get_json()['pedidos']]


def _item(pg, id_usuario, privado=False):
    id_midia = Catalogo().criar('anime', {'titulo_original': f'PG {uuid.uuid4().hex}', 'numero_episodios': 12})
    pg['midias'].append(id_midia)
    ItensLista().criar_item(id_usuario, id_midia, {'status_consumo': 'assistindo', 'progresso_atual': 2,
                                                   'privado': privado})
    return id_midia


# ============================================
# Perfil público: seguir na hora
# ============================================

def test_seguir_perfil_publico_vale_na_hora(client, pessoa):
    _, _, ana = pessoa('publico')
    _, bruno, _ = pessoa()

    assert _perfil(client, bruno, ana)['perfil']['relacao'] == 'nenhuma'
    resposta = _seguir(client, bruno, ana)

    assert resposta.status_code == 200
    assert resposta.get_json() == {'relacao': 'seguindo'}
    assert _perfil(client, bruno, ana)['perfil']['relacao'] == 'seguindo'


def test_seguir_de_novo_nao_duplica(client, pessoa):
    _, ana_h, ana = pessoa('publico')
    _, bruno, _ = pessoa()

    assert _seguir(client, bruno, ana).get_json() == {'relacao': 'seguindo'}
    assert _seguir(client, bruno, ana).get_json() == {'relacao': 'seguindo'}
    assert _pedidos(client, ana_h) == []


def test_seguir_exige_identidade_propria(client, pessoa):
    _, _, ana = pessoa('publico')
    _, sem_identidade, _ = pessoa(identidade=False)

    resposta = _seguir(client, sem_identidade, ana)

    assert resposta.status_code == 403
    assert resposta.get_json()['codigo'] == 'acesso_negado'
    assert _perfil(client, sem_identidade, ana)['perfil']['relacao'] == 'nenhuma'


def test_nao_segue_a_si_mesmo(client, pessoa):
    _, ana_h, ana = pessoa('publico')

    assert _seguir(client, ana_h, ana).status_code == 400
    perfil = _perfil(client, ana_h, ana)['perfil']
    assert (perfil['proprio'], perfil['relacao']) == (True, 'nenhuma')


def test_seguir_inexistente_responde_404(client, pessoa):
    _, bruno, _ = pessoa()

    assert _seguir(client, bruno, 'ninguem_aqui').status_code == 404


# ============================================
# Perfil privado: solicitar, aceitar, recusar, cancelar
# ============================================

def test_privado_aprovado_ve_a_lista_atual_nao_privada(client, pessoa, pg):
    id_ana, ana_h, ana = pessoa('privado', nome='Ana')
    _, bruno, bruno_arroba = pessoa(nome='Bruno')
    _, carla, _ = pessoa(nome='Carla')
    visivel = _item(pg, id_ana)
    _item(pg, id_ana, privado=True)

    assert _seguir(client, bruno, ana).get_json() == {'relacao': 'solicitado'}
    pendente = _perfil(client, bruno, ana)
    assert pendente['perfil']['relacao'] == 'solicitado'
    assert pendente['lista'] is None

    resposta = client.get(PEDIDOS, headers=ana_h)
    [pedido] = resposta.get_json()['pedidos']
    assert set(pedido) == {'arroba', 'nome_exibicao', 'pedido_em'}
    assert (pedido['arroba'], pedido['nome_exibicao']) == (bruno_arroba, 'Bruno')

    aceito = _decidir(client, ana_h, bruno_arroba, 'aceitar')
    assert aceito.status_code == 200

    aprovado = _perfil(client, bruno, ana)
    assert aprovado['perfil']['relacao'] == 'seguindo'
    assert [i['id_midia'] for i in aprovado['lista']] == [visivel]
    assert _pedidos(client, ana_h) == []
    # Carla, sem seguimento, continua sem a Lista.
    assert _perfil(client, carla, ana)['lista'] is None
    assert _perfil(client, carla, ana)['perfil']['relacao'] == 'nenhuma'


def test_aceite_registra_o_inicio_do_acesso(client, pessoa):
    id_ana, ana_h, ana = pessoa('privado')
    id_bruno, bruno, bruno_arroba = pessoa()
    _seguir(client, bruno, ana)
    _decidir(client, ana_h, bruno_arroba, 'aceitar')

    seguimento = banco.consultar_um('SELECT estado, pedido_em, aceito_em FROM seguimentos '
                                 'WHERE id_seguidor = %s AND id_seguido = %s', (id_bruno, id_ana))

    assert seguimento['estado'] == 'aceito'
    assert seguimento['aceito_em'] >= seguimento['pedido_em']


def test_so_o_destinatario_decide(client, pessoa):
    _, ana_h, ana = pessoa('privado')
    _, bruno, bruno_arroba = pessoa()
    _, carla, _ = pessoa()
    _seguir(client, bruno, ana)

    assert _pedidos(client, carla) == []
    assert _pedidos(client, bruno) == []
    assert _decidir(client, carla, bruno_arroba, 'aceitar').get_json() == PENDENTE
    assert _decidir(client, bruno, ana, 'aceitar').status_code == 404
    assert _decidir(client, bruno, bruno_arroba, 'aceitar').status_code == 404

    assert _perfil(client, bruno, ana)['perfil']['relacao'] == 'solicitado'
    assert _pedidos(client, ana_h) == [bruno_arroba]


def test_decisao_invalida_responde_400(client, pessoa):
    _, ana_h, ana = pessoa('privado')
    _, bruno, bruno_arroba = pessoa()
    _seguir(client, bruno, ana)

    assert _decidir(client, ana_h, bruno_arroba, 'talvez').status_code == 400
    assert _pedidos(client, ana_h) == [bruno_arroba]


def test_cancelar_antes_do_aceite_e_o_aceite_depois_responde_nao_pendente(client, pessoa):
    _, ana_h, ana = pessoa('privado')
    _, bruno, bruno_arroba = pessoa()
    _seguir(client, bruno, ana)

    cancelado = client.delete(f'{PERFIS}/{ana}/pedido', headers=bruno)

    assert cancelado.status_code == 200
    assert cancelado.get_json() == {'relacao': 'nenhuma'}
    assert _pedidos(client, ana_h) == []
    assert _decidir(client, ana_h, bruno_arroba, 'aceitar').get_json() == PENDENTE
    assert _perfil(client, bruno, ana)['perfil']['relacao'] == 'nenhuma'
    # Cancelar não impõe espera.
    assert _seguir(client, bruno, ana).get_json() == {'relacao': 'solicitado'}


def test_cancelar_sem_pedido_pendente_responde_404_e_nao_desfaz_o_seguir(client, pessoa):
    _, _, ana = pessoa('publico')
    _, bruno, _ = pessoa()
    _seguir(client, bruno, ana)

    assert client.delete(f'{PERFIS}/{ana}/pedido', headers=bruno).get_json() == PENDENTE
    assert _perfil(client, bruno, ana)['perfil']['relacao'] == 'seguindo'


def test_decidir_pedido_ja_decidido_responde_nao_pendente(client, pessoa):
    _, ana_h, ana = pessoa('privado')
    _, bruno, bruno_arroba = pessoa()
    _seguir(client, bruno, ana)
    _decidir(client, ana_h, bruno_arroba, 'aceitar')

    assert _decidir(client, ana_h, bruno_arroba, 'recusar').get_json() == PENDENTE
    assert _perfil(client, bruno, ana)['perfil']['relacao'] == 'seguindo'


def test_recusa_nao_e_anunciada_e_bloqueia_novo_pedido_por_sete_dias(client, pessoa):
    id_ana, ana_h, ana = pessoa('privado')
    id_bruno, bruno, bruno_arroba = pessoa()
    _seguir(client, bruno, ana)

    assert _decidir(client, ana_h, bruno_arroba, 'recusar').status_code == 200

    recusado = _perfil(client, bruno, ana)
    assert recusado['perfil']['relacao'] == 'nenhuma'
    assert recusado['lista'] is None
    assert _pedidos(client, ana_h) == []
    de_novo = _seguir(client, bruno, ana)
    assert de_novo.status_code == 409
    assert de_novo.get_json() == {'erro': 'Não é possível solicitar acesso agora.', 'codigo': 'conflito'}
    assert client.get('/api/notificacoes', headers=bruno).get_json() == {'notificacoes': []}

    banco.executar("UPDATE seguimentos SET recusado_em = now() - interval '7 days 1 minute' "
                   'WHERE id_seguidor = %s AND id_seguido = %s', (id_bruno, id_ana))

    assert _seguir(client, bruno, ana).get_json() == {'relacao': 'solicitado'}
    assert _pedidos(client, ana_h) == [bruno_arroba]
    assert banco.consultar_um('SELECT count(*) AS n, bool_and(recusado_em IS NULL) AS limpo FROM seguimentos '
                              'WHERE id_seguidor = %s AND id_seguido = %s', (id_bruno, id_ana)) == {'n': 1,
                                                                                                   'limpo': True}


def test_recusa_recente_nao_impede_seguir_o_perfil_que_virou_publico(client, pessoa):
    id_ana, ana_h, ana = pessoa('privado')
    id_bruno, bruno, bruno_arroba = pessoa()
    _seguir(client, bruno, ana)
    _decidir(client, ana_h, bruno_arroba, 'recusar')
    publicar = client.patch('/api/social/identidade', headers=ana_h,
                            json={'visibilidade': 'publico', 'pendentes_vistos': 0})
    assert publicar.status_code == 200, publicar.get_json()

    assert _seguir(client, bruno, ana).get_json() == {'relacao': 'seguindo'}  # seguir o público não é pedido
    linha = banco.consultar_um('SELECT estado, recusado_em, aceito_marco FROM seguimentos '
                               'WHERE id_seguidor = %s AND id_seguido = %s', (id_bruno, id_ana))
    assert (linha['estado'], linha['recusado_em'], linha['aceito_marco'] is not None) == ('aceito', None, True)


def test_pedidos_concorrentes_viram_um_so(app, client, pessoa):
    _, ana_h, ana = pessoa('privado')
    _, bruno, bruno_arroba = pessoa()
    respostas = []
    barreira = threading.Barrier(4)

    def solicitar():
        barreira.wait()
        respostas.append(app.test_client().post(f'{PERFIS}/{ana}/seguir', headers=bruno).get_json())

    threads = [threading.Thread(target=solicitar) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert respostas == [{'relacao': 'solicitado'}] * 4
    assert _pedidos(client, ana_h) == [bruno_arroba]


def test_aceitar_e_cancelar_ao_mesmo_tempo_tem_um_resultado_coerente(app, client, pessoa):
    _, ana_h, ana = pessoa('privado')
    _, bruno, bruno_arroba = pessoa()
    _seguir(client, bruno, ana)
    status = {}
    barreira = threading.Barrier(2)

    def aceitar():
        barreira.wait()
        status['aceitar'] = _decidir(app.test_client(), ana_h, bruno_arroba, 'aceitar').status_code

    def cancelar():
        barreira.wait()
        status['cancelar'] = app.test_client().delete(f'{PERFIS}/{ana}/pedido', headers=bruno).status_code

    threads = [threading.Thread(target=aceitar), threading.Thread(target=cancelar)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    relacao = _perfil(client, bruno, ana)['perfil']['relacao']
    assert sorted(status.values()) == [200, 404]
    assert relacao == ('seguindo' if status['aceitar'] == 200 else 'nenhuma')
    assert _pedidos(client, ana_h) == []


# ============================================
# Pedidos fora das Notificações
# ============================================

def test_mais_de_50_avisos_marcar_lidas_e_preferencias_nao_mexem_nos_pedidos(client, pessoa):
    id_ana, ana_h, ana = pessoa('privado')
    _, bruno, bruno_arroba = pessoa()
    _seguir(client, bruno, ana)
    noticias = banco.consultar("INSERT INTO noticias (titulo) SELECT 'Aviso ' || n FROM generate_series(1, 55) n "
                               'RETURNING id_noticia')
    ids = [n['id_noticia'] for n in noticias]
    try:
        banco.executar('INSERT INTO notificacoes (id_usuario, id_noticia) SELECT %s, unnest(%s::uuid[])',
                       (id_ana, ids))

        avisos = client.get('/api/notificacoes', headers=ana_h).get_json()['notificacoes']
        assert len(avisos) == 50
        assert all(a['origem'] == 'noticia' for a in avisos)
        assert _pedidos(client, ana_h) == [bruno_arroba]

        assert client.put('/api/notificacoes/marcar-todas-lidas', headers=ana_h).status_code == 200
        assert client.put('/api/preferencias', headers=ana_h,
                          json={'avisar_noticias': False, 'avisar_episodios': False}).status_code == 200

        assert _pedidos(client, ana_h) == [bruno_arroba]
        assert _perfil(client, bruno, ana)['perfil']['relacao'] == 'solicitado'
        assert client.get('/api/notificacoes', headers=ana_h, query_string={'nao_lidas': 'true'}).get_json() == {
            'notificacoes': []}
    finally:
        banco.executar('DELETE FROM noticias WHERE id_noticia = ANY(%s::uuid[])', (ids,))


def test_pedido_e_decisao_nao_geram_aviso(client, pessoa):
    _, ana_h, ana = pessoa('privado')
    _, bruno, bruno_arroba = pessoa()

    _seguir(client, bruno, ana)
    _decidir(client, ana_h, bruno_arroba, 'aceitar')

    assert client.get('/api/notificacoes', headers=ana_h).get_json() == {'notificacoes': []}
    assert client.get('/api/notificacoes', headers=bruno).get_json() == {'notificacoes': []}


def test_seguimentos_saem_com_a_conta(client, pessoa):
    id_ana, _, ana = pessoa('privado')
    id_bruno, bruno, _ = pessoa()
    _seguir(client, bruno, ana)

    banco.executar('DELETE FROM usuarios WHERE id_usuario = %s', (id_bruno,))

    assert banco.consultar('SELECT 1 FROM seguimentos WHERE id_seguido = %s', (id_ana,)) == []


@pytest.mark.parametrize(('metodo', 'rota'), [
    ('post', f'{PERFIS}/alguem/seguir'), ('delete', f'{PERFIS}/alguem/pedido'),
    ('get', PEDIDOS), ('post', f'{PEDIDOS}/alguem'),
])
def test_anonimo_recebe_401_e_flag_desligada_404(client, pessoa, monkeypatch, metodo, rota):
    _, headers, _ = pessoa()

    assert getattr(client, metodo)(rota).status_code == 401
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', False)
    assert getattr(client, metodo)(rota, headers=headers, json={'decisao': 'aceitar'}).status_code == 404
