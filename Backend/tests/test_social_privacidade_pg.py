"""Seguimentos e revogação contra o PostgreSQL migrado (spec `perfil-social`, ticket 04).

Deixar de seguir, remover seguidor, bloquear/desbloquear, fechar/publicar o perfil e as listas do dono.
Atores distintos; confere o JSON das respostas, a URL direta do perfil e a busca depois de cada revogação.
Sem TEST_DATABASE_URL, pula.
"""
import threading

import pytest

import banco
import config

from . import test_social_seguimentos_pg as seguimentos
from .test_repositorios_pg import TEST_DATABASE_URL
from .test_social_seguimentos_pg import PERFIS, _decidir, _item, _pedidos, _seguir

pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason='TEST_DATABASE_URL ausente: sem PostgreSQL')

SOCIAL = '/api/social'
pessoa = seguimentos.pessoa
INEXISTENTE = {'erro': 'Perfil não encontrado', 'codigo': 'nao_encontrado'}


@pytest.fixture(autouse=True)
def social_ativo(monkeypatch):
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', True)


def _ler(client, headers, arroba):
    """(status, corpo) da URL direta do perfil."""
    resposta = client.get(f'{PERFIS}/{arroba}', headers=headers)
    return resposta.status_code, resposta.get_json()


def _ve_lista(client, headers, arroba):
    status, corpo = _ler(client, headers, arroba)
    assert status == 200, corpo
    return corpo['lista'] is not None


def _relacao(client, headers, arroba):
    status, corpo = _ler(client, headers, arroba)
    assert status == 200, corpo
    return corpo['perfil']['relacao']


def _acha(client, headers, arroba):
    resposta = client.get(f'{SOCIAL}/usuarios', headers=headers, query_string={'busca': arroba})
    assert resposta.status_code == 200
    return arroba in [u['arroba'] for u in resposta.get_json()['usuarios']]


def _lista(client, headers, qual):
    resposta = client.get(f'{SOCIAL}/{qual}', headers=headers)
    assert resposta.status_code == 200, resposta.get_json()
    return [p['arroba'] for p in resposta.get_json()['pessoas']]


def _aceito_em(id_seguidor, id_seguido):
    linha = banco.consultar_um('SELECT aceito_em FROM seguimentos WHERE id_seguidor = %s AND id_seguido = %s',
                               (id_seguidor, id_seguido))
    return linha and linha['aceito_em']


def _deixar(client, headers, arroba):
    return client.delete(f'{PERFIS}/{arroba}/seguir', headers=headers)


def _remover(client, headers, arroba):
    return client.delete(f'{SOCIAL}/seguidores/{arroba}', headers=headers)


def _bloquear(client, headers, arroba):
    return client.post(f'{SOCIAL}/bloqueios/{arroba}', headers=headers)


def _desbloquear(client, headers, arroba):
    return client.delete(f'{SOCIAL}/bloqueios/{arroba}', headers=headers)


def _fechar(client, headers, manter):
    return client.patch(f'{SOCIAL}/identidade', headers=headers, json={'visibilidade': 'privado', 'manter': manter})


def _publicar(client, headers, vistos):
    return client.patch(f'{SOCIAL}/identidade', headers=headers,
                        json={'visibilidade': 'publico', 'pendentes_vistos': vistos})


def _previa(client, headers):
    resposta = client.get(f'{SOCIAL}/identidade/publicacao', headers=headers)
    assert resposta.status_code == 200
    return resposta.get_json()


# ============================================
# Deixar de seguir (seguidor)
# ============================================

def test_deixar_de_seguir_apaga_o_seguimento_e_seguir_de_novo_comeca_agora(client, pessoa):
    id_ana, _, ana = pessoa('publico')
    id_bruno, bruno, _ = pessoa()
    _seguir(client, bruno, ana)
    antes = _aceito_em(id_bruno, id_ana)

    resposta = _deixar(client, bruno, ana)

    assert (resposta.status_code, resposta.get_json()) == (200, {'relacao': 'nenhuma'})
    assert _relacao(client, bruno, ana) == 'nenhuma'
    assert _aceito_em(id_bruno, id_ana) is None
    _seguir(client, bruno, ana)
    assert _aceito_em(id_bruno, id_ana) > antes


