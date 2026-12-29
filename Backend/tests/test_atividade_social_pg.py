"""Atividade autorizada no Início e no Perfil contra o PostgreSQL migrado (spec `perfil-social`, ticket 05).

As entradas nascem da rota da Lista de verdade; as leituras são `GET /api/atividade/todos` (Início) e
`GET /api/social/perfis/<arroba>/atividade` (Perfil). Atores distintos (dono, seguidor, terceiro, anônimo);
confere o JSON. Sem TEST_DATABASE_URL, pula.
"""
import pytest

import banco
import config

from . import test_social_seguimentos_pg as seguimentos
from .test_atividade_pg import _adicionar, _editar, _mais_um
from .test_contrato_rotas_pg import catalogo, prefixo  # noqa: F401 (fixtures)
from .test_repositorios_pg import TEST_DATABASE_URL
from .test_social_privacidade_pg import _bloquear, _deixar, _desbloquear, _fechar, _publicar, _remover
from .test_social_seguimentos_pg import PERFIS, _decidir, _pedidos, _seguir

pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason='TEST_DATABASE_URL ausente: sem PostgreSQL')

pessoa = seguimentos.pessoa
TODOS = '/api/atividade/todos'
#: Os campos que um terceiro recebe de uma entrada; nada de carimbos, `oculta`, id do Item ou do dono.
CAMPOS = {'id_atividade', 'autor', 'proprio', 'so_voce', 'tipo', 'status_consumo', 'progresso_de',
          'progresso_para', 'registrado_em', 'atualizado_em', 'id_midia', 'tipo_midia', 'titulo'}


@pytest.fixture(autouse=True)
def social_ativo(monkeypatch):
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', True)


def _pagina(client, headers, url, **consulta):
    resposta = client.get(url, headers=headers, query_string=consulta)
    assert resposta.status_code == 200, resposta.get_json()
    return resposta.get_json()


def _inicio(client, headers, **consulta):
    return _pagina(client, headers, TODOS, **consulta)['itens']


def _perfil(client, headers, arroba, **consulta):
    return _pagina(client, headers, f'{PERFIS}/{arroba}/atividade', **consulta)['itens']


def _resumo(itens):
    """(@ do autor, tipo, de, para) de cada entrada, da mais recente para a mais antiga."""
    return [((e['autor'] or {}).get('arroba'), e['tipo'], e['progresso_de'], e['progresso_para']) for e in itens]


def _antes(id_usuario, minutos):
    """As entradas do autor como se tivessem sido registradas `minutos` antes (fora da janela de agrupamento,
    e antes de um seguimento feito agora)."""
    banco.executar("UPDATE atividades SET registrado_em = registrado_em - make_interval(mins => %s), "
                   "atualizado_em = atualizado_em - make_interval(mins => %s) WHERE id_usuario = %s",
                   (minutos, minutos, id_usuario))


def _seguimento_antes(id_seguidor, id_seguido, minutos):
    banco.executar("UPDATE seguimentos SET aceito_em = aceito_em - make_interval(mins => %s) "
                   "WHERE id_seguidor = %s AND id_seguido = %s", (minutos, id_seguidor, id_seguido))


# ============================================
# Roteiro Ana/Bruno
# ============================================

def test_roteiro_ana_bruno(client, catalogo, pessoa):  # noqa: F811
    id_ana, ana_h, ana = pessoa('privado', nome='Ana')
    _, bruno_h, bruno = pessoa(nome='Bruno')
    obra = _adicionar(client, ana_h, catalogo['anime'])
    _antes(id_ana, 30)

    assert _seguir(client, bruno_h, ana).get_json() == {'relacao': 'solicitado'}
    assert client.put('/api/notificacoes/marcar-todas-lidas', headers=ana_h).status_code == 200
    assert _pedidos(client, ana_h) == [bruno]
    assert client.get(f'{PERFIS}/{ana}/atividade', headers=bruno_h).status_code == 403
    assert _decidir(client, ana_h, bruno, 'aceitar').status_code == 200

    _mais_um(client, ana_h, obra, 1)

    assert _resumo(_inicio(client, bruno_h)) == [(ana, 'avanco', 0, 1)]  # a adição é de antes do seguimento
    assert _resumo(_perfil(client, bruno_h, ana)) == [(ana, 'avanco', 0, 1)]
    assert _resumo(_inicio(client, ana_h)) == [(ana, 'avanco', 0, 1), (ana, 'adicao', None, 0)]
    [entrada] = _inicio(client, bruno_h)
    assert set(entrada) == CAMPOS
    assert entrada['autor'] == {'arroba': ana, 'nome_exibicao': 'Ana'}
    assert (entrada['proprio'], entrada['so_voce'], entrada['tipo_midia']) == (False, False, 'anime')

    _editar(client, ana_h, obra, privado=True)

    assert _inicio(client, bruno_h) == []
    assert _perfil(client, bruno_h, ana) == []
    minhas = _inicio(client, ana_h)
    assert _resumo(minhas) == [(ana, 'avanco', 0, 1), (ana, 'adicao', None, 0)]
    assert all(e['proprio'] and e['so_voce'] for e in minhas)

    _editar(client, ana_h, obra, privado=False)  # o inverso: reabrir não ressuscita

    assert _inicio(client, bruno_h) == []
    assert _perfil(client, bruno_h, ana) == []
    _mais_um(client, ana_h, obra, 2)  # só o que vem depois de reabrir, numa entrada nova
    assert _resumo(_inicio(client, bruno_h)) == [(ana, 'avanco', 1, 2)]


