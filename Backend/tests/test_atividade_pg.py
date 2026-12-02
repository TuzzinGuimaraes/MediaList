"""Histórico próprio de Atividade pela rota da Lista, com o PostgreSQL real (perfil-social, ticket 02).

Editor e +1 são as rotas da Lista de verdade; o histórico é lido por `GET /api/atividade`.
Usa TEST_DATABASE_URL; sem ela, pula.
"""
from dataclasses import replace

import pytest

import banco
import config

from .test_contrato_rotas_pg import catalogo, entrar, prefixo  # noqa: F401 (fixtures)
from .test_repositorios_pg import TEST_DATABASE_URL, _usuario  # noqa: F401 (fixture `pg` no conftest)

pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason='TEST_DATABASE_URL ausente: sem PostgreSQL')


@pytest.fixture(autouse=True)
def social(monkeypatch):
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', True)


@pytest.fixture
def eu(pg, entrar):  # noqa: F811
    usuario = _usuario(pg)
    return usuario, entrar(usuario)


def _adicionar(client, cabecalho, id_midia, **campos):
    resposta = client.post('/api/lista', headers=cabecalho, json={
        'id_midia': id_midia, 'status_consumo': 'assistindo', **campos,
    })
    assert resposta.status_code == 201, resposta.get_json()
    return resposta.get_json()['id_lista']


def _editar(client, cabecalho, id_lista, **campos):
    resposta = client.put(f'/api/lista/{id_lista}', headers=cabecalho, json=campos)
    assert resposta.status_code == 200, resposta.get_json()


def _mais_um(client, cabecalho, id_lista, progresso):
    resposta = client.put(f'/api/lista/{id_lista}/progresso', headers=cabecalho, json={'progresso_atual': progresso})
    assert resposta.status_code == 200, resposta.get_json()


def _historico(client, cabecalho, **consulta):
    resposta = client.get('/api/atividade', headers=cabecalho, query_string={'escopo': 'eu', **consulta})
    assert resposta.status_code == 200, resposta.get_json()
    return resposta.get_json()


def _resumo(client, cabecalho):
    """(tipo, rótulo, de, para) de cada entrada, da mais recente para a mais antiga."""
    return [(e['tipo'], e['status_consumo'], e['progresso_de'], e['progresso_para'])
            for e in _historico(client, cabecalho)['itens']]


def test_adicionar_registra_uma_adicao_com_a_obra(client, catalogo, eu):  # noqa: F811
    _, cabecalho = eu

    _adicionar(client, cabecalho, catalogo['anime'], progresso_atual=3)

    [entrada] = _historico(client, cabecalho)['itens']
    assert (entrada['tipo'], entrada['status_consumo'], entrada['progresso_de'], entrada['progresso_para']) == (
        'adicao', 'assistindo', None, 3)
    assert (entrada['id_midia'], entrada['tipo_midia'], entrada['oculta']) == (catalogo['anime'], 'anime', False)
    assert entrada['titulo'] and entrada['registrado_em'] and entrada['atualizado_em']



def _voltar_relogio(id_lista, minutos):
    """As entradas do Item como se tivessem sido registradas `minutos` antes."""
    banco.executar(
        "UPDATE atividades SET registrado_em = registrado_em - make_interval(mins => %s) WHERE id_lista = %s",
        (minutos, id_lista),
    )


def test_adicionar_ja_concluido_e_uma_adicao_so(client, catalogo, eu):  # noqa: F811
    _, cabecalho = eu

    _adicionar(client, cabecalho, catalogo['anime'], status_consumo='completo')

    assert _resumo(client, cabecalho) == [('adicao', 'completo', None, 12)]


def test_estado_registra_e_nota_datas_favorito_comentario_privado_nao(client, catalogo, eu):  # noqa: F811
    _, cabecalho = eu
    id_lista = _adicionar(client, cabecalho, catalogo['anime'])

    _editar(client, cabecalho, id_lista, nota_usuario=8, data_inicio='2026-01-02', favorito=True,
            comentario='bom', privado=True)
    _editar(client, cabecalho, id_lista, status_consumo='pausado')
    _editar(client, cabecalho, id_lista, status_consumo='pausado', nota_usuario=9)

    assert _resumo(client, cabecalho) == [('estado', 'pausado', None, None), ('adicao', 'assistindo', None, 0)]


