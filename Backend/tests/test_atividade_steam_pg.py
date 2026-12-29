"""Atividade Steam autorizada contra o PostgreSQL migrado, com a Steam falsa (spec `perfil-social`, ticket 06).

Consentir/desligar por `PUT /api/social/atividade-steam`; as leituras pelo "Sincronizar agora"
(`POST /api/integracoes/steam/sincronizar`) e pelo caminho do job diário (`sincronizacao_steam.sincronizar` sem
orçamento). Confere o JSON de `GET /api/atividade?escopo=eu`, do Início e do Perfil com atores distintos.
Sem TEST_DATABASE_URL, pula.
"""
import threading
import time

import pytest

import banco
import config
from integracoes import repositorio, sincronizacao_steam
from integracoes.plataforma import Conta
from repositories.atividades import Atividades

from . import test_social_seguimentos_pg as seguimentos
from .fontes_falsas import STEAMID, jogo_steam
from .test_atividade_social_pg import _inicio, _perfil, _resumo
from .test_integracoes_steam_pg import HORA, _no_catalogo
from .test_repositorios_pg import TEST_DATABASE_URL
from .test_social_privacidade_pg import _bloquear, _fechar
from .test_social_seguimentos_pg import _seguir

pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason='TEST_DATABASE_URL ausente: sem PostgreSQL')

pessoa = seguimentos.pessoa
CONSENTIMENTO = '/api/social/atividade-steam'
OUTRA_CONTA = '76561190000000002'


@pytest.fixture(autouse=True)
def social_ativo(monkeypatch):
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', True)


@pytest.fixture
def jogador(pessoa, jogo, fontes):
    """`jogador(nome)`: (id, headers, arroba, ler) de alguém Público com a Steam conectada e um jogo casado no
    Catálogo; `ler(horas)` troca a resposta da Steam falsa para o jogo com essas horas."""
    appid, slug, titulo = jogo('Hades')
    _no_catalogo(appid, slug, titulo)

    def novo(nome='Ana', steamid=STEAMID):
        id_usuario, headers, arroba = pessoa(nome=nome)
        repositorio.gravar_conta(id_usuario, 'steam', Conta(steamid, nome))
        return id_usuario, headers, arroba

    def ler(horas):
        fontes([jogo_steam(appid, titulo, horas * 60, HORA)])

    novo.ler, novo.titulo = ler, titulo
    return novo


def _sincronizar(client, headers):
    resposta = client.post('/api/integracoes/steam/sincronizar', headers=headers)
    assert resposta.status_code == 200, resposta.get_json()


def _consentir(client, headers, ativa=True):
    return client.put(CONSENTIMENTO, headers=headers, json={'ativa': ativa})


def _minhas_horas(client, headers):
    resposta = client.get('/api/atividade', headers=headers, query_string={'escopo': 'eu'})
    assert resposta.status_code == 200, resposta.get_json()
    corpo = resposta.get_json()
    return [(e['progresso_de'], e['progresso_para']) for e in corpo['itens'] if e['tipo'] == 'horas']


# ============================================
# Consentimento, referência e delta
# ============================================

def test_desligado_por_padrao_e_sem_entrada(client, jogador):
    _, ana_h, _ = jogador()

    assert client.get(CONSENTIMENTO, headers=ana_h).get_json() == {'ativa': False}
    for horas in (40, 43):
        jogador.ler(horas)
        _sincronizar(client, ana_h)

    assert _minhas_horas(client, ana_h) == []


def test_primeira_leitura_e_referencia_e_depois_so_o_delta_que_sobe(client, jogador):
    _, ana_h, _ = jogador()
    assert _consentir(client, ana_h).get_json() == {'ativa': True}

    for horas in (40, 43, 43, 41, 42, 45):
        jogador.ler(horas)
        _sincronizar(client, ana_h)

    assert _minhas_horas(client, ana_h) == [(43, 45), (40, 43)]  # repetição e queda não registram nem rebaixam



