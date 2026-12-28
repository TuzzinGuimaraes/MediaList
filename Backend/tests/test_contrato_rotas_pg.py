"""Contrato JSON das rotas que o web e o app usam, pelo app, com o PostgreSQL real.

Fixa as chaves e os códigos HTTP de /midias, /lista, /avaliacoes, /generos e
/usuario/estatisticas. As chaves esperadas são as que a API respondia antes da
divisão em Catálogo, Lista pessoal e Avaliação (ticket 14): o teste passa antes
e depois dela. Os dados entram pela Importação (`importacao.db`) e por SQL, não
pelos módulos que o teste protege. Usa TEST_DATABASE_URL; sem ela, pula.
"""
import random
import uuid
from datetime import date

import pytest

import banco
from importacao import db as importacao

from .test_repositorios_pg import TEST_DATABASE_URL, _usuario

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason='TEST_DATABASE_URL ausente: sem PostgreSQL para o contrato das rotas'
)

CHAVES_MIDIA = {
    'anime_anilist_id', 'anime_trailer_url', 'autor', 'banner_url', 'classificacao', 'classificacao_etaria',
    'codigo_anime', 'codigo_midia', 'criador', 'data_lancamento', 'demografia', 'desenvolvedor', 'diretor',
    'duracao_episodio', 'duracao_minutos', 'emissora', 'episodios_lancados', 'estudio', 'filme_trailer_url',
    'fonte_original', 'generos', 'generos_lista', 'id_anime', 'id_midia', 'idioma_original', 'jogo_trailer_url',
    'manga_anilist_id', 'manga_artista', 'modo_jogo', 'nota_fonte', 'nota_media', 'numero_capitulos',
    'numero_episodios', 'numero_paginas', 'numero_temporadas', 'numero_volumes', 'openlibrary_key', 'origem_nota',
    'plataformas', 'poster_url', 'progresso_total_padrao', 'proximo_episodio_em', 'temporada_estacao',
    'temporada_ano', 'temporada_estimada', 'formato', 'publicadora', 'publicadora_original', 'rawg_slug', 'revista',
    'serie_trailer_url', 'sinopse', 'status_anime', 'status_catalogo', 'status_filme', 'status_jogo', 'status_livro',
    'status_manga', 'status_serie', 'tipo', 'tipo_label', 'titulo_ingles', 'titulo_original', 'titulo_romaji',
    'tmdb_id', 'total_avaliacoes', 'total_concluidos', 'total_usuarios', 'trailer_url', 'unidade_progresso',
}
#: Chaves de cada Item de GET /lista (modelo `ItemLista`). Explícitas, e não
#: `CHAVES_MIDIA | ...`: a parte da Mídia no Item é `CamposDaMidia`, sem os campos só do detalhe.
CHAVES_ITEM = {
    'autor', 'banner_url', 'criador', 'data_lancamento', 'demografia', 'desenvolvedor', 'diretor', 'duracao_minutos',
    'emissora', 'episodios_lancados', 'estudio', 'fonte_original', 'idioma_original', 'proximo_episodio_em',
    'generos', 'generos_lista', 'id_midia', 'modo_jogo', 'nota_fonte', 'nota_media', 'numero_capitulos',
    'numero_episodios', 'numero_paginas', 'numero_temporadas', 'numero_volumes', 'origem_nota', 'plataformas',
    'poster_url', 'publicadora', 'sinopse', 'status_anime', 'status_catalogo', 'status_filme', 'status_jogo',
    'status_livro', 'status_manga', 'status_serie', 'tipo', 'titulo_ingles', 'titulo_original', 'titulo_romaji',
    'total_avaliacoes', 'total_concluidos', 'total_usuarios',
    'comentario', 'data_adicao', 'data_atualizacao', 'data_conclusao', 'data_inicio', 'favorito', 'id_lista',
    'nota_usuario', 'privado', 'progresso_atual', 'progresso_total', 'status_consumo', 'total_rewatches',
    'conquistas',
}
#: A Mídia em GET /midias, no detalhe e em trending (contrato-api 03): sem os apelidos legados
#: (`id_anime`, `codigo_anime`, `*_trailer_url`, `*_anilist_id`, `manga_artista`), sem `codigo_midia`,
#: `tipo_label`, `rawg_slug`, `tmdb_id`, `openlibrary_key`, `progresso_total_padrao` e `unidade_progresso`;
#: `artista` no lugar de `manga_artista`.
CHAVES_MIDIA_CONTRATO = CHAVES_MIDIA - {
    'anime_anilist_id', 'anime_trailer_url', 'codigo_anime', 'codigo_midia', 'filme_trailer_url', 'id_anime',
    'jogo_trailer_url', 'manga_anilist_id', 'manga_artista', 'openlibrary_key', 'progresso_total_padrao', 'rawg_slug',
    'serie_trailer_url', 'tipo_label', 'tmdb_id', 'unidade_progresso',
} | {'artista'}
CHAVES_POPULAR = {
    'generos', 'id_midia', 'nota_fonte', 'nota_media', 'origem_nota', 'poster_url', 'tipo', 'titulo_original',
    'titulo_romaji', 'total_usuarios',
}
# Sem `likes`, `dislikes` e `generos_lista`: campos sem leitor (contrato da API, ticket 05).
CHAVES_AVALIACAO = {
    'data_avaliacao', 'data_edicao', 'foto_perfil', 'id_avaliacao', 'id_midia', 'id_usuario', 'nome_completo',
    'nota', 'texto_avaliacao', 'titulo_avaliacao',
}
CHAVES_ATUALIZACAO = {
    'id_midia', 'tipo_midia', 'tipo_atualizacao', 'titulo', 'descricao', 'dados_adicionais', 'data_atualizacao',
}
CHAVES_ESTATISTICA = {
    'tipo', 'total_midias', 'concluidos', 'em_andamento', 'progresso_total_consumido', 'nota_media',
    'favoritos',
}
INEXISTENTE = '00000000-0000-7000-8000-000000000000'
ESCALA = 'A nota vai de 0 a 10, com no máximo uma casa decimal'