def test_mais_um_agrupa_e_o_ultimo_episodio_e_uma_conclusao(client, catalogo, eu):  # noqa: F811
    _, cabecalho = eu
    id_lista = _adicionar(client, cabecalho, catalogo['anime'], progresso_atual=3)

    for progresso in (4, 5, 6):
        _mais_um(client, cabecalho, id_lista, progresso)
    _mais_um(client, cabecalho, id_lista, 6)  # repetição: o Item já está no 6
    _editar(client, cabecalho, id_lista, progresso_atual=12)

    assert _resumo(client, cabecalho) == [
        ('conclusao', 'completo', 6, 12), ('avanco', 'assistindo', 3, 6), ('adicao', 'assistindo', None, 3),
    ]


def test_avanco_fora_da_janela_ou_depois_de_outra_atividade_abre_outra_entrada(client, catalogo, eu):  # noqa: F811
    _, cabecalho = eu
    anime = _adicionar(client, cabecalho, catalogo['anime'])
    manga = _adicionar(client, cabecalho, catalogo['manga'], status_consumo='lendo')

    _mais_um(client, cabecalho, anime, 1)
    _voltar_relogio(anime, 11)
    _mais_um(client, cabecalho, anime, 2)  # 11 min depois do primeiro avanço do grupo
    _mais_um(client, cabecalho, manga, 1)  # outra atividade do autor encerra o grupo
    _mais_um(client, cabecalho, anime, 3)

    assert _resumo(client, cabecalho) == [
        ('avanco', 'assistindo', 2, 3), ('avanco', 'lendo', 0, 1), ('avanco', 'assistindo', 1, 2),
        ('adicao', 'lendo', None, 0), ('avanco', 'assistindo', 0, 1), ('adicao', 'assistindo', None, 0),
    ]


def test_janela_conta_do_primeiro_avanco_do_grupo(client, catalogo, eu):  # noqa: F811
    _, cabecalho = eu
    anime = _adicionar(client, cabecalho, catalogo['anime'])
    _mais_um(client, cabecalho, anime, 1)
    _voltar_relogio(anime, 9)
    _mais_um(client, cabecalho, anime, 2)  # 9 min: agrupa
    _voltar_relogio(anime, 2)
    _mais_um(client, cabecalho, anime, 3)  # 11 min do primeiro, 2 do último: abre outra

    assert _resumo(client, cabecalho)[:2] == [('avanco', 'assistindo', 2, 3), ('avanco', 'assistindo', 0, 2)]


def test_entrada_oculta_fica_para_o_dono_e_nao_e_reaberta(client, catalogo, eu):  # noqa: F811
    _, cabecalho = eu
    anime = _adicionar(client, cabecalho, catalogo['anime'])
    _mais_um(client, cabecalho, anime, 1)
    [avanco, _] = _historico(client, cabecalho)['itens']

    resposta = client.put(f"/api/atividade/{avanco['id_atividade']}", headers=cabecalho, json={'oculta': True})
    assert resposta.status_code == 200
    _mais_um(client, cabecalho, anime, 2)

    itens = _historico(client, cabecalho)['itens']
    assert [(e['progresso_de'], e['progresso_para'], e['oculta']) for e in itens] == [
        (1, 2, False), (0, 1, True), (None, 0, False),
    ]
    resposta = client.put(f"/api/atividade/{avanco['id_atividade']}", headers=cabecalho, json={'oculta': False})
    assert resposta.status_code == 200
    assert not _historico(client, cabecalho)['itens'][1]['oculta']


def test_correcao_para_baixo_ajusta_ou_tira_o_avanco_sem_registrar_regressao(client, catalogo, eu):  # noqa: F811
    _, cabecalho = eu
    anime = _adicionar(client, cabecalho, catalogo['anime'], progresso_atual=5)
    _mais_um(client, cabecalho, anime, 7)

    _mais_um(client, cabecalho, anime, 6)
    assert _resumo(client, cabecalho) == [('avanco', 'assistindo', 5, 6), ('adicao', 'assistindo', None, 5)]

    _mais_um(client, cabecalho, anime, 5)
    assert _resumo(client, cabecalho) == [('adicao', 'assistindo', None, 5)]

    _mais_um(client, cabecalho, anime, 3)  # abaixo do Progresso da adição: ela desce junto
    assert _resumo(client, cabecalho) == [('adicao', 'assistindo', None, 3)]


def test_correcao_alcanca_varias_entradas_da_passagem(client, catalogo, eu):  # noqa: F811
    _, cabecalho = eu
    anime = _adicionar(client, cabecalho, catalogo['anime'])
    _mais_um(client, cabecalho, anime, 4)
    _voltar_relogio(anime, 20)
    _mais_um(client, cabecalho, anime, 8)

    _mais_um(client, cabecalho, anime, 6)
    assert _resumo(client, cabecalho)[:2] == [('avanco', 'assistindo', 4, 6), ('avanco', 'assistindo', 0, 4)]

    _mais_um(client, cabecalho, anime, 3)
    assert _resumo(client, cabecalho) == [('avanco', 'assistindo', 0, 3), ('adicao', 'assistindo', None, 0)]