def test_caminho_do_job_e_o_mesmo_e_nao_duplica_a_leitura_do_manual(client, jogador):
    id_ana, ana_h, _ = jogador()
    _consentir(client, ana_h)
    jogador.ler(40)
    sincronizacao_steam.sincronizar(id_ana, orcamento=None)  # job diário: referência
    jogador.ler(43)

    _sincronizar(client, ana_h)
    sincronizacao_steam.sincronizar(id_ana, orcamento=None)  # o job lê o mesmo 43 depois do manual

    assert _minhas_horas(client, ana_h) == [(40, 43)]


def test_job_e_manual_simultaneos_com_a_mesma_leitura_registram_uma_vez(client, jogador):
    id_ana, ana_h, _ = jogador()
    _consentir(client, ana_h)
    jogador.ler(40)
    _sincronizar(client, ana_h)
    jogador.ler(43)

    erros = []

    def rodar(orcamento):
        try:
            sincronizacao_steam.sincronizar(id_ana, orcamento=orcamento)
        except Exception as erro:  # noqa: BLE001 (o teste confere abaixo)
            erros.append(erro)

    # A referência fica travada enquanto as duas sincronizações chegam nela; soltou, elas serializam.
    with banco.transacao() as trava:
        trava.consultar('SELECT 1 FROM atividade_steam_referencias WHERE id_usuario = %s FOR UPDATE', (id_ana,))
        fios = [threading.Thread(target=rodar, args=(o,)) for o in (None, sincronizacao_steam.ORCAMENTO_SEGUNDOS)]
        for fio in fios:
            fio.start()
        time.sleep(1)
    for fio in fios:
        fio.join(timeout=30)

    assert erros == []
    assert _minhas_horas(client, ana_h) == [(40, 43)]


def test_texto_da_entrada_nao_mostra_conta_steam_e_tem_carimbos_do_05(client, jogador):
    _, ana_h, ana = jogador(nome='Ana')
    _, bruno_h, _ = jogador(nome='Bruno', steamid=OUTRA_CONTA)
    _seguir(client, bruno_h, ana)
    _consentir(client, ana_h)
    for horas in (40, 43):
        jogador.ler(horas)
        _sincronizar(client, ana_h)

    [entrada] = _inicio(client, bruno_h)
    assert (entrada['tipo'], entrada['progresso_de'], entrada['progresso_para']) == ('horas', 40, 43)
    assert entrada['titulo'] == jogador.titulo and entrada['tipo_midia'] == 'jogo'
    assert STEAMID not in str(entrada) and 'Fulano' not in str(entrada)
    assert _resumo(_perfil(client, bruno_h, ana)) == [(ana, 'horas', 40, 43)]
    [minha] = _inicio(client, ana_h)
    assert (minha['proprio'], minha['so_voce']) == (True, False)


# ============================================
# Dois usuários, desligar e religar, trocar de conta
# ============================================

def test_dois_usuarios_cada_um_com_a_propria_referencia(client, jogador):
    id_ana, ana_h, ana = jogador(nome='Ana')
    id_bruno, bruno_h, bruno = jogador(nome='Bruno', steamid=OUTRA_CONTA)
    _seguir(client, bruno_h, ana)
    _seguir(client, ana_h, bruno)
    _consentir(client, ana_h)
    _consentir(client, bruno_h)

    jogador.ler(40)
    _sincronizar(client, ana_h)
    jogador.ler(10)
    _sincronizar(client, bruno_h)
    jogador.ler(43)
    _sincronizar(client, ana_h)
    jogador.ler(12)
    _sincronizar(client, bruno_h)

    assert _resumo(_inicio(client, bruno_h)) == [(bruno, 'horas', 10, 12), (ana, 'horas', 40, 43)]
    assert _resumo(_inicio(client, ana_h)) == [(bruno, 'horas', 10, 12), (ana, 'horas', 40, 43)]


