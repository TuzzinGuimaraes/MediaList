"""Filtro de conteúdo adulto/sexual no Início (trending, populares, GET /midias?excluir_adulto=true)
e propagação de gêneros bloqueados (`Ecchi`, `Hentai`, `Erotica`) em Sugestões e Relações.

Roda contra PostgreSQL real (`TEST_DATABASE_URL`); sem ela, pula.
"""
from __future__ import annotations

import os
import uuid

import pytest

import banco
from importacao.db import (
    salvar_anime,
    salvar_filme,
    salvar_jogo,
    salvar_livro,
    salvar_manga,
    salvar_serie,
)

from .helpers import criar_usuario

TEST_DATABASE_URL = os.getenv('TEST_DATABASE_URL')

pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL, reason='TEST_DATABASE_URL ausente: sem PostgreSQL para filtro adulto'
)


def _chave_int() -> int:
    return 900_000_000 + (uuid.uuid4().int % 90_000_000)


def _slug(prefixo: str) -> str:
    return f'{prefixo}-{uuid.uuid4().hex[:8]}'


def _criar(criados, salvar, dados, generos=()):
    res = salvar(dados, list(generos))
    criados['midias'].append(res['id_midia'])
    return res['id_midia']


def _adicionar_na_lista(id_usuario: str, id_midia: str, status: str):
    banco.executar(
        'INSERT INTO lista_usuarios (id_usuario, id_midia, status_consumo) VALUES (%s, %s, %s)',
        (id_usuario, id_midia, status),
    )