def test_desfazer_a_conclusao_no_mesmo_dia_tira_a_conclusao(client, catalogo, eu):  # noqa: F811
    _, cabecalho = eu
    anime = _adicionar(client, cabecalho, catalogo['anime'], progresso_atual=10)
    _mais_um(client, cabecalho, anime, 11)
    _mais_um(client, cabecalho, anime, 12)

    _mais_um(client, cabecalho, anime, 11)  # toque errado no último episódio

    assert _resumo(client, cabecalho) == [('avanco', 'assistindo', 10, 11), ('adicao', 'assistindo', None, 10)]


def test_nova_passagem_nao_altera_a_anterior(client, catalogo, eu):  # noqa: F811
    _, cabecalho = eu
    anime = _adicionar(client, cabecalho, catalogo['anime'], progresso_atual=11)
    _mais_um(client, cabecalho, anime, 12)
    # A conclusão foi em outro dia: voltar ao começo é uma nova passagem (Recontagem).
    banco.executar("UPDATE lista_usuarios SET data_conclusao = '2020-01-01' WHERE id_lista = %s", (anime,))
    _voltar_relogio(anime, 60 * 24)

    _mais_um(client, cabecalho, anime, 1)
    _mais_um(client, cabecalho, anime, 3)
    _mais_um(client, cabecalho, anime, 2)

    assert _resumo(client, cabecalho) == [
        ('avanco', 'assistindo', 1, 2), ('estado', 'assistindo', None, None),
        ('conclusao', 'completo', 11, 12), ('adicao', 'assistindo', None, 11),
    ]


def test_jogo_registra_adicao_e_estado_sem_progresso(client, catalogo, eu):  # noqa: F811
    _, cabecalho = eu
    jogo = _adicionar(client, cabecalho, catalogo['jogo'], status_consumo='jogando')

    _editar(client, cabecalho, jogo, progresso_atual=30)
    _editar(client, cabecalho, jogo, status_consumo='zerado')

    assert _resumo(client, cabecalho) == [('estado', 'zerado', None, None), ('adicao', 'jogando', None, None)]


def test_paginas_de_20_em_ordem_deterministica_inclusive_empates(client, eu, pg):  # noqa: F811
    from .test_repositorios_pg import _midia
    _, cabecalho = eu
    for _ in range(25):
        _adicionar(client, cabecalho, _midia(pg, 'anime', numero_episodios=3))
    # Metade com o mesmo instante: o id desempata.
    banco.executar(
        "UPDATE atividades SET registrado_em = '2026-11-30 12:00+00' WHERE id_usuario = %s "
        "AND id_atividade IN (SELECT id_atividade FROM atividades WHERE id_usuario = %s "
        "ORDER BY id_atividade LIMIT 12)", (eu[0], eu[0]),
    )

    primeira = _historico(client, cabecalho)
    segunda = _historico(client, cabecalho, cursor=primeira['proximo'])

    assert (len(primeira['itens']), len(segunda['itens']), segunda['proximo']) == (20, 5, None)
    ids = [e['id_atividade'] for e in primeira['itens'] + segunda['itens']]
    esperado = banco.consultar(
        'SELECT id_atividade FROM atividades WHERE id_usuario = %s ORDER BY registrado_em DESC, id_atividade DESC',
        (eu[0],),
    )
    assert ids == [linha['id_atividade'] for linha in esperado]


def test_cursor_malformado_e_400(client, eu):
    _, cabecalho = eu
    resposta = client.get('/api/atividade', headers=cabecalho, query_string={'escopo': 'eu', 'cursor': 'x|y'})
    assert resposta.status_code == 400


def test_so_o_autor_le_e_oculta(client, catalogo, eu, pg, entrar):  # noqa: F811
    _, cabecalho = eu
    _adicionar(client, cabecalho, catalogo['anime'])
    [minha] = _historico(client, cabecalho)['itens']
    outro = entrar(_usuario(pg))

    assert _historico(client, outro)['itens'] == []
    resposta = client.put(f"/api/atividade/{minha['id_atividade']}", headers=outro, json={'oculta': True})
    assert resposta.status_code == 404
    assert client.put('/api/atividade/nao-e-uuid', headers=outro, json={'oculta': True}).status_code == 404
    assert client.get('/api/atividade?escopo=eu').status_code == 401
    assert client.put(f"/api/atividade/{minha['id_atividade']}", json={'oculta': True}).status_code == 401
    assert not _historico(client, cabecalho)['itens'][0]['oculta']