def test_desligar_esconde_as_antigas_dos_outros_e_religar_recomeca_a_referencia(client, jogador):
    _, ana_h, ana = jogador(nome='Ana')
    _, bruno_h, _ = jogador(nome='Bruno', steamid=OUTRA_CONTA)
    _seguir(client, bruno_h, ana)
    _consentir(client, ana_h)
    for horas in (40, 43):
        jogador.ler(horas)
        _sincronizar(client, ana_h)

    assert _consentir(client, ana_h, ativa=False).get_json() == {'ativa': False}
    jogador.ler(50)
    _sincronizar(client, ana_h)  # desligado: nada

    assert _inicio(client, bruno_h) == [] and _perfil(client, bruno_h, ana) == []
    [minha] = _inicio(client, ana_h)
    assert (minha['progresso_de'], minha['progresso_para'], minha['so_voce']) == (40, 43, True)
    assert _minhas_horas(client, ana_h) == [(40, 43)]  # a Lista e o histórico do dono ficam

    _consentir(client, ana_h)
    _sincronizar(client, ana_h)  # 50: referência nova, sem 43→50
    jogador.ler(52)
    _sincronizar(client, ana_h)

    assert _resumo(_inicio(client, bruno_h)) == [(ana, 'horas', 50, 52)]  # a de antes não volta
    assert _minhas_horas(client, ana_h) == [(50, 52), (40, 43)]


def test_trocar_de_conta_exige_consentimento_novo_e_nunca_subtrai_entre_contas(client, jogador):
    id_ana, ana_h, ana = jogador(nome='Ana')
    _, bruno_h, _ = jogador(nome='Bruno', steamid=OUTRA_CONTA)
    _seguir(client, bruno_h, ana)
    _consentir(client, ana_h)
    for horas in (40, 43):
        jogador.ler(horas)
        _sincronizar(client, ana_h)

    repositorio.gravar_conta(id_ana, 'steam', Conta(OUTRA_CONTA, 'Outra'))

    assert client.get(CONSENTIMENTO, headers=ana_h).get_json() == {'ativa': False}
    assert _inicio(client, bruno_h) == []  # antes mesmo de sincronizar
    jogador.ler(5)
    _sincronizar(client, ana_h)  # a outra conta tem 5 h: nada de 43→5 nem de referência
    jogador.ler(8)
    _sincronizar(client, ana_h)
    assert _minhas_horas(client, ana_h) == [(40, 43)]

    _consentir(client, ana_h)
    _sincronizar(client, ana_h)  # 8: referência da conta nova
    jogador.ler(9)
    _sincronizar(client, ana_h)

    assert _resumo(_inicio(client, bruno_h)) == [(ana, 'horas', 8, 9)]


def test_reconectar_a_conta_antiga_sem_sincronizar_nao_ressuscita_o_consentimento(client, jogador):
    """A→B→A sem sincronização no meio: trocar a conta já apaga o consentimento e as referências."""
    id_ana, ana_h, ana = jogador(nome='Ana')
    _, bruno_h, _ = jogador(nome='Bruno', steamid=OUTRA_CONTA)
    _seguir(client, bruno_h, ana)
    _consentir(client, ana_h)
    for horas in (40, 43):
        jogador.ler(horas)
        _sincronizar(client, ana_h)

    repositorio.gravar_conta(id_ana, 'steam', Conta(OUTRA_CONTA, 'Outra'))
    repositorio.gravar_conta(id_ana, 'steam', Conta(STEAMID, 'Ana'))

    assert client.get(CONSENTIMENTO, headers=ana_h).get_json() == {'ativa': False}
    assert banco.consultar('SELECT 1 FROM atividade_steam_referencias WHERE id_usuario = %s', (id_ana,)) == []
    assert _inicio(client, bruno_h) == []  # a entrada antiga não volta para os outros
    repositorio.gravar_conta(id_ana, 'steam', Conta(STEAMID, 'Ana de novo'))  # a mesma conta: nada muda
    _consentir(client, ana_h)
    repositorio.gravar_conta(id_ana, 'steam', Conta(STEAMID, 'Ana'))
    assert client.get(CONSENTIMENTO, headers=ana_h).get_json() == {'ativa': True}