def test_deixar_de_seguir_tambem_desfaz_o_pedido_pendente(client, pessoa):
    _, ana_h, ana = pessoa('privado')
    _, bruno, _ = pessoa()
    _seguir(client, bruno, ana)

    assert _deixar(client, bruno, ana).status_code == 200
    assert _pedidos(client, ana_h) == []


def test_deixar_de_seguir_sem_seguimento_responde_404_e_nao_apaga_a_recusa(client, pessoa):
    _, ana_h, ana = pessoa('privado')
    _, bruno, bruno_arroba = pessoa()
    _seguir(client, bruno, ana)
    _decidir(client, ana_h, bruno_arroba, 'recusar')

    assert _deixar(client, bruno, ana).status_code == 404
    assert _seguir(client, bruno, ana).status_code == 409


# ============================================
# Remover seguidor (dono)
# ============================================

def test_remover_seguidor_no_publico_nao_impede_visitar_nem_voltar_a_seguir(client, pessoa):
    _, ana_h, ana = pessoa('publico')
    _, bruno, bruno_arroba = pessoa()
    _seguir(client, bruno, ana)

    resposta = _remover(client, ana_h, bruno_arroba)

    assert resposta.status_code == 200
    assert _lista(client, ana_h, 'seguidores') == []
    assert (_relacao(client, bruno, ana), _ve_lista(client, bruno, ana)) == ('nenhuma', True)
    assert _acha(client, bruno, ana)
    assert _seguir(client, bruno, ana).get_json() == {'relacao': 'seguindo'}


def test_remover_seguidor_no_privado_revoga_o_acesso(client, pessoa, pg):
    id_ana, ana_h, ana = pessoa('privado')
    _, bruno, bruno_arroba = pessoa()
    _item(pg, id_ana)
    _seguir(client, bruno, ana)
    _decidir(client, ana_h, bruno_arroba, 'aceitar')
    assert _ve_lista(client, bruno, ana)

    assert _remover(client, ana_h, bruno_arroba).status_code == 200

    assert (_relacao(client, bruno, ana), _ve_lista(client, bruno, ana)) == ('nenhuma', False)


def test_remover_quem_nao_segue_responde_404(client, pessoa):
    _, ana_h, ana = pessoa('privado')
    _, bruno, bruno_arroba = pessoa()
    _seguir(client, bruno, ana)

    # Pedido pendente não é seguidor: a decisão sobre ele é recusar.
    assert _remover(client, ana_h, bruno_arroba).status_code == 404
    assert _pedidos(client, ana_h) == [bruno_arroba]


# ============================================
# Bloquear e desbloquear
# ============================================

def test_bloquear_desfaz_tudo_nos_dois_sentidos_e_vale_para_os_dois(client, pessoa):
    _, ana_h, ana = pessoa('publico')
    _, bruno, bruno_arroba = pessoa('privado')
    _seguir(client, bruno, ana)
    _seguir(client, ana_h, bruno_arroba)
    assert _pedidos(client, bruno) == [ana]

    resposta = _bloquear(client, ana_h, bruno_arroba)

    assert resposta.status_code == 200
    assert _pedidos(client, bruno) == []
    assert _lista(client, ana_h, 'seguidores') == [] and _lista(client, ana_h, 'seguindo') == []
    assert _lista(client, ana_h, 'bloqueios') == [bruno_arroba]
    for visitante, alvo in ((bruno, ana), (ana_h, bruno_arroba)):
        assert _ler(client, visitante, alvo) == (404, INEXISTENTE)
        assert not _acha(client, visitante, alvo)
        assert (_seguir(client, visitante, alvo).status_code) == 404
    # Quem foi bloqueado não descobre o bloqueio tentando bloquear de volta.
    assert _bloquear(client, bruno, ana).get_json() == INEXISTENTE
    assert _lista(client, bruno, 'bloqueios') == []