def test_privar_preserva_e_excluir_remove_e_readicionar_recomeca(client, catalogo, eu):  # noqa: F811
    _, cabecalho = eu
    anime = _adicionar(client, cabecalho, catalogo['anime'])
    _mais_um(client, cabecalho, anime, 1)
    _editar(client, cabecalho, anime, privado=True)
    assert len(_historico(client, cabecalho)['itens']) == 2

    assert client.delete(f'/api/lista/{anime}', headers=cabecalho).status_code == 200
    assert _historico(client, cabecalho)['itens'] == []

    _adicionar(client, cabecalho, catalogo['anime'], progresso_atual=1)
    assert _resumo(client, cabecalho) == [('adicao', 'assistindo', None, 1)]


def test_edicao_recusada_nao_registra(client, catalogo, eu):  # noqa: F811
    _, cabecalho = eu
    anime = _adicionar(client, cabecalho, catalogo['anime'])

    resposta = client.put(f'/api/lista/{anime}', headers=cabecalho, json={'progresso_atual': 99})

    assert resposta.status_code == 400
    assert _resumo(client, cabecalho) == [('adicao', 'assistindo', None, 0)]


def test_falha_do_registro_nao_impede_salvar(client, catalogo, eu, monkeypatch, caplog):  # noqa: F811
    from repositories.atividades import Atividades
    _, cabecalho = eu
    anime = _adicionar(client, cabecalho, catalogo['anime'])

    def quebrar(self, *_):
        # Erro do PostgreSQL de verdade (NOT NULL): sem o savepoint, abortaria a transação da Lista.
        self._db.executar('INSERT INTO atividades (tipo) VALUES (%s)', ('adicao',))

    with monkeypatch.context() as m:
        m.setattr(Atividades, 'registrar', quebrar)
        _mais_um(client, cabecalho, anime, 2)

    assert 'Atividade não registrada' in caplog.text
    assert banco.consultar_um('SELECT progresso_atual FROM lista_usuarios WHERE id_lista = %s',
                              (anime,))['progresso_atual'] == 2
    assert _resumo(client, cabecalho) == [('adicao', 'assistindo', None, 0)]


def test_rollback_da_lista_nao_deixa_entrada(catalogo, eu):  # noqa: F811
    from dominio.atividade import Atividade
    from dominio.lista_pessoal import ListaPessoal
    from repositories.atividades import Atividades
    from repositories.catalogo import Catalogo
    from repositories.itens_lista import ItensLista
    id_usuario, _ = eu

    with pytest.raises(RuntimeError), banco.transacao() as t:
        lista = ListaPessoal(ItensLista(t), Catalogo(), atividade=Atividade(Atividades(t)))
        assert lista.adicionar(id_usuario, {'id_midia': catalogo['anime'], 'status_consumo': 'assistindo'}).bem_sucedido
        raise RuntimeError('a escrita da Lista falhou depois do registro')

    assert banco.consultar('SELECT 1 FROM atividades WHERE id_usuario = %s', (id_usuario,)) == []
    assert banco.consultar('SELECT 1 FROM lista_usuarios WHERE id_usuario = %s', (id_usuario,)) == []


def _concorrentes(app, cabecalho, anime, progressos, monkeypatch):
    """Confirma os progressos ao mesmo tempo, com a gravação lenta para alargar a corrida."""
    import threading
    import time

    from repositories.itens_lista import ItensLista
    gravar = ItensLista.atualizar_campos

    def devagar(self, *args):
        time.sleep(0.2)
        return gravar(self, *args)

    monkeypatch.setattr(ItensLista, 'atualizar_campos', devagar)
    barreira = threading.Barrier(len(progressos))
    codigos = []

    def confirmar(progresso):
        barreira.wait()
        codigos.append(app.test_client().put(
            f'/api/lista/{anime}/progresso', headers=cabecalho, json={'progresso_atual': progresso}).status_code)

    threads = [threading.Thread(target=confirmar, args=(p,)) for p in progressos]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert codigos == [200] * len(progressos)