def test_relogio_que_volta_nao_esconde_a_entrada_nem_revela_a_de_antes_de_religar(client, jogador):
    id_ana, ana_h, ana = jogador(nome='Ana')
    _, bruno_h, _ = jogador(nome='Bruno', steamid=OUTRA_CONTA)
    _seguir(client, bruno_h, ana)
    _consentir(client, ana_h)
    jogador.ler(40)
    _sincronizar(client, ana_h)
    banco.executar("UPDATE atividade_steam SET desde = desde + interval '1 hour' WHERE id_usuario = %s", (id_ana,))
    jogador.ler(43)
    _sincronizar(client, ana_h)  # registrada antes do `desde` adiantado

    assert _resumo(_inicio(client, bruno_h)) == [(ana, 'horas', 40, 43)]

    _consentir(client, ana_h, ativa=False)
    banco.executar("UPDATE atividades SET registrado_em = registrado_em + interval '2 hours' "
                   "WHERE id_usuario = %s AND tipo = 'horas'", (id_ana,))  # adiantada, além do religar
    _consentir(client, ana_h)

    assert _inicio(client, bruno_h) == []


def test_reconectar_a_conta_antiga_nao_ressuscita_o_consentimento(client, jogador):
    id_ana, ana_h, _ = jogador()
    _consentir(client, ana_h)
    jogador.ler(40)
    repositorio.gravar_conta(id_ana, 'steam', Conta(OUTRA_CONTA, 'Outra'))
    _sincronizar(client, ana_h)  # a sincronização com a outra conta apaga o consentimento
    repositorio.gravar_conta(id_ana, 'steam', Conta(STEAMID, 'Ana'))

    assert client.get(CONSENTIMENTO, headers=ana_h).get_json() == {'ativa': False}


def test_desconectar_e_reconectar_a_mesma_conta_exige_consentir_de_novo(client, jogador):
    """Desconectar apaga consentimento e referências: reconectar a mesma conta começa desligado, e o
    consentimento novo recomeça da referência, sem delta contra a leitura de antes."""
    id_ana, ana_h, _ = jogador()
    _consentir(client, ana_h)
    jogador.ler(40)
    _sincronizar(client, ana_h)

    assert client.delete('/api/integracoes/steam', headers=ana_h).status_code == 200
    assert banco.consultar('SELECT 1 FROM atividade_steam WHERE id_usuario = %s', (id_ana,)) == []
    assert banco.consultar('SELECT 1 FROM atividade_steam_referencias WHERE id_usuario = %s', (id_ana,)) == []
    repositorio.gravar_conta(id_ana, 'steam', Conta(STEAMID, 'Ana'))
    assert client.get(CONSENTIMENTO, headers=ana_h).get_json() == {'ativa': False}

    _consentir(client, ana_h)
    jogador.ler(45)
    _sincronizar(client, ana_h)  # referência nova, não 40→45
    assert _minhas_horas(client, ana_h) == []

def test_consentir_sem_steam_e_409_e_repetir_nao_recomeca(client, jogador, pessoa):
    _, sem_h, _ = pessoa()
    assert _consentir(client, sem_h).status_code == 409

    _, ana_h, _ = jogador()
    _consentir(client, ana_h)
    jogador.ler(40)
    _sincronizar(client, ana_h)
    _consentir(client, ana_h)  # já ligado: a referência fica
    jogador.ler(43)
    _sincronizar(client, ana_h)

    assert _minhas_horas(client, ana_h) == [(40, 43)]


# ============================================
# Mesmas leituras do 05: item privado, ocultação, bloqueio, perfil privado
# ============================================

def _item_do_jogo(id_usuario):
    return banco.consultar_um("SELECT l.id_lista FROM lista_usuarios l JOIN midias m USING (id_midia) "
                              "JOIN tipo_midia t USING (id_tipo) WHERE l.id_usuario = %s AND t.nome_tipo = 'jogo'",
                              (id_usuario,))['id_lista']


