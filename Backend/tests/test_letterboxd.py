"""Testes da integração Letterboxd via arquivo `.zip` oficial (spec `filmes`, ADR 0016)."""
from __future__ import annotations

import io
import zipfile
from datetime import date

import pytest

from integracoes import aplicar, letterboxd, mapeamento, servico, vinculos
from integracoes.plataforma import ItemDeOrigem
from schemas.estado_consumo import CONCLUIDO, PLANEJADO


def _zip_de(arquivos: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for nome, conteudo in arquivos.items():
            zf.writestr(nome, conteudo.encode('utf-8'))
    return buf.getvalue()


@pytest.mark.parametrize('entrada, esperado', [
    ('0.5', 1.0),
    ('2.5', 5.0),
    ('4', 8.0),
    ('4.5', 9.0),
    ('5.0', 10.0),
    ('', None),
    ('0', None),
    ('5.5', None),
    ('abc', None),
])
def test_nota_letterboxd_converte_meia_estrela_para_escala_0_a_10(entrada, esperado):
    assert mapeamento.nota_letterboxd(entrada) == esperado


def test_extrair_filmes_do_zip_mescla_csvs_e_ignora_likes_e_reviews():
    conteudo = _zip_de({
        'watched.csv': (
            'Date,Name,Year,Letterboxd URI\n'
            '2025-01-10,La Haine,1995,https://boxd.it/20Ic\n'
            '2025-02-01,Parasite,2019,https://boxd.it/hG62\n'
        ),
        'ratings.csv': (
            'Date,Name,Year,Letterboxd URI,Rating\n'
            '2025-01-10,La Haine,1995,https://boxd.it/20Ic,4.5\n'
        ),
        'watchlist.csv': (
            'Date,Name,Year,Letterboxd URI\n'
            '2025-03-01,Stalker,1979,https://boxd.it/28a8\n'
            '2025-03-02,La Haine,1995,https://boxd.it/20Ic\n'
        ),
        'diary.csv': (
            'Date,Name,Year,Letterboxd URI,Rating,Rewatch,Tags,Watched Date\n'
            '2025-01-10,La Haine,1995,https://boxd.it/diary1,4.5,,,2025-01-09\n'
            '2025-06-20,La Haine,1995,https://boxd.it/diary2,5,Yes,,2025-06-19\n'
        ),
        'likes/films.csv': 'Date,Name,Year,Letterboxd URI\n2025-01-10,Ignored Like,2020,https://boxd.it/like1\n',
        'reviews.csv': 'Date,Name,Year,Letterboxd URI,Rating,Rewatch,Tags,Watched Date,Review\n',
    })

    filmes = {f.nome: f for f in letterboxd.extrair_filmes_do_zip(conteudo)}

    assert set(filmes) == {'La Haine', 'Parasite', 'Stalker'}
    lh = filmes['La Haine']
    assert lh.assistido is True
    assert lh.origem_id == 'boxd:20Ic'
    assert lh.link == 'https://boxd.it/20Ic'
    assert lh.nota == 9.0
    assert lh.data_conclusao == '2025-06-19'
    assert lh.rewatches_marcados == 1
    assert lh.entradas_diario == 2

    assert filmes['Stalker'].assistido is False
    assert filmes['Stalker'].watchlist is True


def test_zip_invalido_path_traversal_e_sem_csvs_alvo_sao_recusados():
    with pytest.raises(letterboxd.ArquivoInvalido):
        letterboxd.extrair_filmes_do_zip(b'nao e um zip')

    with pytest.raises(letterboxd.ArquivoInvalido):
        letterboxd.extrair_filmes_do_zip(_zip_de({'../watched.csv': 'Date,Name,Year,Letterboxd URI\n'}))

    with pytest.raises(letterboxd.ArquivoInvalido):
        letterboxd.extrair_filmes_do_zip(_zip_de({'profile.csv': 'Username\nartur\n'}))


def test_zip_bomb_acima_do_limite_descomprimido_e_recusado(monkeypatch):
    monkeypatch.setattr(letterboxd, 'LIMITE_ZIP_DESCOMPRIMIDO', 100)
    grande = _zip_de({'watched.csv': 'Date,Name,Year,Letterboxd URI\n' + ('a' * 500)})

    with pytest.raises(letterboxd.ArquivoGrandeDemais):
        letterboxd.extrair_filmes_do_zip(grande)


def test_escolher_candidato_tmdb_exato_vizinho_e_ambiguo():
    assert letterboxd.escolher_candidato_tmdb('La Haine', 1995, [
        {'id': 406, 'title': 'La Haine', 'original_title': 'La Haine', 'release_date': '1995-05-31', 'adult': False},
    ]) == 406

    # Fallback ±1 ano quando único (estreia em festival vs comercial)
    assert letterboxd.escolher_candidato_tmdb('Anatomy of a Fall', 2023, [
        {
            'id': 915935,
            'title': 'Anatomy of a Fall',
            'original_title': "Anatomie d'une chute",
            'release_date': '2024-01-10',
            'adult': False,
        },
    ]) == 915935

    # Ambíguo (dois filmes com mesmo título e ano) -> None (vai para Não encontrados)
    assert letterboxd.escolher_candidato_tmdb('Duplicate', 2020, [
        {'id': 1, 'title': 'Duplicate', 'original_title': 'Duplicate', 'release_date': '2020-01-01', 'adult': False},
        {'id': 2, 'title': 'Duplicate', 'original_title': 'Duplicate', 'release_date': '2020-08-15', 'adult': False},
    ]) is None


def test_casar_do_zip_local_tmdb_e_orcamento_de_pendentes(monkeypatch):
    monkeypatch.setenv('TMDB_ACCESS_TOKEN', 'token-teste')
    conteudo = _zip_de({
        'watched.csv': (
            'Date,Name,Year,Letterboxd URI\n'
            '2025-01-01,Local Movie,2020,https://boxd.it/loc1\n'
            '2025-01-02,TMDB Movie,2021,https://boxd.it/tmd1\n'
            '2025-01-03,Minisserie TV,2019,https://boxd.it/tv01\n'
        ),
    })

    def local(anos):
        return {('localmovie', 2020): {'MID-LOCAL'}}

    def busca(nome, ano=None, limiter=None):
        if nome == 'TMDB Movie':
            return [{'id': 777, 'title': 'TMDB Movie', 'original_title': 'TMDB Movie', 'release_date': '2021-05-01'}]
        return []

    def detalhe(tmdb_id, limiter=None):
        return {'id': tmdb_id, 'title': 'TMDB Movie', 'original_title': 'TMDB Movie', 'adult': False}

    itens, pendentes = letterboxd.casar_do_zip(
        conteudo, carregar_local=local, buscar_busca=busca, buscar_detalhe=detalhe,
    )
    por_id = {i.origem_id: i for i in itens}

    assert pendentes == 0
    assert por_id['boxd:loc1'].catalogo.fonte == 'midia'
    assert por_id['boxd:loc1'].catalogo.id_fonte == 'MID-LOCAL'
    assert por_id['boxd:tmd1'].catalogo.fonte == 'tmdb'
    assert por_id['boxd:tmd1'].catalogo.id_fonte == '777'
    assert por_id['boxd:tv01'].catalogo is None  # vai para Não encontrados

    # Orçamento zerado: local casa e os 2 ausentes viram pendentes
    itens_p, pendentes_p = letterboxd.casar_do_zip(
        conteudo, carregar_local=local, buscar_busca=busca, buscar_detalhe=detalhe, orcamento_segundos=0.0,
    )
    assert len(itens_p) == 1
    assert pendentes_p == 2


def test_aplicar_filme_respeita_adr_0015_e_recontagem_max():
    hoje = date(2026, 12, 15)
    visto = ItemDeOrigem(
        origem_id='boxd:1', tipo='filme', titulo='La Haine', link='https://boxd.it/1',
        status=CONCLUIDO, nota=9.0, data_conclusao='2025-06-19', recontagem=2,
    )
    watchlist = ItemDeOrigem(
        origem_id='boxd:1', tipo='filme', titulo='La Haine', link='https://boxd.it/1',
        status=PLANEJADO,
    )

    # Novo item
    novo = aplicar.aplicar(None, visto, total=None, hoje=hoje)
    assert novo == aplicar.Mudanca(aplicar.NOVO, {
        'status_consumo': 'assistido',
        'progresso_atual': 0,
        'nota_usuario': 9.0,
        'data_conclusao': '2025-06-19',
        'total_rewatches': 2,
    })

    # Planejado local sobe para assistido e preenche nota/data/recontagem vazias
    atual = {
        'status_consumo': 'planejado', 'progresso_atual': 0, 'nota_usuario': None,
        'data_inicio': None, 'data_conclusao': None, 'total_rewatches': 0,
    }
    subiu = aplicar.aplicar(atual, visto, total=None, hoje=hoje)
    assert subiu.campos['status_consumo'] == 'assistido'
    assert subiu.campos['nota_usuario'] == 9.0
    assert subiu.campos['total_rewatches'] == 2

    # Já assistido local com nota 8 e recontagem 3 nunca regride nem sobrescreve nota/recontagem maior
    ja_assistido = {
        'status_consumo': 'assistido', 'progresso_atual': 0, 'nota_usuario': 8.0,
        'data_inicio': None, 'data_conclusao': '2024-01-01', 'total_rewatches': 3,
    }
    assert aplicar.aplicar(ja_assistido, watchlist, total=None, hoje=hoje) is None
    assert aplicar.aplicar(ja_assistido, visto, total=None, hoje=hoje) is None


def test_vinculos_link_letterboxd():
    assert vinculos.link('letterboxd', 'filme', 'boxd:20Ic') == 'https://boxd.it/20Ic'
    assert vinculos.link('letterboxd', 'filme', 'film:la-haine') == 'https://letterboxd.com/film/la-haine/'


def test_rota_letterboxd_arquivo_devolve_previa_e_recusa_invalido(client, auth_headers, monkeypatch):
    def fake_previa(id_usuario, nome, itens, *, pendentes=0):
        assert nome == 'letterboxd'
        assert pendentes == 3
        return {
            'id_previa': '01950000-0000-7000-8000-000000000001',
            'expira_em': '2026-12-15T20:00:00Z',
            'novos': 2,
            'atualizados': 0,
            'nao_encontrados': [],
            'total_nao_encontrados': 0,
            'pendentes': pendentes,
        }

    monkeypatch.setattr(servico.PLATAFORMAS['letterboxd'], 'itens_do_zip', lambda _b: ([], 3))
    monkeypatch.setattr(servico, 'previa_de_itens', fake_previa)

    resp = client.post(
        '/api/integracoes/letterboxd/arquivo',
        headers=auth_headers,
        data={'arquivo': (io.BytesIO(b'PK...'), 'letterboxd.zip')},
        content_type='multipart/form-data',
    )
    assert resp.status_code == 200
    assert resp.get_json()['pendentes'] == 3
    assert resp.get_json()['novos'] == 2

    # Sem arquivo -> 400
    vazio = client.post('/api/integracoes/letterboxd/arquivo', headers=auth_headers)
    assert vazio.status_code == 400

    # Conectar ou previa direta em plataforma só-arquivo -> 400 claro (não 404 "Conecte antes")
    direto = client.post('/api/integracoes/letterboxd/previa', headers=auth_headers)
    assert direto.status_code == 400


def test_aplicar_filme_nao_grava_data_nem_recontagem_em_item_abandonado():
    hoje = date(2026, 12, 15)
    visto = ItemDeOrigem(
        origem_id='boxd:1', tipo='filme', titulo='La Haine', link='https://boxd.it/1',
        status=CONCLUIDO, nota=9.0, data_conclusao='2025-06-19', recontagem=2,
    )
    abandonado = {
        'status_consumo': 'abandonado', 'progresso_atual': 0, 'nota_usuario': 4.0,
        'data_inicio': None, 'data_conclusao': None, 'total_rewatches': 0,
    }
    assert aplicar.aplicar(abandonado, visto, total=None, hoje=hoje) is None


def test_extrair_preserva_filmes_distintos_com_mesmo_titulo_e_ano_por_uri():
    conteudo = _zip_de({
        'watched.csv': (
            'Date,Name,Year,Letterboxd URI\n'
            '2025-01-01,Same Name,2020,https://boxd.it/uriA\n'
            '2025-01-02,Same Name,2020,https://boxd.it/uriB\n'
        ),
    })
    ids = {f.origem_id for f in letterboxd.extrair_filmes_do_zip(conteudo)}
    assert ids == {'boxd:uriA', 'boxd:uriB'}


def test_busca_tmdb_nao_faz_fallback_vizinho_quando_ano_exato_e_ambiguo():
    chamadas: list[int | None] = []

    def busca(nome, ano=None, limiter=None):
        chamadas.append(ano)
        return [
            {'id': 1, 'title': 'Duplicate', 'original_title': 'Duplicate', 'release_date': '2020-01-01'},
            {'id': 2, 'title': 'Duplicate', 'original_title': 'Duplicate', 'release_date': '2020-09-01'},
        ]

    reg = letterboxd._FilmeExportado(nome='Duplicate', ano=2020, origem_id='boxd:dup', link='https://boxd.it/dup')
    res = letterboxd._buscar_no_tmdb(reg, limiter=letterboxd.RateLimiter(0), buscar_busca=busca)

    assert res is None
    assert chamadas == [2020]  # nunca chamou sem ano (fallback ±1)