@pytest.fixture
def prefixo():
    return f'CTR{uuid.uuid4().hex[:8]}'


@pytest.fixture
def catalogo(pg, prefixo):  # noqa: F811
    """Um anime de 12 episódios, um mangá e um jogo, importados com o prefixo no título."""
    def salvar(funcao, dados, generos=('Ação',)):
        id_midia = funcao({'titulo_original': f'{prefixo} {uuid.uuid4().hex}', **dados}, list(generos))['id_midia']
        pg['midias'].append(id_midia)
        return id_midia

    return {
        'anime': salvar(importacao.salvar_anime, {
            'anilist_id': random.randint(10**8, 2 * 10**9), 'status_anime': 'finalizado', 'numero_episodios': 12,
            'nota_fonte': 7.5, 'estudio': 'Estúdio CTR',
        }),
        'manga': salvar(importacao.salvar_manga, {
            'anilist_id': random.randint(10**8, 2 * 10**9), 'status_manga': 'finalizado', 'numero_capitulos': 30,
            'autor': 'Autor CTR', 'artista': 'Artista CTR', 'demografia': 'seinen',
        }),
        'jogo': salvar(importacao.salvar_jogo, {
            'rawg_slug': f'ctr-{uuid.uuid4().hex}', 'status_jogo': 'lancado', 'modo_jogo': 'single',
            'plataformas': ['PC', 'Switch'], 'nota_fonte': 9.0, 'desenvolvedor': 'Dev CTR',
        }),
    }


@pytest.fixture
def entrar(make_token):
    return lambda id_usuario: {'Authorization': f'Bearer {make_token(id_usuario)}'}