def test_confirmacao_repetida_em_paralelo_nao_duplica(app, catalogo, eu, monkeypatch):  # noqa: F811
    """Toque duplo no último episódio: as confirmações serializam pelo Item, e só a primeira conclui."""
    _, cabecalho = eu
    anime = _adicionar(app.test_client(), cabecalho, catalogo['anime'], progresso_atual=11)

    _concorrentes(app, cabecalho, anime, [12, 12, 12], monkeypatch)

    assert _resumo(app.test_client(), cabecalho) == [
        ('conclusao', 'completo', 11, 12), ('adicao', 'assistindo', None, 11)]


def test_confirmacoes_concorrentes_seguem_a_ordem_em_que_o_item_confirmou(app, catalogo, eu, monkeypatch):  # noqa: F811
    _, cabecalho = eu
    anime = _adicionar(app.test_client(), cabecalho, catalogo['anime'], progresso_atual=3)

    _concorrentes(app, cabecalho, anime, [5, 4, 6], monkeypatch)

    final = banco.consultar_um('SELECT progresso_atual FROM lista_usuarios WHERE id_lista = %s', (anime,))
    # Em qualquer ordem, um avanço só, de 3 até onde o Item terminou.
    assert _resumo(app.test_client(), cabecalho) == [
        ('avanco', 'assistindo', 3, final['progresso_atual']), ('adicao', 'assistindo', None, 3)]


def test_obras_diferentes_ao_mesmo_tempo_nao_agrupam_por_cima_da_outra(app, catalogo, eu, monkeypatch):  # noqa: F811
    """O +1 do mangá grava e demora a confirmar; o do anime chega no meio. Sem trava por autor, o anime
    não veria a entrada do mangá e esticaria o grupo aberto por cima dela."""
    import threading
    import time

    from repositories.atividades import Atividades

    _, cabecalho = eu
    cliente = app.test_client()
    manga = _adicionar(cliente, cabecalho, catalogo['manga'], status_consumo='lendo', progresso_atual=1)
    anime = _adicionar(cliente, cabecalho, catalogo['anime'], progresso_atual=3)
    _mais_um(cliente, cabecalho, anime, 4)

    registrar = Atividades.registrar

    def confirma_devagar(self, id_usuario, id_lista, entrada):
        registrar(self, id_usuario, id_lista, entrada)
        if id_lista == manga:
            time.sleep(0.5)

    monkeypatch.setattr(Atividades, 'registrar', confirma_devagar)

    def mais_um(id_lista, progresso, atraso):
        time.sleep(atraso)
        _mais_um(app.test_client(), cabecalho, id_lista, progresso)

    threads = [threading.Thread(target=mais_um, args=(manga, 2, 0)),
               threading.Thread(target=mais_um, args=(anime, 5, 0.2))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert _resumo(cliente, cabecalho) == [
        ('avanco', 'assistindo', 4, 5), ('avanco', 'lendo', 1, 2), ('avanco', 'assistindo', 3, 4),
        ('adicao', 'assistindo', None, 3), ('adicao', 'lendo', None, 1)]


def test_integracoes_nao_registram(catalogo, eu):  # noqa: F811
    """AniList/MAL/Steam gravam pela mesma `ListaPessoal`, sem `atividade`: nada é registrado."""
    from integracoes import servico
    from integracoes.plataforma import ItemDeOrigem
    id_usuario, _ = eu
    item = ItemDeOrigem(origem_id='1', tipo='anime', titulo='X', link=None, status='em_progresso', progresso=5)

    servico.aplicar_casados(id_usuario, [(item, {'id_midia': catalogo['anime'], 'tipo': 'anime', 'total': 12})])
    servico.aplicar_casados(id_usuario, [(replace(item, progresso=12), {
        'id_midia': catalogo['anime'], 'tipo': 'anime', 'total': 12})])

    [gravado] = banco.consultar('SELECT progresso_atual FROM lista_usuarios WHERE id_usuario = %s', (id_usuario,))
    assert gravado['progresso_atual'] == 12
    assert banco.consultar('SELECT 1 FROM atividades WHERE id_usuario = %s', (id_usuario,)) == []


def test_social_desligado_nao_registra_e_esconde_a_rota(client, catalogo, eu, monkeypatch):  # noqa: F811
    _, cabecalho = eu
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', False)
    anime = _adicionar(client, cabecalho, catalogo['anime'])
    _mais_um(client, cabecalho, anime, 2)

    assert client.get('/api/atividade?escopo=eu', headers=cabecalho).status_code == 404
    assert client.get('/api/usuario/perfil', headers=cabecalho).get_json()['perfil']['social_ativo'] is False
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', True)
    assert _historico(client, cabecalho)['itens'] == []
    assert client.get('/api/usuario/perfil', headers=cabecalho).get_json()['perfil']['social_ativo'] is True