def test_item_privado_ocultacao_e_bloqueio_valem_para_a_entrada_steam(client, jogador):
    id_ana, ana_h, ana = jogador(nome='Ana')
    _, bruno_h, bruno = jogador(nome='Bruno', steamid=OUTRA_CONTA)
    _seguir(client, bruno_h, ana)
    _consentir(client, ana_h)
    for horas in (40, 43):
        jogador.ler(horas)
        _sincronizar(client, ana_h)
    [entrada] = _inicio(client, bruno_h)

    ocultar = f"/api/atividade/{entrada['id_atividade']}"
    assert client.put(ocultar, headers=ana_h, json={'oculta': True}).status_code == 200
    assert _inicio(client, bruno_h) == []
    client.put(ocultar, headers=ana_h, json={'oculta': False})
    assert len(_inicio(client, bruno_h)) == 1

    _bloquear(client, ana_h, bruno)
    assert _inicio(client, bruno_h) == []
    assert client.get(f'/api/social/perfis/{ana}/atividade', headers=bruno_h).status_code == 404

    client.put(f'/api/lista/{_item_do_jogo(id_ana)}', headers=ana_h, json={'privado': True})
    [minha] = _inicio(client, ana_h)
    assert minha['so_voce'] is True


def test_perfil_privado_sem_aprovacao_nao_ve_a_entrada_steam(client, jogador, pessoa):
    _, ana_h, ana = jogador(nome='Ana')
    _, estranho_h, _ = pessoa(nome='Estranho')
    _fechar(client, ana_h, [])
    _consentir(client, ana_h)
    for horas in (40, 43):
        jogador.ler(horas)
        _sincronizar(client, ana_h)

    assert client.get(f'/api/social/perfis/{ana}/atividade', headers=estranho_h).status_code == 403
    assert _inicio(client, estranho_h) == []


# ============================================
# Flag e falha
# ============================================

def test_com_o_social_desligado_rota_404_e_nada_registrado(client, jogador, monkeypatch):
    _, ana_h, _ = jogador()
    _consentir(client, ana_h)
    monkeypatch.setattr(config, 'SOCIAL_ATIVO', False)

    assert client.get(CONSENTIMENTO, headers=ana_h).status_code == 404
    for horas in (40, 43):
        jogador.ler(horas)
        _sincronizar(client, ana_h)

    monkeypatch.setattr(config, 'SOCIAL_ATIVO', True)
    assert _minhas_horas(client, ana_h) == []


def test_falha_da_atividade_nao_quebra_a_sincronizacao_nem_a_lista(client, jogador, monkeypatch):
    id_ana, ana_h, _ = jogador()
    _consentir(client, ana_h)
    jogador.ler(40)
    _sincronizar(client, ana_h)
    jogador.ler(43)

    def quebrar(*_args, **_kw):
        raise RuntimeError('falha simulada')

    original = Atividades.registrar
    monkeypatch.setattr(Atividades, 'registrar', quebrar)
    _sincronizar(client, ana_h)
    monkeypatch.setattr(Atividades, 'registrar', original)

    horas = banco.consultar_um('SELECT progresso_atual FROM lista_usuarios WHERE id_lista = %s',
                               (_item_do_jogo(id_ana),))['progresso_atual']
    assert horas == 43
    assert _minhas_horas(client, ana_h) == []
    _sincronizar(client, ana_h)  # a referência não subiu com a falha: o 40→43 ainda entra
    assert _minhas_horas(client, ana_h) == [(40, 43)]


def test_falha_da_steam_ou_jogo_ausente_da_resposta_nao_registra_nem_mexe_na_referencia(client, jogador, fontes):
    _, ana_h, _ = jogador()
    _consentir(client, ana_h)
    jogador.ler(40)
    _sincronizar(client, ana_h)

    fontes(None, privado_jogos=True)
    assert client.post('/api/integracoes/steam/sincronizar', headers=ana_h).status_code == 400
    fontes([])  # a resposta veio sem o jogo
    _sincronizar(client, ana_h)
    assert _minhas_horas(client, ana_h) == []

    jogador.ler(43)
    _sincronizar(client, ana_h)
    assert _minhas_horas(client, ana_h) == [(40, 43)]
