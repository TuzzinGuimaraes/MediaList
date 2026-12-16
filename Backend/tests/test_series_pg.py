"""Testes de integração em PostgreSQL real para Séries (spec `series`, ADR 0017).

Usa TEST_DATABASE_URL; sem ela, pula.
"""
from __future__ import annotations

import random
import uuid

import pytest

from importacao.importar_series import processar_e_inserir_serie
from repositories.itens_lista import ItensLista

from .test_contrato_rotas_pg import entrar  # noqa: F401 (fixture)
from .test_repositorios_pg import TEST_DATABASE_URL, _usuario  # noqa: F401 (fixture `pg` no conftest)

pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason='TEST_DATABASE_URL ausente: sem PostgreSQL')


def _detalhe_tmdb_tv(tmdb_id: int, titulo: str, *, emissora: str = 'AMC', episodios: int = 30) -> dict:
    return {
        'id': tmdb_id,
        'name': titulo,
        'original_name': titulo,
        'original_language': 'en',
        'overview': 'Sinopse teste série.',
        'first_air_date': '2024-03-01',
        'status': 'Returning Series',
        'type': 'Scripted',
        'adult': False,
        'origin_country': ['US'],
        'popularity': 85.0,
        'vote_average': 8.6,
        'vote_count': 2000,
        'poster_path': '/poster_tv.jpg',
        'backdrop_path': '/backdrop_tv.jpg',
        'number_of_seasons': 3,
        'number_of_episodes': episodios,
        'episode_run_time': [45],
        'seasons': [
            {'season_number': 1, 'episode_count': 10},
            {'season_number': 2, 'episode_count': 10},
            {'season_number': 3, 'episode_count': 10},
        ],
        'last_episode_to_air': {'season_number': 2, 'episode_number': 4},
        'next_episode_to_air': {'season_number': 2, 'episode_number': 5, 'air_date': '2026-12-20'},
        'networks': [{'id': 1, 'name': emissora}],
        'created_by': [{'id': 2, 'name': 'Vince Gilligan'}],
        'external_ids': {'imdb_id': f'tt{tmdb_id:07d}'},
        'genres': [{'id': 18, 'name': 'Drama'}, {'id': 10765, 'name': 'Sci-Fi & Fantasy'}],
        'videos': {'results': [{'site': 'YouTube', 'type': 'Trailer', 'key': 'HhesaQXLuRY', 'official': True}]},
    }


def test_importar_serie_filtro_emissora_episodios_lancados_e_estatisticas(client, pg, entrar):  # noqa: F811
    tmdb_id = random.randint(10**7, 10**8)
    emissora = f'Emissora {uuid.uuid4().hex[:8]}'
    titulo = f'Serie PG {uuid.uuid4().hex[:8]}'

    primeiro = processar_e_inserir_serie(_detalhe_tmdb_tv(tmdb_id, titulo, emissora=emissora, episodios=30))
    pg['midias'].append(primeiro['id_midia'])
    assert primeiro['ja_existia'] is False

    # Reimportação idempotente atualiza sem duplicar
    segundo = processar_e_inserir_serie(_detalhe_tmdb_tv(tmdb_id, titulo, emissora=emissora, episodios=32))
    assert segundo['id_midia'] == primeiro['id_midia']
    assert segundo['ja_existia'] is True

    # Filtro por emissora em GET /api/midias
    resp_busca = client.get(f'/api/midias?tipo=serie&emissora={emissora}')
    assert resp_busca.status_code == 200
    itens = resp_busca.get_json()['itens']
    assert [m['id_midia'] for m in itens] == [primeiro['id_midia']]
    assert itens[0]['numero_temporadas'] == 3
    assert itens[0]['numero_episodios'] == 32
    assert itens[0]['episodios_lancados'] == 14
    assert itens[0]['proximo_episodio_em'] is not None
    assert itens[0]['emissora'] == emissora
    assert itens[0]['origem_nota'] == 'TMDB'
    assert set(itens[0]['generos_lista']) == {'Drama', 'Ficção Científica', 'Fantasia'}

    # Estatísticas: soma de episódios assistidos em `progresso_total_consumido`
    usuario = _usuario(pg)
    ItensLista().criar_item(usuario, primeiro['id_midia'], {
        'status_consumo': 'assistindo',
        'progresso_atual': 10,
        'nota_usuario': 9.0,
    })

    resp_est = client.get('/api/usuario/estatisticas', headers=entrar(usuario))
    assert resp_est.status_code == 200
    linha_serie = next(e for e in resp_est.get_json()['estatisticas'] if e['tipo'] == 'serie')
    assert linha_serie['em_andamento'] == 1
    assert linha_serie['progresso_total_consumido'] == 10