def test_listagem_detalhe_trending_e_populares(client, catalogo, prefixo):
    resposta = client.get(f'/api/midias?busca={prefixo}&ordem=nota_media&pagina=1&por_pagina=2')
    corpo = resposta.get_json()

    assert resposta.status_code == 200
    # Envelope de paginação; `total` conta as 3, não só a página (contrato-api 03).
    assert set(corpo) == {'itens', 'pagina', 'por_pagina', 'total'}
    assert (corpo['pagina'], corpo['por_pagina'], corpo['total']) == (1, 2, 3)
    # COALESCE(nota_media, nota_fonte): jogo 9.0, anime 7.5, mangá sem nota no fim.
    assert [m['id_midia'] for m in corpo['itens']] == [catalogo['jogo'], catalogo['anime']]
    assert all(set(m) == CHAVES_MIDIA_CONTRATO for m in corpo['itens'])
    segunda = client.get(f'/api/midias?busca={prefixo}&pagina=2&por_pagina=2').get_json()
    assert ([m['id_midia'] for m in segunda['itens']], segunda['total']) == ([catalogo['manga']], 3)

    jogo = client.get(f'/api/midias?tipo=jogo&busca={prefixo}&plataforma=PC&desenvolvedor=dev')
    assert [m['id_midia'] for m in jogo.get_json()['itens']] == [catalogo['jogo']]
    assert jogo.get_json()['total'] == 1
    assert jogo.get_json()['itens'][0]['plataformas'] == 'PC, Switch'
    manga = client.get(f'/api/midias?tipo=manga&busca={prefixo}&demografia=seinen&autor=autor&status=finalizado')
    assert [m['id_midia'] for m in manga.get_json()['itens']] == [catalogo['manga']]
    assert manga.get_json()['itens'][0]['artista'] == 'Artista CTR'

    detalhe = client.get(f'/api/midias/{catalogo["anime"]}')
    assert detalhe.status_code == 200
    assert set(detalhe.get_json()) == CHAVES_MIDIA_CONTRATO | {'atualizacoes'}
    assert detalhe.get_json()['generos_lista'] == ['Ação']
    assert (detalhe.get_json()['nota_fonte'], detalhe.get_json()['origem_nota']) == (7.5, 'AniList')
    assert client.get(f'/api/midias/{INEXISTENTE}').get_json() == {
        'erro': 'Mídia não encontrada', 'codigo': 'nao_encontrado',
    }
    assert client.get(f'/api/midias/{INEXISTENTE}').status_code == 404

    trending = client.get('/api/midias/trending?tipo=jogo&limite=3')
    assert trending.status_code == 200 and set(trending.get_json()) == {'midias'}
    assert all(set(m) == CHAVES_MIDIA_CONTRATO for m in trending.get_json()['midias'])

    populares = client.get('/api/midias/populares?tipo=anime')
    assert populares.status_code == 200 and set(populares.get_json()) == {'midias'}
    assert all(set(m) == CHAVES_POPULAR for m in populares.get_json()['midias'])

    distribuicao = client.get(f'/api/midias/{catalogo["anime"]}/distribuicao')
    assert distribuicao.status_code == 200 and distribuicao.get_json() == {'distribuicao': []}

    generos = client.get('/api/generos?tipo=jogo')
    assert generos.status_code == 200
    # `descricao` saiu (campo sem leitor, contrato-api 01); o id sai como texto.
    primeiro = generos.get_json()['generos'][0]
    assert {'id_genero', 'nome_genero', 'aplicavel_a'} == set(primeiro)
    assert isinstance(primeiro['id_genero'], str)


def test_atualizacao_aparece_no_detalhe(client, catalogo, pg, entrar):  # noqa: F811
    admin = _usuario(pg, 'admin')

    criada = client.post(f'/api/midias/{catalogo["anime"]}/atualizacoes', headers=entrar(admin), json={
        'tipo': 'episodio', 'titulo': 'Episódio 13',
    })

    assert criada.status_code == 201
    assert criada.get_json() == {'mensagem': 'Atualização adicionada!', 'notificacoes_enviadas': 0}
    atualizacoes = client.get(f'/api/midias/{catalogo["anime"]}').get_json()['atualizacoes']
    assert [set(a) for a in atualizacoes] == [CHAVES_ATUALIZACAO]


def test_put_grava_os_campos_do_tipo_e_o_detalhe_devolve(client, catalogo, pg, entrar):  # noqa: F811
    admin = entrar(_usuario(pg, 'admin'))
    drama = banco.consultar_um("SELECT id_genero FROM generos WHERE nome_genero = 'Drama'")['id_genero']

    resposta = client.put(f'/api/midias/{catalogo["jogo"]}', headers=admin, json={
        'data_lancamento': '2024-03-01', 'plataformas': 'PS5, PC', 'generos': [str(drama)], 'numero_episodios': 3,
    })

    assert (resposta.status_code, resposta.get_json()) == (200, {'mensagem': 'Mídia atualizada com sucesso'})
    jogo = client.get(f'/api/midias/{catalogo["jogo"]}').get_json()
    assert (jogo['data_lancamento'], jogo['plataformas'], jogo['generos_lista']) == ('2024-03-01', 'PS5, PC', ['Drama'])
    assert jogo['numero_episodios'] is None


