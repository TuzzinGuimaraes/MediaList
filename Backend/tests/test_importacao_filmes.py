"""Testes do importador de filmes pelo TMDB (spec `filmes`, ADR 0016)."""
from __future__ import annotations

import gzip
import io
import json
from contextlib import nullcontext
from datetime import date
from decimal import Decimal

from importacao import cursor, importar_filmes
from importacao.utils import ocultar_segredos


def _detalhe(
    tmdb_id: int = 406,
    *,
    title: str = 'La Haine',
    original_title: str = 'La Haine',
    poster_path: str | None = '/poster.jpg',
    backdrop_path: str | None = '/backdrop.jpg',
    release_date: str | None = '1995-05-31',
    adult: bool = False,
    status: str = 'Released',
) -> dict:
    return {
        'id': tmdb_id,
        'title': title,
        'original_title': original_title,
        'original_language': 'fr',
        'overview': '24 hours in the lives of three young men in the French suburbs.',
        'release_date': release_date,
        'runtime': 98,
        'status': status,
        'adult': adult,
        'popularity': 42.7,
        'vote_average': 8.089,
        'vote_count': 4100,
        'poster_path': poster_path,
        'backdrop_path': backdrop_path,
        'imdb_id': 'tt0113247',
        'belongs_to_collection': {'id': 999, 'name': 'Collection Test'},
        'genres': [{'id': 18, 'name': 'Drama'}, {'id': 80, 'name': 'Crime'}],
        'credits': {
            'crew': [
                {'job': 'Producer', 'name': 'Christophe Rossignon'},
                {'job': 'Director', 'name': 'Mathieu Kassovitz'},
            ],
        },
        'videos': {
            'results': [
                {'site': 'YouTube', 'type': 'Teaser', 'key': 'teaser1', 'official': True, 'iso_639_1': 'en'},
                {'site': 'YouTube', 'type': 'Trailer', 'key': 'abcDEF123_-', 'official': True, 'iso_639_1': 'en'},
            ],
        },
    }


def test_converter_detalhe_tmdb_extrai_campos_generos_diretor_e_trailer():
    dados, generos = importar_filmes.converter_detalhe_tmdb(_detalhe())

    assert dados['tmdb_id'] == 406
    assert dados['imdb_id'] == 'tt0113247'
    assert dados['titulo_ingles'] == 'La Haine'
    assert dados['titulo_original'] == 'La Haine'
    assert dados['duracao_minutos'] == 98
    assert dados['diretor'] == 'Mathieu Kassovitz'
    assert dados['idioma_original'] == 'fr'
    assert dados['status_filme'] == 'lancado'
    assert dados['nota_fonte'] == Decimal('8.1')
    assert dados['poster_url'] == 'https://image.tmdb.org/t/p/w500/poster.jpg'
    assert dados['banner_url'] == 'https://image.tmdb.org/t/p/w1280/backdrop.jpg'
    assert dados['trailer_url'] == 'https://www.youtube.com/watch?v=abcDEF123_-'
    assert dados['colecao_tmdb_id'] == 999
    assert dados['adulto'] is False
    assert generos == ['Drama', 'Crime']


def test_converter_detalhe_tmdb_ignora_nota_sem_votos_e_imdb_invalido():
    det = _detalhe()
    det['vote_count'] = 0
    det['imdb_id'] = 'invalido'
    det['status'] = 'In Production'
    det['videos'] = {'results': [{'site': 'YouTube', 'type': 'Trailer', 'key': 'bad key!', 'official': True}]}

    dados, _ = importar_filmes.converter_detalhe_tmdb(det)

    assert dados['nota_fonte'] is None
    assert dados['imdb_id'] is None
    assert dados['status_filme'] == 'em_producao'
    assert dados['trailer_url'] is None


def test_ocultar_segredos_mascara_tmdb_access_token(monkeypatch):
    monkeypatch.setenv('TMDB_ACCESS_TOKEN', 'eyJ.segredo-tmdb.123')
    assert ocultar_segredos('Bearer eyJ.segredo-tmdb.123 falhou') == 'Bearer *** falhou'


def test_baixar_ids_exportacao_filtra_adulto_video_e_ordena_por_popularidade():
    linhas = [
        json.dumps({'id': 1, 'original_title': 'Adulto', 'adult': True, 'video': False, 'popularity': 999.0}),
        json.dumps({'id': 2, 'original_title': 'Video', 'adult': False, 'video': True, 'popularity': 888.0}),
        json.dumps({'id': 3, 'original_title': 'Menor', 'adult': False, 'video': False, 'popularity': 10.5}),
        json.dumps({'id': 4, 'original_title': 'Maior', 'adult': False, 'video': False, 'popularity': 75.2}),
    ]
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb') as gz:
        gz.write(('\n'.join(linhas) + '\n').encode('utf-8'))
    conteudo = buf.getvalue()

    chamadas: list[str] = []

    class Resp:
        def __init__(self, status_code: int, content: bytes = b''):
            self.status_code = status_code
            self.content = content

        def raise_for_status(self):
            if self.status_code >= 400:
                raise RuntimeError(f'HTTP {self.status_code}')

    class SessaoFalsa:
        def get(self, url, timeout=30):
            chamadas.append(url)
            if '12_15_2026' in url:
                return Resp(404)
            return Resp(200, conteudo)

    ids = importar_filmes.baixar_ids_exportacao(date(2026, 12, 15), sessao=SessaoFalsa())

    assert ids == [4, 3]
    assert len(chamadas) == 2
    assert chamadas[0].endswith('movie_ids_12_15_2026.json.gz')
    assert chamadas[1].endswith('movie_ids_12_14_2026.json.gz')