def test_excluir_adulto_filtra_os_seis_tipos_e_mantem_busca_completa(client, pg):
    tag = f'FLT-{uuid.uuid4().hex[:6]}'
    anime_ok = _criar(pg, salvar_anime, {
        'titulo_original': f'{tag} Anime Ok', 'nota_fonte': 9.9, 'status_anime': 'finalizado',
        'anilist_id': _chave_int(),
    }, ['Ação'])
    anime_18 = _criar(pg, salvar_anime, {
        'titulo_original': f'{tag} Anime Hentai', 'nota_fonte': 10.0, 'status_anime': 'finalizado',
        'classificacao_etaria': '18', 'anilist_id': _chave_int(),
    }, ['Hentai'])
    anime_ecchi = _criar(pg, salvar_anime, {
        'titulo_original': f'{tag} Anime Ecchi', 'nota_fonte': 10.0, 'status_anime': 'finalizado',
        'anilist_id': _chave_int(),
    }, ['Comédia', 'Ecchi'])

    manga_ok = _criar(pg, salvar_manga, {
        'titulo_original': f'{tag} Manga Ok', 'nota_fonte': 9.9, 'status_manga': 'finalizado',
        'adulto': False, 'anilist_id': _chave_int(),
    }, ['Drama'])
    manga_adulto = _criar(pg, salvar_manga, {
        'titulo_original': f'{tag} Manga Adulto', 'nota_fonte': 10.0, 'status_manga': 'finalizado',
        'adulto': True, 'anilist_id': _chave_int(),
    })
    manga_erotica = _criar(pg, salvar_manga, {
        'titulo_original': f'{tag} Manga Erotica', 'nota_fonte': 10.0, 'status_manga': 'finalizado',
        'adulto': False, 'anilist_id': _chave_int(),
    }, ['Erotica'])

    jogo_mature = _criar(pg, salvar_jogo, {
        'titulo_original': f'{tag} Jogo Mature', 'nota_fonte': 9.9, 'status_jogo': 'lancado',
        'modo_jogo': 'single', 'classificacao': 'ESRB: Mature', 'adulto': False, 'rawg_slug': _slug('mature'),
    }, ['RPG'])
    jogo_ao = _criar(pg, salvar_jogo, {
        'titulo_original': f'{tag} Jogo AO', 'nota_fonte': 10.0, 'status_jogo': 'lancado',
        'modo_jogo': 'single', 'classificacao': 'ESRB: Adults Only', 'adulto': False, 'rawg_slug': _slug('ao'),
    }, ['Ação'])
    jogo_nsfw = _criar(pg, salvar_jogo, {
        'titulo_original': f'{tag} Jogo NSFW', 'nota_fonte': 10.0, 'status_jogo': 'lancado',
        'modo_jogo': 'single', 'adulto': True, 'rawg_slug': _slug('nsfw'),
    }, ['Indie'])

    filme_ok = _criar(pg, salvar_filme, {
        'titulo_original': f'{tag} Filme Ok', 'nota_fonte': 9.9, 'status_filme': 'lancado',
        'adulto': False, 'tmdb_id': _chave_int(),
    }, ['Drama'])
    filme_adulto = _criar(pg, salvar_filme, {
        'titulo_original': f'{tag} Filme Adulto', 'nota_fonte': 10.0, 'status_filme': 'lancado',
        'adulto': True, 'tmdb_id': _chave_int(),
    }, ['Drama'])

    serie_ok = _criar(pg, salvar_serie, {
        'titulo_original': f'{tag} Serie Ok', 'nota_fonte': 9.9, 'status_serie': 'finalizado',
        'adulto': False, 'tmdb_id': _chave_int(),
    }, ['Drama'])
    serie_adulta = _criar(pg, salvar_serie, {
        'titulo_original': f'{tag} Serie Adulta', 'nota_fonte': 10.0, 'status_serie': 'finalizado',
        'adulto': True, 'tmdb_id': _chave_int(),
    }, ['Drama'])

    livro_ok = _criar(pg, salvar_livro, {
        'titulo_original': f'{tag} Livro Ok', 'nota_fonte': 9.9, 'status_livro': 'publicado',
        'adulto': False, 'openlibrary_key': f'OL{_chave_int()}W',
    }, ['Ficção'])
    livro_adulto = _criar(pg, salvar_livro, {
        'titulo_original': f'{tag} Livro Adulto', 'nota_fonte': 10.0, 'status_livro': 'publicado',
        'adulto': True, 'openlibrary_key': f'OL{_chave_int()}W',
    }, ['Romance'])

    permitidas = {anime_ok, manga_ok, jogo_mature, filme_ok, serie_ok, livro_ok}
    bloqueadas = {
        anime_18, anime_ecchi, manga_adulto, manga_erotica,
        jogo_ao, jogo_nsfw, filme_adulto, serie_adulta, livro_adulto,
    }

    # Explorar/Busca (padrão sem excluir_adulto): devolve todas as 15 obras.
    completa = client.get(f'/api/midias?busca={tag}&por_pagina=50')
    assert completa.status_code == 200
    ids_completa = {m['id_midia'] for m in completa.get_json()['itens']}
    assert ids_completa == permitidas | bloqueadas
    assert completa.get_json()['total'] == len(permitidas | bloqueadas)

    # Início (`excluir_adulto=true`): oculta todas as 9 bloqueadas e mantém as 6 permitidas (incl. ESRB Mature).
    filtrada = client.get(f'/api/midias?busca={tag}&excluir_adulto=true&por_pagina=50')
    assert filtrada.status_code == 200
    ids_filtrada = {m['id_midia'] for m in filtrada.get_json()['itens']}
    assert ids_filtrada == permitidas
    assert filtrada.get_json()['total'] == len(permitidas)