# ============================================
# Janelas: Perfil público desde a publicação, Início desde o seguimento
# ============================================

def test_publico_perfil_mostra_o_compartilhado_e_o_inicio_so_desde_o_seguimento(client, catalogo, pessoa):  # noqa: F811
    id_ana, ana_h, ana = pessoa('publico')
    _, bruno_h, _ = pessoa()
    _adicionar(client, ana_h, catalogo['anime'])
    _antes(id_ana, 30)
    _seguir(client, bruno_h, ana)

    assert _resumo(_perfil(client, bruno_h, ana)) == [(ana, 'adicao', None, 0)]
    assert _inicio(client, bruno_h) == []


def test_privado_aprovado_ve_so_desde_a_aprovacao_mesmo_entrada_aberta_antes(client, catalogo, pessoa):  # noqa: F811
    id_ana, ana_h, ana = pessoa('privado')
    id_bruno, bruno_h, bruno = pessoa()
    obra = _adicionar(client, ana_h, catalogo['anime'])
    _antes(id_ana, 30)
    _mais_um(client, ana_h, obra, 1)  # entrada aberta antes do seguimento
    _seguir(client, bruno_h, ana)
    _decidir(client, ana_h, bruno, 'aceitar')
    _mais_um(client, ana_h, obra, 2)  # dentro dos 10 min, mas o aceite veio depois da entrada: entrada nova

    assert _resumo(_perfil(client, bruno_h, ana)) == [(ana, 'avanco', 1, 2)]
    assert _resumo(_inicio(client, bruno_h)) == [(ana, 'avanco', 1, 2)]
    assert _resumo(_inicio(client, ana_h))[:2] == [(ana, 'avanco', 1, 2), (ana, 'avanco', 0, 1)]
    assert client.get(f'{PERFIS}/{ana}', headers=bruno_h).get_json()['lista']  # a Lista atual, sim


def test_agrupamento_nao_atravessa_o_aceite_de_quem_segue_o_publico(client, catalogo, pessoa):  # noqa: F811
    id_ana, ana_h, ana = pessoa('publico')
    _, bruno_h, _ = pessoa()
    obra = _adicionar(client, ana_h, catalogo['anime'])
    _antes(id_ana, 30)
    _mais_um(client, ana_h, obra, 1)
    _seguir(client, bruno_h, ana)
    _mais_um(client, ana_h, obra, 2)
    _mais_um(client, ana_h, obra, 3)  # sem aceite no meio: agrupa

    assert _resumo(_inicio(client, bruno_h)) == [(ana, 'avanco', 1, 3)]


def test_relogio_que_volta_nao_esconde_o_avanco_nem_revela_o_anterior(client, catalogo, pessoa):  # noqa: F811
    """O horário do Postgres pode voltar (WSL2, NTP): a janela compara marcos, não `registrado_em`/`aceito_em`."""
    id_ana, ana_h, ana = pessoa('privado')
    id_bruno, bruno_h, bruno = pessoa()
    obra = _adicionar(client, ana_h, catalogo['anime'])
    _antes(id_ana, -120)  # registrada com o relógio adiantado, que voltou antes do aceite
    _seguir(client, bruno_h, ana)
    _decidir(client, ana_h, bruno, 'aceitar')
    _seguimento_antes(id_bruno, id_ana, -60)  # e o aceite também, à frente do avanço que vem
    _mais_um(client, ana_h, obra, 1)

    assert _resumo(_inicio(client, bruno_h)) == [(ana, 'avanco', 0, 1)]
    assert _resumo(_perfil(client, bruno_h, ana)) == [(ana, 'avanco', 0, 1)]