def test_importar_filmes_pula_sem_token(monkeypatch):
    monkeypatch.setenv('TMDB_ACCESS_TOKEN', '')
    monkeypatch.setattr(importar_filmes, 'TMDB_ACCESS_TOKEN', '')

    stats = importar_filmes.importar_filmes(paginas=1, paginas_atualizacao=1)

    assert stats.pulado == 'TMDB_ACCESS_TOKEN ausente'
    assert stats.sucessos == 0


def test_importar_filmes_duas_passadas_pula_invalidos_e_avanca_cursores(monkeypatch):
    monkeypatch.setenv('TMDB_ACCESS_TOKEN', 'token-teste')

    estado_cursor = {'proxima_pagina': 1, 'atualizacao_pagina': 1}
    salvos: list[int] = []

    monkeypatch.setattr(
        cursor, 'iniciar', lambda tipo, do_inicio=False: 1 if do_inicio else estado_cursor['proxima_pagina'],
    )
    monkeypatch.setattr(cursor, 'gravar', lambda tipo, p: estado_cursor.__setitem__('proxima_pagina', p))
    monkeypatch.setattr(cursor, 'ler_anilist', lambda tipo: {'atualizacao_pagina': estado_cursor['atualizacao_pagina']})
    monkeypatch.setattr(
        cursor, 'gravar_atualizacao', lambda tipo, p: estado_cursor.__setitem__('atualizacao_pagina', p),
    )
    monkeypatch.setattr(importar_filmes, 'autocommit', lambda: nullcontext(object()))

    def fake_salvar(dados, generos, t=None):
        ja = dados['tmdb_id'] in salvos
        salvos.append(dados['tmdb_id'])
        return {'id_midia': f"MID-{dados['tmdb_id']}", 'ja_existia': ja}

    monkeypatch.setattr(importar_filmes, 'salvar_filme', fake_salvar)

    detalhes = {
        10: _detalhe(10, title='Valid One'),
        11: _detalhe(11, title='No Poster', poster_path=None),
        12: _detalhe(12, title='No Date', release_date=''),
        13: _detalhe(13, title='Adult', adult=True),
        20: _detalhe(20, title='Popular One'),
    }

    stats = importar_filmes.importar_filmes(
        paginas=1,
        paginas_atualizacao=1,
        workers=1,
        buscar_export=lambda: [10, 11, 12, 13],
        buscar_detalhe=lambda mid, limiter=None: detalhes.get(mid),
        buscar_populares=lambda pagina, limiter=None: {
            'total_pages': 10,
            'results': [
                {'id': 20, 'adult': False, 'poster_path': '/p.jpg', 'release_date': '2025-01-01'},
                {'id': 21, 'adult': False, 'poster_path': None, 'release_date': '2025-01-01'},
            ],
        },
    )

    assert salvos == [10, 20]
    assert stats.sucessos == 2
    assert stats.pulados == 4  # 3 no export + 1 no discover
    assert stats.falhas == 0
    assert stats.paginas_com_falha == []
    # Export chegou ao fim (4 < 20) -> voltou para 1; populares avançou 1 -> 2.
    assert estado_cursor['proxima_pagina'] == 1
    assert estado_cursor['atualizacao_pagina'] == 2


def test_importar_filmes_nao_avanca_cursor_quando_pagina_falha(monkeypatch):
    monkeypatch.setenv('TMDB_ACCESS_TOKEN', 'token-teste')

    estado_cursor = {'atualizacao_pagina': 5}
    monkeypatch.setattr(cursor, 'ler_anilist', lambda tipo: {'atualizacao_pagina': estado_cursor['atualizacao_pagina']})
    monkeypatch.setattr(
        cursor, 'gravar_atualizacao', lambda tipo, p: estado_cursor.__setitem__('atualizacao_pagina', p),
    )

    def quebrar(pagina, limiter=None):
        raise RuntimeError('TMDB fora do ar')

    stats = importar_filmes.importar_filmes(
        paginas=0,
        paginas_atualizacao=2,
        workers=1,
        buscar_populares=quebrar,
    )

    assert stats.paginas_com_falha == [5]
    assert estado_cursor['atualizacao_pagina'] == 5
