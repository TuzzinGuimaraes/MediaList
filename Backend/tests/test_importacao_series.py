"""Testes unitários do importador de séries do TMDB (spec `series`, ADR 0017)."""
from __future__ import annotations

import gzip
import io
import json
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from importacao import importar_series


def _detalhe_serie(**sobrescrever):
    base = {
        'id': 1396,
        'name': 'Breaking Bad',
        'original_name': 'Breaking Bad',
        'overview': 'A chemistry teacher diagnosed with cancer turns to manufacturing meth.',
        'first_air_date': '2008-01-20',
        'vote_average': 8.91,
        'vote_count': 14000,
        'popularity': 320.5,
        'poster_path': '/ztkUQFLlC19CCMYHW9o1zWhJRNq.jpg',
        'backdrop_path': '/tsRy63Mu5cu8etL1X7ZLyf7UP1M.jpg',
        'status': 'Ended',
        'type': 'Scripted',
        'adult': False,
        'origin_country': ['US'],
        'original_language': 'en',
        'number_of_seasons': 5,
        'number_of_episodes': 62,
        'episode_run_time': [47],
        'networks': [{'id': 174, 'name': 'AMC'}],
        'created_by': [{'id': 66633, 'name': 'Vince Gilligan'}],
        'genres': [
            {'id': 18, 'name': 'Drama'},
            {'id': 80, 'name': 'Crime'},
            {'id': 10759, 'name': 'Action & Adventure'},
        ],
        'external_ids': {'imdb_id': 'tt0903747'},
        'videos': {
            'results': [
                {'site': 'YouTube', 'type': 'Trailer', 'key': 'HhesaQXLuRY', 'official': True, 'iso_639_1': 'en'},
            ]
        },
        'seasons': [
            {'season_number': 0, 'episode_count': 11},
            {'season_number': 1, 'episode_count': 7},
            {'season_number': 2, 'episode_count': 13},
        ],
    }
    base.update(sobrescrever)
    return base


def test_converter_detalhe_serie_finalizada():
    dados, generos = importar_series.converter_detalhe_tmdb_tv(_detalhe_serie())
    assert dados['titulo_ingles'] == 'Breaking Bad'
    assert dados['status_serie'] == 'finalizado'
    assert dados['numero_temporadas'] == 5
    assert dados['numero_episodios'] == 62
    assert dados['episodios_lancados'] == 62
    assert dados['proximo_episodio_em'] is None
    assert dados['duracao_episodio'] == 47
    assert dados['emissora'] == 'AMC'
    assert dados['criador'] == 'Vince Gilligan'
    assert dados['idioma_original'] == 'en'
    assert dados['nota_fonte'] == Decimal('8.9')
    assert dados['imdb_id'] == 'tt0903747'
    assert dados['trailer_url'] == 'https://www.youtube.com/watch?v=HhesaQXLuRY'
    assert generos == ['Drama', 'Crime', 'Ação', 'Aventura']


def test_converter_serie_em_exibicao_calcula_episodios_lancados_e_proximo():
    detalhe = _detalhe_serie(
        status='Returning Series',
        number_of_seasons=3,
        number_of_episodes=30,
        episode_run_time=[],
        seasons=[
            {'season_number': 0, 'episode_count': 5},
            {'season_number': 1, 'episode_count': 10},
            {'season_number': 2, 'episode_count': 10},
            {'season_number': 3, 'episode_count': 10},
        ],
        last_episode_to_air={'season_number': 2, 'episode_number': 4, 'runtime': 52},
        next_episode_to_air={'season_number': 2, 'episode_number': 5, 'air_date': '2026-12-20'},
    )
    dados, _ = importar_series.converter_detalhe_tmdb_tv(detalhe)
    assert dados['status_serie'] == 'em_exibicao'
    assert dados['episodios_lancados'] == 14
    assert dados['proximo_episodio_em'] == '2026-12-20T00:00:00+00:00'
    assert dados['duracao_episodio'] == 52