def test_trending_e_populares_ocultam_ecchi_e_obras_adultas(client, pg):
    anime_ok = _criar(pg, salvar_anime, {
        'titulo_original': f'Ok {uuid.uuid4().hex[:6]}', 'nota_fonte': 9.9, 'status_anime': 'finalizado',
        'anilist_id': _chave_int(),
    }, ['Aventura'])
    anime_ecchi = _criar(pg, salvar_anime, {
        'titulo_original': f'Ecchi {uuid.uuid4().hex[:6]}', 'nota_fonte': 10.0, 'status_anime': 'finalizado',
        'anilist_id': _chave_int(),
    }, ['Ecchi'])
    anime_18 = _criar(pg, salvar_anime, {
        'titulo_original': f'Hentai {uuid.uuid4().hex[:6]}', 'nota_fonte': 10.0, 'status_anime': 'finalizado',
        'classificacao_etaria': '18', 'anilist_id': _chave_int(),
    }, ['Hentai'])
    serie_adulta = _criar(pg, salvar_serie, {
        'titulo_original': f'Serie Adulta {uuid.uuid4().hex[:6]}', 'nota_fonte': 10.0, 'status_serie': 'finalizado',
        'adulto': True, 'tmdb_id': _chave_int(),
    }, ['Drama'])
    livro_adulto = _criar(pg, salvar_livro, {
        'titulo_original': f'Livro Adulto {uuid.uuid4().hex[:6]}', 'nota_fonte': 10.0, 'status_livro': 'publicado',
        'adulto': True, 'openlibrary_key': f'OL{_chave_int()}W',
    }, ['Romance'])

    # Trending de anime, série e livro nunca traz as bloqueadas.
    def ids_trending(tipo: str) -> set[str]:
        return {m['id_midia'] for m in client.get(f'/api/midias/trending?tipo={tipo}&limite=50').get_json()['midias']}

    trending_anime = ids_trending('anime')
    assert anime_ok in trending_anime
    assert anime_ecchi not in trending_anime
    assert anime_18 not in trending_anime

    assert serie_adulta not in ids_trending('serie')
    assert livro_adulto not in ids_trending('livro')

    # Populares: adiciona muitos usuários no anime Ecchi e no anime Ok para ambos disputarem o Top 20.
    for _ in range(5):
        u = criar_usuario(pg)
        _adicionar_na_lista(u, anime_ecchi, 'assistindo')
        _adicionar_na_lista(u, anime_ok, 'assistindo')

    populares = {m['id_midia'] for m in client.get('/api/midias/populares?tipo=anime').get_json()['midias']}
    assert anime_ecchi not in populares
    assert anime_18 not in populares
    assert anime_ok in populares


def test_sugestoes_e_relacoes_ocultam_ecchi(client, pg, make_token):
    id_semente = _chave_int()
    id_ok = _chave_int()
    id_ecchi = _chave_int()

    semente = _criar(pg, salvar_anime, {
        'titulo_original': f'Semente {uuid.uuid4().hex[:6]}', 'nota_fonte': 8.5, 'status_anime': 'finalizado',
        'anilist_id': id_semente,
    }, ['Ação'])
    ok = _criar(pg, salvar_anime, {
        'titulo_original': f'RecOk {uuid.uuid4().hex[:6]}', 'nota_fonte': 8.5, 'status_anime': 'finalizado',
        'anilist_id': id_ok,
    }, ['Ação'])
    ecchi = _criar(pg, salvar_anime, {
        'titulo_original': f'RecEcchi {uuid.uuid4().hex[:6]}', 'nota_fonte': 10.0, 'status_anime': 'finalizado',
        'anilist_id': id_ecchi,
    }, ['Ecchi'])

    banco.executar(
        'INSERT INTO recomendacoes_midia (id_midia, tipo_destino, destino_anilist_id, rating, adulto) '
        "VALUES (%s, 'anime', %s, 90, false), (%s, 'anime', %s, 100, false)",
        (semente, id_ok, semente, id_ecchi),
    )
    banco.executar(
        'INSERT INTO relacoes_midia '
        '(id_midia, relacao, fonte, tipo_destino, destino_anilist_id, titulo, adulto) '
        "VALUES (%s, 'SEQUEL', 'AniList', 'anime', %s, 'Ok', false), "
        "(%s, 'SIDE_STORY', 'AniList', 'anime', %s, 'Ecchi', false)",
        (semente, id_ok, semente, id_ecchi),
    )

    u = criar_usuario(pg)
    banco.executar(
        "INSERT INTO lista_usuarios (id_usuario, id_midia, status_consumo, nota_usuario) "
        "VALUES (%s, %s, 'completo', 9.5)",
        (u, semente),
    )

    sug = client.get('/api/sugestoes?tipo=anime', headers={'Authorization': f'Bearer {make_token(u)}'})
    assert sug.status_code == 200
    ids_sug = {s['id_midia'] for s in sug.get_json()['sugestoes']}
    assert ecchi not in ids_sug

    rel = client.get(f'/api/midias/{semente}/relacoes')
    assert rel.status_code == 200
    ids_rel = {r['id_midia'] for r in rel.get_json()['relacoes']}
    assert ok in ids_rel
    assert ecchi not in ids_rel