def test_lista_pessoal_do_adicionar_ao_remover(client, catalogo, pg, entrar):  # noqa: F811
    usuario, outro = _usuario(pg), _usuario(pg)
    eu, ele = entrar(usuario), entrar(outro)
    anime = catalogo['anime']

    assert client.get('/api/lista', headers=eu).get_json() == {'lista': []}
    recusado = client.post('/api/lista/adicionar', headers=eu, json={'id_midia': anime, 'status_consumo': 'platinado'})
    assert recusado.status_code == 400 and set(recusado.get_json()) == {'erro', 'codigo', 'detalhes'}

    criado = client.post('/api/lista/adicionar', headers=eu, json={'id_midia': anime, 'status_consumo': 'assistindo'})
    assert criado.status_code == 201
    assert set(criado.get_json()) == {'mensagem', 'id_lista'}
    id_lista = criado.get_json()['id_lista']
    repetido = client.post('/api/lista/adicionar', headers=eu, json={'id_midia': anime, 'status_consumo': 'planejado'})
    assert repetido.status_code == 400
    assert repetido.get_json() == {
        'erro': 'Mídia já está na lista do usuário', 'codigo': 'dados_invalidos',
        'detalhes': {'id_midia': 'Mídia já está na lista do usuário'},
    }

    editado = client.put(f'/api/lista/{id_lista}', headers=eu, json={'nota_usuario': 8.5, 'favorito': 1})
    assert (editado.status_code, editado.get_json()) == (200, {'mensagem': 'Lista atualizada com sucesso!'})
    progresso = client.put(f'/api/lista/{id_lista}/progresso', headers=eu, json={'progresso_atual': 12})
    assert (progresso.status_code, progresso.get_json()) == (200, {'mensagem': 'Progresso atualizado com sucesso!'})
    alheio = client.put(f'/api/lista/{id_lista}', headers=ele, json={'favorito': True})
    assert (alheio.status_code, alheio.get_json()) == (
        403, {'erro': 'Item não encontrado ou sem permissão', 'codigo': 'acesso_negado'},
    )

    lista = client.get('/api/lista?tipo=anime', headers=eu).get_json()['lista']
    assert [set(i) for i in lista] == [CHAVES_ITEM]
    assert (lista[0]['status_consumo'], lista[0]['progresso_atual'], lista[0]['nota_usuario'], lista[0]['favorito']) \
        == ('completo', 12, 8.5, True)
    assert lista[0]['data_conclusao'] == date.today().isoformat()
    assert client.get('/api/lista?status_consumo=assistindo', headers=eu).get_json() == {'lista': []}

    estatisticas = client.get('/api/usuario/estatisticas', headers=eu).get_json()
    assert set(estatisticas) == {'estatisticas', 'resumo'}
    assert [set(e) for e in estatisticas['estatisticas']] == [CHAVES_ESTATISTICA]
    assert estatisticas['resumo'] == {'total_midias': 1, 'concluidos': 1, 'em_andamento': 0, 'favoritos': 1}

    assert client.delete(f'/api/lista/{id_lista}', headers=ele).status_code == 403
    removido = client.delete(f'/api/lista/{id_lista}', headers=eu)
    assert (removido.status_code, removido.get_json()) == (200, {'mensagem': 'Mídia removida da lista'})
    assert client.delete(f'/api/lista/{id_lista}', headers=eu).status_code == 403