def test_desbloquear_nao_restaura_o_seguimento(client, pessoa):
    _, ana_h, ana = pessoa('publico')
    _, bruno, bruno_arroba = pessoa()
    _seguir(client, bruno, ana)
    _bloquear(client, ana_h, bruno_arroba)

    resposta = _desbloquear(client, ana_h, bruno_arroba)

    assert resposta.status_code == 200
    assert _lista(client, ana_h, 'bloqueios') == []
    assert _relacao(client, bruno, ana) == 'nenhuma'
    assert _lista(client, ana_h, 'seguidores') == []
    assert _acha(client, bruno, ana)
    assert _desbloquear(client, ana_h, bruno_arroba).status_code == 404


def test_bloquear_preserva_a_espera_da_recusa(client, pessoa):
    _, ana_h, ana = pessoa('privado')
    _, bruno, bruno_arroba = pessoa()
    _seguir(client, bruno, ana)
    _decidir(client, ana_h, bruno_arroba, 'recusar')
    _bloquear(client, ana_h, bruno_arroba)
    _desbloquear(client, ana_h, bruno_arroba)

    assert _seguir(client, bruno, ana).status_code == 409


def test_bloquear_a_si_mesmo_400_inexistente_404_e_repetir_nao_duplica(client, pessoa):
    _, ana_h, ana = pessoa()
    _, _, bruno_arroba = pessoa()

    assert _bloquear(client, ana_h, ana).status_code == 400
    assert _bloquear(client, ana_h, 'ninguem_aqui').status_code == 404
    assert _bloquear(client, ana_h, bruno_arroba).status_code == 200
    assert _bloquear(client, ana_h, bruno_arroba).status_code == 200
    assert _lista(client, ana_h, 'bloqueios') == [bruno_arroba]


def test_bloquear_sem_identidade_propria_vale(client, pessoa):
    _, _, ana = pessoa('publico')
    _, sem_identidade, _ = pessoa(identidade=False)

    assert _bloquear(client, sem_identidade, ana).status_code == 200
    assert _ler(client, sem_identidade, ana) == (404, INEXISTENTE)