@pytest.mark.parametrize(
    'sobrescrever',
    [
        {'adult': True},
        {'poster_path': None},
        {'first_air_date': ''},
        {'type': 'Talk Show'},
        {'type': 'News'},
        {'origin_country': ['JP'], 'genres': [{'id': 16, 'name': 'Animation'}, {'id': 18, 'name': 'Drama'}]},
    ],
)
def test_elegivel_em_lote_descarta_tipos_excluidos_e_animacao_japonesa(sobrescrever):
    assert importar_series.elegivel_em_lote(_detalhe_serie(**sobrescrever)) is False


def test_elegivel_em_lote_aceita_animacao_ocidental_e_live_action_japones():
    animacao_eua = _detalhe_serie(origin_country=['US'], genres=[{'id': 16, 'name': 'Animation'}])
    dorama_jp = _detalhe_serie(origin_country=['JP'], genres=[{'id': 18, 'name': 'Drama'}])
    assert importar_series.elegivel_em_lote(animacao_eua) is True
    assert importar_series.elegivel_em_lote(dorama_jp) is True


def test_baixar_ids_exportacao_tv_faz_fallback_de_data():
    linhas = [
        json.dumps({'id': 10, 'popularity': 5.0, 'adult': False}),
        json.dumps({'id': 20, 'popularity': 90.0, 'adult': False}),
        json.dumps({'id': 30, 'popularity': 999.0, 'adult': True}),
    ]
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb') as gz:
        gz.write(('\n'.join(linhas) + '\n').encode('utf-8'))

    resp_404 = MagicMock(status_code=404)
    resp_ok = MagicMock(status_code=200, content=buf.getvalue())
    sessao = MagicMock()
    sessao.get.side_effect = [resp_404, resp_ok]

    ids = importar_series.baixar_ids_exportacao_tv(date(2026, 12, 16), sessao=sessao)
    assert ids == [20, 10]
    assert 'tv_series_ids_12_15_2026.json.gz' in sessao.get.call_args_list[1].args[0]


def test_importar_series_sem_token_pula(monkeypatch):
    monkeypatch.setenv('TMDB_ACCESS_TOKEN', '')
    monkeypatch.setattr('importacao.tmdb.TMDB_ACCESS_TOKEN', '')
    stats = importar_series.importar_series(paginas=1, paginas_atualizacao=1)
    assert stats.pulado == 'TMDB_ACCESS_TOKEN ausente'


def test_importar_series_duas_passadas_e_pula_inelegiveis(monkeypatch):
    monkeypatch.setenv('TMDB_ACCESS_TOKEN', 'token-teste')

    @contextmanager
    def _fake_autocommit():
        yield MagicMock()

    monkeypatch.setattr('importacao.tmdb.autocommit', _fake_autocommit)
    gravados = []
    monkeypatch.setattr(
        importar_series, 'processar_e_inserir_serie',
        lambda detalhe, t=None: (gravados.append(detalhe['id']), {'id_midia': 'm', 'ja_existia': False})[1],
    )
    monkeypatch.setattr('importacao.tmdb.cursor.ler', lambda tipo, padrao=1: 1)
    monkeypatch.setattr('importacao.tmdb.cursor.ler_atualizacao', lambda tipo: 1)
    monkeypatch.setattr('importacao.tmdb.cursor.gravar', lambda *a, **kw: None)
    monkeypatch.setattr('importacao.tmdb.cursor.gravar_atualizacao', lambda *a, **kw: None)

    detalhes = {
        1396: _detalhe_serie(id=1396),
        9999: _detalhe_serie(id=9999, type='Talk Show'),
    }
    stats = importar_series.importar_series(
        paginas=1,
        paginas_atualizacao=1,
        workers=1,
        buscar_export=lambda: [1396, 9999],
        buscar_detalhe=lambda mid, limiter=None: detalhes.get(mid),
        buscar_populares=lambda pagina, limiter=None: {
            'total_pages': 1,
            'results': [
                {
                    'id': 1396, 'adult': False, 'poster_path': '/p.jpg',
                    'first_air_date': '2008-01-20', 'origin_country': ['US'], 'genre_ids': [18],
                },
                {
                    'id': 5555, 'adult': False, 'poster_path': '/a.jpg',
                    'first_air_date': '2020-01-01', 'origin_country': ['JP'], 'genre_ids': [16],
                },
            ],
        },
    )
    assert gravados == [1396, 1396]
    assert stats.pulados == 2  # Talk Show no export + anime JP no discover
    assert stats.paginas_com_falha == []
