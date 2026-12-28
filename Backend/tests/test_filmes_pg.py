"""Testes de integração em PostgreSQL real para Filmes, Estatísticas e Letterboxd (spec `filmes`, ADR 0016).

Usa TEST_DATABASE_URL; sem ela, pula.
"""
from __future__ import annotations

import io
import random
import uuid
import zipfile
from datetime import date

import pytest

import banco
from importacao import db as importacao_db
from importacao.importar_filmes import processar_e_inserir_filme
from integracoes import letterboxd, servico
from repositories.itens_lista import ItensLista

from .test_contrato_rotas_pg import entrar  # noqa: F401 (fixture)
from .test_repositorios_pg import TEST_DATABASE_URL, _usuario  # noqa: F401 (fixture `pg` no conftest)

pytestmark = pytest.mark.skipif(not TEST_DATABASE_URL, reason='TEST_DATABASE_URL ausente: sem PostgreSQL')


def _zip_de(arquivos: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for nome, conteudo in arquivos.items():
            zf.writestr(nome, conteudo.encode('utf-8'))
    return buf.getvalue()


def _detalhe_tmdb(tmdb_id: int, titulo: str, *, duracao: int = 120, ano: int = 1995, diretor: str = 'Dir') -> dict:
    return {
        'id': tmdb_id,
        'title': titulo,
        'original_title': titulo,
        'original_language': 'fr',
        'overview': 'Sinopse teste.',
        'release_date': f'{ano}-05-31',
        'runtime': duracao,
        'status': 'Released',
        'adult': False,
        'popularity': 50.0,
        'vote_average': 8.2,
        'vote_count': 1000,
        'poster_path': '/poster.jpg',
        'backdrop_path': '/backdrop.jpg',
        'imdb_id': f'tt{tmdb_id:07d}',
        'belongs_to_collection': {'id': 700, 'name': 'Col'},
        'genres': [{'id': 18, 'name': 'Drama'}],
        'credits': {'crew': [{'job': 'Director', 'name': diretor}]},
        'videos': {'results': [{'site': 'YouTube', 'type': 'Trailer', 'key': 'abc123', 'official': True}]},
    }


def test_importar_filme_estatisticas_horas_assistidas_e_filtro_diretor(client, pg, entrar):  # noqa: F811
    tmdb_id = random.randint(10**7, 10**8)
    diretor = f'Diretor {uuid.uuid4().hex[:8]}'
    titulo = f'Filme PG {uuid.uuid4().hex[:8]}'

    primeiro = processar_e_inserir_filme(_detalhe_tmdb(tmdb_id, titulo, duracao=120, diretor=diretor))
    pg['midias'].append(primeiro['id_midia'])
    assert primeiro['ja_existia'] is False

    # Reimportação idempotente atualiza sem duplicar
    segundo = processar_e_inserir_filme(_detalhe_tmdb(tmdb_id, titulo, duracao=150, diretor=diretor))
    assert segundo['id_midia'] == primeiro['id_midia']
    assert segundo['ja_existia'] is True

    # Filtro por diretor na rota GET /api/midias
    resp_busca = client.get(f'/api/midias?tipo=filme&diretor={diretor}')
    assert resp_busca.status_code == 200
    itens_busca = resp_busca.get_json()['itens']
    assert [m['id_midia'] for m in itens_busca] == [primeiro['id_midia']]
    assert itens_busca[0]['duracao_minutos'] == 150
    assert itens_busca[0]['origem_nota'] == 'TMDB'

    # Estatísticas: 150 min * (1 + 1 rewatch) = 300 min = 5 horas assistidas
    usuario = _usuario(pg)
    ItensLista().criar_item(usuario, primeiro['id_midia'], {
        'status_consumo': 'assistido',
        'total_rewatches': 1,
        'nota_usuario': 9.0,
    })

    resp_est = client.get('/api/usuario/estatisticas', headers=entrar(usuario))
    assert resp_est.status_code == 200
    linha_filme = next(e for e in resp_est.get_json()['estatisticas'] if e['tipo'] == 'filme')
    assert linha_filme['concluidos'] == 1
    assert linha_filme['progresso_total_consumido'] == 5


def test_letterboxd_previa_confirmar_sem_data_e_vincular_pos_confirmacao(pg, monkeypatch):
    usuario = _usuario(pg)
    tmdb_local = random.randint(10**7, 10**8)
    tmdb_alvo = random.randint(10**7, 10**8)
    titulo_local = f'Local Film {uuid.uuid4().hex[:8]}'
    titulo_alvo = f'Alvo Vinculo {uuid.uuid4().hex[:8]}'

    m_local = importacao_db.salvar_filme({
        'titulo_original': titulo_local,
        'titulo_ingles': titulo_local,
        'data_lancamento': '2020-05-01',
        'status_filme': 'lancado',
        'duracao_minutos': 110,
        'tmdb_id': tmdb_local,
    }, ['Drama'])
    pg['midias'].append(m_local['id_midia'])

    m_alvo = importacao_db.salvar_filme({
        'titulo_original': titulo_alvo,
        'titulo_ingles': titulo_alvo,
        'data_lancamento': '2019-03-01',
        'status_filme': 'lancado',
        'duracao_minutos': 95,
        'tmdb_id': tmdb_alvo,
    }, ['Drama'])
    pg['midias'].append(m_alvo['id_midia'])

    conteudo = _zip_de({
        'watched.csv': (
            'Date,Name,Year,Letterboxd URI\n'
            f'2025-01-10,{titulo_local},2020,https://boxd.it/loc{tmdb_local}\n'
            f'2025-02-01,Nao Achado {tmdb_alvo},2019,https://boxd.it/nf{tmdb_alvo}\n'
        ),
        'ratings.csv': (
            'Date,Name,Year,Letterboxd URI,Rating\n'
            f'2025-01-10,{titulo_local},2020,https://boxd.it/loc{tmdb_local},4.5\n'
        ),
    })

    monkeypatch.setenv('TMDB_ACCESS_TOKEN', '')
    itens, pendentes = letterboxd.casar_do_zip(conteudo)
    assert pendentes == 0

    previa = servico.previa_de_itens(usuario, 'letterboxd', itens, pendentes=pendentes)
    assert previa['novos'] == 1
    assert previa['total_nao_encontrados'] == 1

    confirmado = servico.confirmar(usuario, previa['id_previa'], hoje=date(2026, 12, 15))
    assert confirmado is not None
    assert confirmado['novos'] == 1
    assert confirmado['total_nao_encontrados'] == 1

    # watched.csv sem diary.csv não deve inventar data_conclusao = hoje!
    item_gravado = banco.consultar_um(
        'SELECT status_consumo, nota_usuario, data_conclusao FROM lista_usuarios '
        'WHERE id_usuario = %s AND id_midia = %s',
        (usuario, m_local['id_midia']),
    )
    assert item_gravado['status_consumo'] == 'assistido'
    assert float(item_gravado['nota_usuario']) == 9.0
    assert item_gravado['data_conclusao'] is None

    # Pós-confirmação: Vincular o Não encontrado funciona usando ultimo_resultado persistido!
    origem_nf = f'boxd:nf{tmdb_alvo}'
    vinculado = servico.vincular(usuario, 'letterboxd', origem_nf, m_alvo['id_midia'], hoje=date(2026, 12, 15))
    assert vinculado['novos'] == 1
    assert vinculado['id_midia'] == m_alvo['id_midia']

    # Limpa o vínculo global criado no banco de teste
    banco.executar('DELETE FROM vinculos_origem WHERE id = %s', (vinculado['id_vinculo'],))
