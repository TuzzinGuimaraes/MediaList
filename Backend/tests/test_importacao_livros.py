"""Testes unitários do importador de livros do Open Library (spec `livros`, ADR 0018)."""
from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from importacao import importar_livros


def _doc_livro(**sobrescrever):
    base = {
        'key': '/works/OL17930368W',
        'title': 'Atomic Habits',
        'author_name': ['James Clear'],
        'first_publish_year': 2016,
        'number_of_pages_median': 322,
        'cover_i': 12539702,
        'isbn': ['0735211299', '978-0-593-20709-3', 'ISBN 22'],
        'subject': [
            'Habit breaking',
            'Psychology',
            'BUSINESS & ECONOMICS / Organizational Behavior',
            'SELF-HELP / Personal Growth',
            'Nonfiction',
            'New York Times bestseller',
        ],
        'ratings_average': 3.966,
        'ratings_count': 1531,
        'readinglog_count': 68058,
    }
    base.update(sobrescrever)
    return base


def test_converter_obra_openlibrary_mapeia_campos_nota_e_generos():
    obra = {'description': {'type': '/type/text', 'value': 'Tiny changes, remarkable results.'}}
    dados, generos = importar_livros.converter_obra_openlibrary(_doc_livro(), obra)

    assert dados['openlibrary_key'] == 'OL17930368W'
    assert dados['titulo_ingles'] == 'Atomic Habits'
    assert dados['titulo_original'] == 'Atomic Habits'
    assert dados['sinopse'] == 'Tiny changes, remarkable results.'
    assert dados['data_lancamento'] == '2016-01-01'
    assert dados['numero_paginas'] == 322
    assert dados['autor'] == 'James Clear'
    assert dados['isbn13'] == '9780593207093'
    assert dados['poster_url'] == 'https://covers.openlibrary.org/b/id/12539702-L.jpg'
    assert dados['nota_fonte'] == Decimal('7.9')
    assert dados['popularidade_fonte'] == 68058.0
    assert dados['status_livro'] == 'publicado'
    assert 'Desenvolvimento Pessoal' in generos
    assert 'Psicologia' in generos
    assert 'Negócios' in generos
    assert 'Não-ficção' in generos
    assert 'Ficção' not in generos
    assert 'New York Times bestseller' not in generos


def test_mapear_generos_ficcao_geral_vs_nao_ficcao():
    assert importar_livros.mapear_generos(['Literary Fiction']) == ['Ficção']
    assert importar_livros.mapear_generos(['Nonfiction']) == ['Não-ficção']
    assert importar_livros.mapear_generos(['Juvenile Non Fiction']) == ['Infantil', 'Não-ficção']
    assert importar_livros.mapear_generos(['Science Fiction']) == ['Ficção Científica']
    # Falsos positivos de substring não devem casar gênero.
    assert importar_livros.mapear_generos(['Newbery Award', 'Software', 'Social interaction', 'Habitat']) == []


def test_converter_sinopse_como_string_simples():
    dados, _ = importar_livros.converter_obra_openlibrary(_doc_livro(), {'description': 'Resumo em texto puro.'})
    assert dados['sinopse'] == 'Resumo em texto puro.'
    assert dados['adulto'] is False


@pytest.mark.parametrize(
    ('subjects', 'esperado'),
    [
        (['Erotica', 'Romance'], True),
        (['Erotic fiction'], True),
        (['Pornography'], True),
        (['Hentai'], True),
        (['Adult fiction', 'Romance'], False),
        (['Fantasy', 'Adventure'], False),
    ],
)
def test_eh_livro_adulto_detecta_subjects_eroticos_sem_falso_positivo(subjects, esperado):
    dados, _ = importar_livros.converter_obra_openlibrary(_doc_livro(subject=subjects))
    assert dados['adulto'] is esperado


@pytest.mark.parametrize(
    'sobrescrever',
    [
        {'key': '/books/OL1M'},
        {'title': ''},
        {'cover_i': None},
        {'cover_i': True},
        {'first_publish_year': None},
        {'first_publish_year': True},
        {'author_name': []},
    ],
)
def test_elegivel_em_lote_descarta_incompletos(sobrescrever):
    assert importar_livros.elegivel_em_lote(_doc_livro(**sobrescrever)) is False


def test_importar_livros_pagina_com_cursor_e_pula_inelegiveis(monkeypatch):
    @contextmanager
    def _fake_autocommit():
        yield MagicMock()

    monkeypatch.setattr(importar_livros, 'autocommit', _fake_autocommit)
    gravados = []
    monkeypatch.setattr(
        importar_livros,
        'processar_e_inserir_livro',
        lambda doc, obra=None, t=None: (gravados.append((doc['key'], obra)), {'id_midia': 'm', 'ja_existia': False})[1],
    )
    cursor_salvo = []
    monkeypatch.setattr(importar_livros.cursor, 'iniciar', lambda tipo, do_inicio=False: 1)
    monkeypatch.setattr(importar_livros.cursor, 'gravar', lambda tipo, p: cursor_salvo.append((tipo, p)))

    stats = importar_livros.importar_livros(
        paginas=1,
        workers=1,
        buscar_pagina=lambda pagina, limiter=None: {
            'numFound': 100,
            'docs': [_doc_livro(), _doc_livro(key='/works/OL2W', cover_i=None)],
        },
        buscar_obra=lambda olid, limiter=None: {'description': f'Sinopse {olid}'},
    )

    assert len(gravados) == 1
    assert gravados[0] == ('/works/OL17930368W', {'description': 'Sinopse OL17930368W'})
    assert stats.sucessos == 1
    assert stats.pulados == 1
    assert stats.paginas_com_falha == []
    assert cursor_salvo == [('livro', 2)]


def test_importar_livros_falha_hidratacao_salva_sem_sinopse_e_falha_pagina_preserva_cursor(monkeypatch):
    @contextmanager
    def _fake_autocommit():
        yield MagicMock()

    monkeypatch.setattr(importar_livros, 'autocommit', _fake_autocommit)
    gravados = []
    monkeypatch.setattr(
        importar_livros,
        'processar_e_inserir_livro',
        lambda doc, obra=None, t=None: (gravados.append(obra), {'id_midia': 'm', 'ja_existia': False})[1],
    )
    cursor_salvo = []
    monkeypatch.setattr(importar_livros.cursor, 'iniciar', lambda tipo, do_inicio=False: 3)
    monkeypatch.setattr(importar_livros.cursor, 'gravar', lambda tipo, p: cursor_salvo.append((tipo, p)))

    def _pagina(pagina, limiter=None):
        if pagina == 4:
            raise RuntimeError('Open Library indisponível')
        return {'numFound': 100, 'docs': [_doc_livro()]}

    stats = importar_livros.importar_livros(
        paginas=2,
        workers=1,
        buscar_pagina=_pagina,
        buscar_obra=lambda olid, limiter=None: (_ for _ in ()).throw(RuntimeError('timeout obra')),
    )

    assert gravados == [None]
    assert stats.sucessos == 1
    assert stats.paginas_com_falha == [4]
    assert cursor_salvo == [('livro', 4)]