def test_avaliacao_do_criar_ao_apagar(client, catalogo, pg, entrar):  # noqa: F811
    autora, outra = _usuario(pg), _usuario(pg)
    ela, intrusa = entrar(autora), entrar(outra)
    jogo = catalogo['jogo']

    assert client.get(f'/api/avaliacoes/{jogo}').get_json() == {'itens': [], 'pagina': 1, 'por_pagina': 20, 'total': 0}
    assert client.get(f'/api/avaliacoes/{INEXISTENTE}').status_code == 404
    sem_nota = client.post('/api/avaliacoes', headers=ela, json={'id_midia': jogo})
    assert (sem_nota.status_code, sem_nota.get_json()) == (400, {
        'erro': 'Dados inválidos', 'codigo': 'dados_invalidos', 'detalhes': {'nota': 'Campo obrigatório'}})
    fora = client.post('/api/avaliacoes', headers=ela, json={'id_midia': jogo, 'nota': 8.55})
    assert (fora.status_code, fora.get_json()) == (
        400, {'erro': ESCALA, 'codigo': 'dados_invalidos', 'detalhes': {'nota': ESCALA}})
    sem_midia = client.post('/api/avaliacoes', headers=ela, json={'id_midia': INEXISTENTE, 'nota': 7})
    assert (sem_midia.status_code, sem_midia.get_json()) == (
        404, {'erro': 'Mídia não encontrada', 'codigo': 'nao_encontrado'})

    criada = client.post('/api/avaliacoes', headers=ela, json={'id_midia': jogo, 'nota': 8, 'titulo_avaliacao': 'T'})
    assert criada.status_code == 201
    assert set(criada.get_json()) == {'mensagem', 'id_avaliacao', 'nota_media_atualizada', 'total_avaliacoes'}
    assert (criada.get_json()['nota_media_atualizada'], criada.get_json()['total_avaliacoes']) == (8.0, 1)
    id_avaliacao = criada.get_json()['id_avaliacao']
    repetida = client.post('/api/avaliacoes', headers=ela, json={'id_midia': jogo, 'nota': 3})
    assert (repetida.status_code, repetida.get_json()) == (
        409, {'erro': 'Você já avaliou esta mídia', 'codigo': 'conflito'})

    avaliacoes = client.get(f'/api/avaliacoes/{jogo}').get_json()['itens']
    assert [set(a) for a in avaliacoes] == [CHAVES_AVALIACAO]

    # Campo fora do modelo não chega ao módulo: `{'x': 1}` é um corpo vazio.
    for corpo in ({}, {'x': 1}):
        assert client.put(f'/api/avaliacoes/{id_avaliacao}', headers=ela, json=corpo).get_json() == {
            'erro': 'Dados não fornecidos', 'codigo': 'dados_invalidos'}
    assert client.put(f'/api/avaliacoes/{id_avaliacao}', headers=ela, json={'nota': 11}).status_code == 400
    negada_na_edicao = {'erro': 'Avaliação não encontrada ou sem permissão', 'codigo': 'acesso_negado'}
    alheia = client.put(f'/api/avaliacoes/{id_avaliacao}', headers=intrusa, json={'nota': 1})
    assert (alheia.status_code, alheia.get_json()) == (403, negada_na_edicao)
    inexistente = client.put(f'/api/avaliacoes/{INEXISTENTE}', headers=ela, json={'nota': 1})
    assert (inexistente.status_code, inexistente.get_json()) == (403, negada_na_edicao)
    editada = client.put(f'/api/avaliacoes/{id_avaliacao}', headers=ela, json={'nota': 9.5})
    assert (editada.status_code, editada.get_json()) == (
        200, {'mensagem': 'Avaliação atualizada com sucesso!', 'nota_media_atualizada': 9.5})

    negada = client.delete(f'/api/avaliacoes/{id_avaliacao}', headers=intrusa)
    assert (negada.status_code, negada.get_json()) == (
        403, {'erro': 'Sem permissão para deletar esta avaliação', 'codigo': 'acesso_negado'})
    apagada = client.delete(f'/api/avaliacoes/{id_avaliacao}', headers=ela)
    assert (apagada.status_code, apagada.get_json()) == (200, {'mensagem': 'Avaliação removida com sucesso'})
    de_novo = client.delete(f'/api/avaliacoes/{id_avaliacao}', headers=ela)
    assert (de_novo.status_code, de_novo.get_json()) == (
        404, {'erro': 'Avaliação não encontrada', 'codigo': 'nao_encontrado'})


def test_admin_apaga_avaliacao_de_outro(client, catalogo, pg, entrar):  # noqa: F811
    autora, admin = _usuario(pg), _usuario(pg, 'admin')
    criada = client.post('/api/avaliacoes', headers=entrar(autora), json={'id_midia': catalogo['anime'], 'nota': 6})

    apagada = client.delete(f'/api/avaliacoes/{criada.get_json()["id_avaliacao"]}', headers=entrar(admin))

    assert apagada.status_code == 200
    assert banco.consultar_um('SELECT count(*) AS n FROM avaliacoes WHERE id_usuario = %s', (autora,))['n'] == 0


def test_avaliacoes_da_midia_paginadas_com_o_total(client, catalogo, pg, entrar):  # noqa: F811
    anime = catalogo['anime']
    autoras = [_usuario(pg) for _ in range(3)]
    for nota, autora in enumerate(autoras, start=5):
        criada = client.post('/api/avaliacoes', headers=entrar(autora), json={'id_midia': anime, 'nota': nota})
        assert criada.status_code == 201

    primeira = client.get(f'/api/avaliacoes/{anime}?por_pagina=2').get_json()
    segunda = client.get(f'/api/avaliacoes/{anime}?por_pagina=2&pagina=2').get_json()

    assert (primeira['total'], segunda['total']) == (3, 3)
    assert (len(primeira['itens']), len(segunda['itens'])) == (2, 1)
    # Mais recentes primeiro, sem repetir nem pular entre as páginas.
    assert [a['nota'] for a in primeira['itens'] + segunda['itens']] == [7.0, 6.0, 5.0]
    assert client.get(f'/api/avaliacoes/{anime}?pagina=0').status_code == 400