def test_entradas_de_antes_da_migracao_nao_aparecem_sem_seguimento_posterior(client, catalogo, pessoa):  # noqa: F811
    id_ana, ana_h, ana = pessoa('publico')
    _, bruno_h, _ = pessoa()
    _adicionar(client, ana_h, catalogo['anime'])
    banco.executar('UPDATE atividades SET perfil_publico = false, item_compartilhavel = false '
                   'WHERE id_usuario = %s', (id_ana,))

    assert _perfil(client, bruno_h, ana) == []


# ============================================
# Agrupamento atravessando mudança de audiência
# ============================================

def test_agrupamento_nao_atravessa_fechar_e_publicar(client, catalogo, pessoa):  # noqa: F811
    id_ana, ana_h, ana = pessoa('publico')
    _, carla_h, _ = pessoa()  # visita sem seguir
    obra = _adicionar(client, ana_h, catalogo['anime'])
    _antes(id_ana, 30)
    _mais_um(client, ana_h, obra, 1)
    assert _fechar(client, ana_h, []).status_code == 200
    _mais_um(client, ana_h, obra, 2)  # dentro dos 10 min, mas fechado: entrada nova
    assert _publicar(client, ana_h, 0).status_code == 200
    _mais_um(client, ana_h, obra, 3)

    assert _resumo(_inicio(client, ana_h))[:3] == [(ana, 'avanco', 2, 3), (ana, 'avanco', 1, 2),
                                                    (ana, 'avanco', 0, 1)]
    assert _resumo(_perfil(client, carla_h, ana)) == [(ana, 'avanco', 2, 3), (ana, 'avanco', 0, 1),
                                                      (ana, 'adicao', None, 0)]


def test_agrupamento_nao_atravessa_privar_e_reabrir_o_item(client, catalogo, pessoa):  # noqa: F811
    id_ana, ana_h, ana = pessoa('publico')
    _, carla_h, _ = pessoa()
    obra = _adicionar(client, ana_h, catalogo['anime'])
    _antes(id_ana, 30)
    _editar(client, ana_h, obra, privado=True)
    _mais_um(client, ana_h, obra, 1)
    _editar(client, ana_h, obra, privado=False)
    _mais_um(client, ana_h, obra, 2)  # dentro dos 10 min do 1, mas o 1 foi privado: entrada nova

    assert _resumo(_inicio(client, ana_h))[:2] == [(ana, 'avanco', 1, 2), (ana, 'avanco', 0, 1)]
    assert _resumo(_perfil(client, carla_h, ana)) == [(ana, 'avanco', 1, 2)]


def test_reabrir_o_perfil_nao_publica_o_periodo_fechado(client, catalogo, pessoa):  # noqa: F811
    _, ana_h, ana = pessoa('publico')
    _, carla_h, _ = pessoa()
    _fechar(client, ana_h, [])
    _adicionar(client, ana_h, catalogo['anime'])
    _publicar(client, ana_h, 0)

    assert _perfil(client, carla_h, ana) == []


# ============================================
# Matriz de leitores e revogação
# ============================================

def test_matriz_de_leitores_do_perfil(client, catalogo, pessoa):  # noqa: F811
    id_pub, pub_h, pub = pessoa('publico')
    id_priv, priv_h, priv = pessoa('privado')
    _, bruno_h, bruno = pessoa()
    _, pendente_h, _ = pessoa()
    for headers in (pub_h, priv_h):
        _adicionar(client, headers, catalogo['anime'])
    _antes(id_pub, 30)
    _antes(id_priv, 30)
    _seguir(client, bruno_h, priv)
    _decidir(client, priv_h, bruno, 'aceitar')
    _seguir(client, pendente_h, priv)
    for headers, obra in ((pub_h, catalogo['manga']), (priv_h, catalogo['manga'])):
        _adicionar(client, headers, obra, status_consumo='lendo')

    assert len(_perfil(client, pub_h, pub)) == 2  # dono
    assert len(_perfil(client, pendente_h, pub)) == 2  # público: o compartilhado
    assert _resumo(_perfil(client, bruno_h, priv)) == [(priv, 'adicao', None, 0)]  # aprovado: desde a aprovação
    assert client.get(f'{PERFIS}/{priv}/atividade', headers=pendente_h).status_code == 403
    assert client.get(f'{PERFIS}/{pub}/atividade').status_code == 401

    assert _remover(client, priv_h, bruno).status_code == 200
    assert client.get(f'{PERFIS}/{priv}/atividade', headers=bruno_h).status_code == 403
    assert _bloquear(client, pub_h, bruno).status_code == 200
    assert client.get(f'{PERFIS}/{pub}/atividade', headers=bruno_h).status_code == 404
    assert client.get(f'{PERFIS}/{bruno}/atividade', headers=pub_h).status_code == 404
    _desbloquear(client, pub_h, bruno)
    assert len(_perfil(client, bruno_h, pub)) == 2

    banco.executar('UPDATE usuarios SET ativo = false WHERE id_usuario = %s', (id_pub,))
    assert client.get(f'{PERFIS}/{pub}/atividade', headers=bruno_h).status_code == 404