def test_bloquear_e_seguir_ao_mesmo_tempo_nunca_deixam_seguimento(app, client, pessoa):
    id_ana, ana_h, ana = pessoa('publico')
    id_bruno, bruno, bruno_arroba = pessoa()
    barreira = threading.Barrier(5)

    def seguir():
        barreira.wait()
        app.test_client().post(f'{PERFIS}/{ana}/seguir', headers=bruno)

    def bloquear():
        barreira.wait()
        app.test_client().post(f'{SOCIAL}/bloqueios/{bruno_arroba}', headers=ana_h)

    threads = [threading.Thread(target=seguir) for _ in range(4)] + [threading.Thread(target=bloquear)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert banco.consultar('SELECT 1 FROM seguimentos WHERE %s IN (id_seguidor, id_seguido) '
                           'AND %s IN (id_seguidor, id_seguido)', (id_ana, id_bruno)) == []


# ============================================
# Fechar o perfil: só os mantidos continuam
# ============================================

def test_fechar_revoga_todos_menos_os_mantidos(client, pessoa, pg):
    id_ana, ana_h, ana = pessoa('publico')
    _, bruno, bruno_arroba = pessoa()
    _, carla, carla_arroba = pessoa()
    _, davi, _ = pessoa()
    _item(pg, id_ana)
    _seguir(client, bruno, ana)
    _seguir(client, carla, ana)
    # Davi segue depois de Ana abrir o diálogo com a lista [Bruno, Carla]: não está na lista, sai.
    _seguir(client, davi, ana)

    resposta = _fechar(client, ana_h, [bruno_arroba, f'@{bruno_arroba.upper()}', 'ninguem_aqui'])

    assert resposta.status_code == 200
    assert resposta.get_json()['identidade']['visibilidade'] == 'privado'
    assert _lista(client, ana_h, 'seguidores') == [bruno_arroba]
    assert (_relacao(client, bruno, ana), _ve_lista(client, bruno, ana)) == ('seguindo', True)
    for fora in (carla, davi):
        assert (_relacao(client, fora, ana), _ve_lista(client, fora, ana)) == ('nenhuma', False)
    assert _seguir(client, carla, ana).get_json() == {'relacao': 'solicitado'}
    assert _lista(client, ana_h, 'seguidores') == [bruno_arroba]
    assert carla_arroba in _pedidos(client, ana_h)


def test_fechar_sem_lista_revoga_todos(client, pessoa):
    _, ana_h, ana = pessoa('publico')
    _, bruno, _ = pessoa()
    _seguir(client, bruno, ana)

    assert client.patch(f'{SOCIAL}/identidade', headers=ana_h, json={'visibilidade': 'privado'}).status_code == 200
    assert _ve_lista(client, bruno, ana) is False


def test_fechar_e_seguir_ao_mesmo_tempo_so_deixam_os_mantidos(app, client, pessoa):
    _, ana_h, ana = pessoa('publico')
    visitantes = [pessoa()[1] for _ in range(4)]
    barreira = threading.Barrier(5)

    def seguir(headers):
        barreira.wait()
        app.test_client().post(f'{PERFIS}/{ana}/seguir', headers=headers)

    def fechar():
        barreira.wait()
        _fechar(app.test_client(), ana_h, [])

    threads = [threading.Thread(target=seguir, args=(h,)) for h in visitantes] + [threading.Thread(target=fechar)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert _lista(client, ana_h, 'seguidores') == []
    assert all(_relacao(client, h, ana) in ('nenhuma', 'solicitado') for h in visitantes)


# ============================================
# Publicar: converte os pendentes de agora, preserva recusas e bloqueios
# ============================================

def test_publicar_converte_pendentes_a_partir_de_agora_e_preserva_recusa_e_bloqueio(client, pessoa, pg):
    id_ana, ana_h, ana = pessoa('privado')
    id_bruno, bruno, bruno_arroba = pessoa()
    _, carla, carla_arroba = pessoa()
    _, davi, davi_arroba = pessoa()
    _, eva, eva_arroba = pessoa()
    _item(pg, id_ana)
    for h in (bruno, carla, davi, eva):
        _seguir(client, h, ana)
    _decidir(client, ana_h, davi_arroba, 'recusar')
    _bloquear(client, ana_h, eva_arroba)
    assert _previa(client, ana_h) == {'pendentes': 2}
    pedido_em = banco.consultar_um(
        'SELECT pedido_em FROM seguimentos WHERE id_seguidor = %s AND id_seguido = %s', (id_bruno, id_ana))['pedido_em']

    resposta = _publicar(client, ana_h, 2)

    assert resposta.status_code == 200
    assert resposta.get_json()['identidade']['visibilidade'] == 'publico'
    assert sorted(_lista(client, ana_h, 'seguidores')) == sorted([bruno_arroba, carla_arroba])
    assert _aceito_em(id_bruno, id_ana) > pedido_em
    assert _pedidos(client, ana_h) == []
    # Davi, recusado, lê o público e pode segui-lo (seguir o público não é pedido); Eva continua bloqueada.
    assert (_relacao(client, davi, ana), _ve_lista(client, davi, ana)) == ('nenhuma', True)
    assert _seguir(client, davi, ana).get_json() == {'relacao': 'seguindo'}
    assert _ler(client, eva, ana) == (404, INEXISTENTE)


def test_publicar_com_pedido_novo_depois_da_previa_responde_409_e_nada_muda(client, pessoa):
    _, ana_h, ana = pessoa('privado')
    _, bruno, _ = pessoa()
    _, carla, _ = pessoa()
    _seguir(client, bruno, ana)
    assert _previa(client, ana_h) == {'pendentes': 1}
    _seguir(client, carla, ana)

    resposta = _publicar(client, ana_h, 1)

    assert resposta.status_code == 409
    assert resposta.get_json()['codigo'] == 'conflito'
    assert client.get(f'{SOCIAL}/identidade', headers=ana_h).get_json()['identidade']['visibilidade'] == 'privado'
    assert len(_pedidos(client, ana_h)) == 2
    assert _previa(client, ana_h) == {'pendentes': 2}
    assert _publicar(client, ana_h, 2).status_code == 200
    assert _lista(client, ana_h, 'seguidores') != []


def test_publicar_sem_os_pendentes_vistos_responde_400(client, pessoa):
    _, ana_h, _ = pessoa('privado')

    assert client.patch(f'{SOCIAL}/identidade', headers=ana_h, json={'visibilidade': 'publico'}).status_code == 400


def test_renomear_sozinho_continua_valendo_e_nao_mexe_na_audiencia(client, pessoa):
    _, ana_h, ana = pessoa('publico')
    _, bruno, _ = pessoa()
    _seguir(client, bruno, ana)

    resposta = client.patch(f'{SOCIAL}/identidade', headers=ana_h, json={'nome_exibicao': 'Ana Nova'})

    assert resposta.get_json()['identidade']['nome_exibicao'] == 'Ana Nova'
    assert _relacao(client, bruno, ana) == 'seguindo'


def test_nome_e_audiencia_no_mesmo_patch_sao_uma_transacao(app, client, pessoa, monkeypatch):
    """Falha ao gravar o nome desfaz o fechar do mesmo PATCH: nada muda pela metade."""
    from repositories import social

    _, ana_h, ana = pessoa('publico')
    _, bruno, _ = pessoa()
    _seguir(client, bruno, ana)

    def falha(*_args, **_kwargs):
        raise RuntimeError('nome não gravou')

    monkeypatch.setattr(social, 'renomear', falha)
    monkeypatch.setitem(app.config, 'PROPAGATE_EXCEPTIONS', False)
    resposta = client.patch(f'{SOCIAL}/identidade', headers=ana_h,
                            json={'visibilidade': 'privado', 'manter': [], 'nome_exibicao': 'Ana Nova'})

    assert resposta.status_code == 500
    assert client.get(f'{SOCIAL}/identidade', headers=ana_h).get_json()['identidade']['visibilidade'] == 'publico'
    assert _relacao(client, bruno, ana) == 'seguindo'


# ============================================
# Listas só do dono
# ============================================


def test_listas_sao_so_do_dono_com_nome_e_arroba(client, pessoa):
    _, ana_h, ana = pessoa('publico', nome='Ana')
    _, bruno, bruno_arroba = pessoa(nome='Bruno')
    _seguir(client, bruno, ana)

    resposta = client.get(f'{SOCIAL}/seguidores', headers=ana_h)

    assert resposta.get_json() == {'pessoas': [{'arroba': bruno_arroba, 'nome_exibicao': 'Bruno'}]}
    assert _lista(client, bruno, 'seguindo') == [ana]
    assert _lista(client, bruno, 'seguidores') == []
    # Nenhuma lista ou contagem alheia no perfil.
    _, corpo = _ler(client, bruno, ana)
    assert set(corpo['perfil']) == {'arroba', 'nome_exibicao', 'visibilidade', 'proprio', 'relacao'}


# ============================================
# Matriz de acesso pela URL direta e pela busca
# ============================================

@pytest.mark.parametrize(('cenario', 'esperado'), [
    ('dono', (200, True, True)),
    ('publico', (200, True, True)),
    ('privado_sem_seguimento', (200, False, True)),
    ('privado_pendente', (200, False, True)),
    ('privado_aprovado', (200, True, True)),
    ('privado_removido', (200, False, True)),
    ('privado_deixou', (200, False, True)),
    ('bloqueou_o_dono', (404, None, False)),
    ('bloqueado_pelo_dono', (404, None, False)),
])
def test_matriz_de_acesso(client, pessoa, pg, cenario, esperado):
    """(status da URL direta, se vê a Lista, se acha na busca)."""
    id_ana, ana_h, ana = pessoa('publico' if cenario == 'publico' else 'privado')
    _, bruno, bruno_arroba = pessoa()
    _item(pg, id_ana)
    visitante = ana_h if cenario == 'dono' else bruno
    if cenario in ('privado_pendente', 'privado_aprovado', 'privado_removido', 'privado_deixou'):
        _seguir(client, bruno, ana)
    if cenario in ('privado_aprovado', 'privado_removido', 'privado_deixou'):
        _decidir(client, ana_h, bruno_arroba, 'aceitar')
    if cenario == 'privado_removido':
        _remover(client, ana_h, bruno_arroba)
    if cenario == 'privado_deixou':
        _deixar(client, bruno, ana)
    if cenario == 'bloqueou_o_dono':
        _bloquear(client, bruno, ana)
    if cenario == 'bloqueado_pelo_dono':
        _bloquear(client, ana_h, bruno_arroba)

    status, corpo = _ler(client, visitante, ana)
    ve = corpo['lista'] is not None if status == 200 else None

    assert (status, ve, _acha(client, visitante, ana)) == esperado


@pytest.mark.parametrize(('metodo', 'rota'), [
    ('delete', f'{PERFIS}/alguem/seguir'), ('delete', f'{SOCIAL}/seguidores/alguem'),
    ('post', f'{SOCIAL}/bloqueios/alguem'), ('delete', f'{SOCIAL}/bloqueios/alguem'),
    ('get', f'{SOCIAL}/seguidores'), ('get', f'{SOCIAL}/seguindo'), ('get', f'{SOCIAL}/bloqueios'),
    ('get', f'{SOCIAL}/identidade/publicacao'),
])
def test_anonimo_recebe_401_e_flag_desligada_404(client, pessoa, monkeypatch, metodo, rota):
    _, headers, _ = pessoa()

    assert getattr(client, metodo)(rota).status_code == 401
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', False)
    assert getattr(client, metodo)(rota, headers=headers).status_code == 404


# ============================================
# Apagar a conta não deixa registro social
# ============================================

def test_apagar_a_conta_leva_identidade_seguimentos_pedidos_bloqueios_e_atividade(client, pessoa, pg):
    id_ana, ana_h, ana = pessoa('privado')
    id_bruno, bruno, bruno_arroba = pessoa('publico')
    _, carla, carla_arroba = pessoa()
    _item(pg, id_ana)
    _seguir(client, bruno, ana)
    _seguir(client, ana_h, bruno_arroba)
    _seguir(client, carla, ana)
    _decidir(client, ana_h, bruno_arroba, 'aceitar')
    _bloquear(client, carla, bruno_arroba)
    _bloquear(client, ana_h, carla_arroba)
    banco.executar("INSERT INTO atividades (id_usuario, id_lista, tipo, status_consumo) "
                   "SELECT id_usuario, id_lista, 'adicao', status_consumo FROM lista_usuarios WHERE id_usuario = %s",
                   (id_ana,))

    banco.executar('DELETE FROM usuarios WHERE id_usuario = %s', (id_ana,))

    for tabela, colunas in (('identidades_sociais', ['id_usuario']), ('atividades', ['id_usuario']),
                            ('seguimentos', ['id_seguidor', 'id_seguido']),
                            ('bloqueios', ['id_autor', 'id_bloqueado'])):
        condicao = ' OR '.join(f'{c} = %(id)s' for c in colunas)
        assert banco.consultar(f'SELECT 1 FROM {tabela} WHERE {condicao}', {'id': id_ana}) == [], tabela
    assert _ler(client, bruno, ana) == (404, INEXISTENTE)
    assert _lista(client, bruno, 'seguidores') == [] and _lista(client, bruno, 'seguindo') == []