def test_notas_da_midia_por_faixa_e_a_avaliacao_de_quem_esta_logado(client, catalogo, pg, entrar):  # noqa: F811
    anime = catalogo['anime']
    faixas_vazias = [{'nota': n, 'total': 0} for n in range(1, 11)]
    assert client.get(f'/api/midias/{anime}/notas').get_json() == {
        'distribuicao': faixas_vazias, 'minha_avaliacao': None,
    }
    inexistente = client.get(f'/api/midias/{INEXISTENTE}/notas')
    assert (inexistente.status_code, inexistente.get_json()) == (
        404, {'erro': 'Mídia não encontrada', 'codigo': 'nao_encontrado'})

    # A faixa é a nota arredondada (meio para cima), como o web e o app desenhavam: 7,5 cai no 8,
    # 1,4 no 1; abaixo de 0,5 não entra em faixa nenhuma.
    autoras = {nota: _usuario(pg) for nota in (7.5, 8, 10, 1.4, 0.4)}
    for nota, autora in autoras.items():
        criada = client.post('/api/avaliacoes', headers=entrar(autora), json={'id_midia': anime, 'nota': nota})
        assert criada.status_code == 201

    sem_login = client.get(f'/api/midias/{anime}/notas').get_json()
    totais = {faixa['nota']: faixa['total'] for faixa in sem_login['distribuicao']}
    assert [f['nota'] for f in sem_login['distribuicao']] == list(range(1, 11))
    assert {n: t for n, t in totais.items() if t} == {1: 1, 8: 2, 10: 1}
    assert sem_login['minha_avaliacao'] is None

    minha = client.get(f'/api/midias/{anime}/notas', headers=entrar(autoras[10])).get_json()['minha_avaliacao']
    assert set(minha) == CHAVES_AVALIACAO
    assert (minha['nota'], minha['id_usuario']) == (10.0, str(autoras[10]))
    sem_avaliacao = client.get(f'/api/midias/{anime}/notas', headers=entrar(_usuario(pg))).get_json()
    assert sem_avaliacao['minha_avaliacao'] is None
    assert sem_avaliacao['distribuicao'] == sem_login['distribuicao']



def test_episodios_lancados_do_anime_na_midia_e_no_item(client, catalogo, pg, entrar):  # noqa: F811
    """O que o job de episódios grava sai na Mídia de anime e no Item da Lista (ticket 48)."""
    anime = catalogo['anime']
    banco.executar(
        "UPDATE animes SET status_anime = 'em_exibicao', episodios_lancados = 7, "
        "proximo_episodio_em = '2026-11-27 15:00+00' WHERE id_midia = %s", (anime,),
    )
    eu = entrar(_usuario(pg))
    for id_midia in (anime, catalogo['manga']):
        corpo = {'id_midia': id_midia, 'status_consumo': 'planejado'}
        assert client.post('/api/lista/adicionar', headers=eu, json=corpo).status_code == 201

    detalhe = client.get(f'/api/midias/{anime}').get_json()
    assert (detalhe['episodios_lancados'], detalhe['proximo_episodio_em']) == (7, '2026-11-27T15:00:00Z')
    listagem = client.get(f'/api/midias?tipo=anime&busca={detalhe["titulo_original"]}').get_json()
    assert [(m['episodios_lancados'], m['proximo_episodio_em']) for m in listagem['itens']] == [
        (7, '2026-11-27T15:00:00Z'),
    ]
    itens = {i['tipo']: i for i in client.get('/api/lista', headers=eu).get_json()['lista']}
    assert (itens['anime']['episodios_lancados'], itens['anime']['proximo_episodio_em']) == (
        7, '2026-11-27T15:00:00Z',
    )
    # Nulos nos outros Tipos.
    assert (itens['manga']['episodios_lancados'], itens['manga']['proximo_episodio_em']) == (None, None)
    manga = client.get(f'/api/midias/{catalogo["manga"]}').get_json()
    assert (manga['episodios_lancados'], manga['proximo_episodio_em']) == (None, None)
