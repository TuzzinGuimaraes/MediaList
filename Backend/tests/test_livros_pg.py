"""Testes de integração em PostgreSQL real para Livros (spec `livros`, ADR 0018).

Usa TEST_DATABASE_URL; sem ela, pula.
"""
from __future__ import annotations

import random
import uuid

import pytest

from importacao.importar_livros import processar_e_inserir_livro
from repositories.itens_lista import ItensLista

from .test_contrato_rotas_pg import entrar  # noqa: F401 (fixture)
from .test_repositorios_pg import TEST_DATABASE_URL, _usuario  # noqa: F401 (fixture `pg` no conftest)

pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason='TEST_DATABASE_URL ausente: sem PostgreSQL')


def _doc_openlibrary(olid_num: int, titulo: str, *, autor: str = 'Autor PG', paginas: int = 320) -> dict:
    return {
        'key': f'/works/OL{olid_num}W',
        'title': titulo,
        'author_name': [autor],
        'first_publish_year': 2020,
        'number_of_pages_median': paginas,
        'cover_i': 12539702,
        'isbn': [f'978{olid_num:010d}'[:13]],
        'subject': ['Science Fiction', 'Philosophy'],
        'ratings_average': 4.25,
        'ratings_count': 200,
        'readinglog_count': 4500,
    }


def test_importar_livro_filtro_autor_e_estatisticas_paginas(client, pg, entrar):  # noqa: F811
    olid_num = random.randint(10**7, 10**8)
    autor = f'Autor {uuid.uuid4().hex[:8]}'
    titulo = f'Livro PG {uuid.uuid4().hex[:8]}'

    primeiro = processar_e_inserir_livro(
        _doc_openlibrary(olid_num, titulo, autor=autor, paginas=320),
        {'description': 'Sinopse do livro.'},
    )
    pg['midias'].append(primeiro['id_midia'])
    assert primeiro['ja_existia'] is False

    # Reimportação idempotente atualiza sem duplicar
    segundo = processar_e_inserir_livro(
        _doc_openlibrary(olid_num, titulo, autor=autor, paginas=350),
        {'description': 'Sinopse atualizada.'},
    )
    assert segundo['id_midia'] == primeiro['id_midia']
    assert segundo['ja_existia'] is True

    # Filtro por autor em GET /api/midias
    resp_busca = client.get(f'/api/midias?tipo=livro&autor={autor}')
    assert resp_busca.status_code == 200
    itens = resp_busca.get_json()['itens']
    assert [m['id_midia'] for m in itens] == [primeiro['id_midia']]
    assert itens[0]['numero_paginas'] == 350
    assert itens[0]['autor'] == autor
    assert itens[0]['origem_nota'] == 'Open Library'
    assert set(itens[0]['generos_lista']) == {'Ficção Científica', 'Filosofia'}

    # Estatísticas: soma de páginas lidas em `progresso_total_consumido`
    usuario = _usuario(pg)
    ItensLista().criar_item(usuario, primeiro['id_midia'], {
        'status_consumo': 'lendo',
        'progresso_atual': 140,
        'nota_usuario': 8.5,
    })

    resp_est = client.get('/api/usuario/estatisticas', headers=entrar(usuario))
    assert resp_est.status_code == 200
    linha_livro = next(e for e in resp_est.get_json()['estatisticas'] if e['tipo'] == 'livro')
    assert linha_livro['em_andamento'] == 1
    assert linha_livro['progresso_total_consumido'] == 140