def test_inicio_mostra_a_propria_sem_seguidos_e_sem_identidade(client, catalogo, pessoa):  # noqa: F811
    _, eu_h, _ = pessoa(identidade=False)
    _adicionar(client, eu_h, catalogo['anime'])

    [entrada] = _inicio(client, eu_h)
    assert (entrada['autor'], entrada['proprio'], entrada['so_voce']) == (None, True, False)


def test_ocultar_deixar_de_seguir_e_bloquear_valem_nas_leituras_seguintes(client, catalogo, pessoa):  # noqa: F811
    id_ana, ana_h, ana = pessoa('publico')
    _, bruno_h, bruno = pessoa()
    _seguir(client, bruno_h, ana)
    obra = _adicionar(client, ana_h, catalogo['anime'])
    [entrada] = _inicio(client, bruno_h)

    assert client.put(f"/api/atividade/{entrada['id_atividade']}", headers=ana_h,
                      json={'oculta': True}).status_code == 200
    assert _inicio(client, bruno_h) == [] and _perfil(client, bruno_h, ana) == []
    [minha] = _inicio(client, ana_h)
    assert minha['so_voce'] is True

    client.put(f"/api/atividade/{entrada['id_atividade']}", headers=ana_h, json={'oculta': False})
    assert len(_inicio(client, bruno_h)) == 1
    assert _deixar(client, bruno_h, ana).status_code == 200
    assert _inicio(client, bruno_h) == []
    assert len(_perfil(client, bruno_h, ana)) == 1  # o público continua no Perfil
    _seguir(client, bruno_h, ana)
    assert _inicio(client, bruno_h) == []  # seguir de novo não importa o passado

    assert _bloquear(client, bruno_h, ana).status_code == 200
    assert _inicio(client, bruno_h) == []
    assert client.delete(f'/api/lista/{obra}', headers=ana_h).status_code == 200
    assert _inicio(client, ana_h) == []


def test_pagina_2_reavalia_depois_da_revogacao(client, catalogo, pessoa, pg):  # noqa: F811
    id_ana, ana_h, ana = pessoa('privado')
    id_bruno, bruno_h, bruno = pessoa()
    _seguir(client, bruno_h, ana)
    _decidir(client, ana_h, bruno, 'aceitar')
    _seguimento_antes(id_bruno, id_ana, 60)
    obra = _adicionar(client, ana_h, catalogo['anime'])
    banco.executar(
        """
        INSERT INTO atividades (id_usuario, id_lista, tipo, status_consumo, progresso_de, progresso_para,
                                perfil_publico, item_compartilhavel, registrado_em)
        SELECT %s, %s, 'avanco', 'assistindo', n, n + 1, false, true, now() - make_interval(mins => n)
        FROM generate_series(1, 25) n
        """,
        (id_ana, obra),
    )
    primeira = _pagina(client, bruno_h, TODOS)
    assert len(primeira['itens']) == 20 and primeira['proximo']
    assert len(_pagina(client, bruno_h, f'{PERFIS}/{ana}/atividade')['itens']) == 20

    assert _remover(client, ana_h, bruno).status_code == 200

    assert _pagina(client, bruno_h, TODOS, cursor=primeira['proximo']) == {'itens': [], 'proximo': None}
    assert client.get(f'{PERFIS}/{ana}/atividade', headers=bruno_h,
                      query_string={'cursor': primeira['proximo']}).status_code == 403
    assert len(_pagina(client, ana_h, TODOS, cursor=primeira['proximo'])['itens']) == 6


def test_cursor_malformado_e_social_desligado(client, pessoa, monkeypatch):
    _, ana_h, ana = pessoa('publico')
    assert client.get(TODOS, headers=ana_h, query_string={'cursor': 'x|y'}).status_code == 400
    assert client.get(f'{PERFIS}/{ana}/atividade', headers=ana_h, query_string={'cursor': 'x'}).status_code == 400
    assert client.get(TODOS).status_code == 401
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', False)
    assert client.get(TODOS, headers=ana_h).status_code == 404
    assert client.get(f'{PERFIS}/{ana}/atividade', headers=ana_h).status_code == 404
