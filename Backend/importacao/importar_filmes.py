"""
Importador de filmes via TMDB API (spec `filmes`, ADR 0016).

Duas passadas com cursor em `importacao_cursor` (`tipo_midia = 'filme'`):
- Crescimento contínuo: lê o Daily ID Export do TMDB (`movie_ids_MM_DD_YYYY.json.gz`),
  filtra `adult=false` e `video=false`, ordena por popularidade decrescente e hidrata
  lotes de 20 filmes por página via `GET /3/movie/{id}?append_to_response=credits,external_ids,videos`.
- Atualização dos populares: rodízio pelas páginas 1–100 de `GET /3/discover/movie?sort_by=popularity.desc`.

Na carga em lote, filmes adultos, sem pôster ou sem data de lançamento são pulados
(contados em `pulados`, não são falha).
"""
from __future__ import annotations

import os
from datetime import date
from typing import Any

from banco import Indisponivel, autocommit
from importacao import cursor
from importacao.config import TMDB_ACCESS_TOKEN
from importacao.db import salvar_filme
from importacao.tmdb import (
    GENERO_MAP_BASE as GENERO_MAP,
)
from importacao.tmdb import (
    HOSTS_DE_IMAGEM_TMDB as HOSTS_DE_IMAGEM_TMDB,
)
from importacao.tmdb import (
    IMAGE_BASE_BANNER,
    IMAGE_BASE_POSTER,
    ITENS_POR_PAGINA,
    PAGINAS_ATUALIZACAO_MAX,
    PAGINAS_ATUALIZACAO_PADRAO,
)
from importacao.tmdb import api_url as _api_url
from importacao.tmdb import baixar_ids_exportacao as _baixar_export
from importacao.tmdb import extrair_imdb_id as _extrair_imdb_id
from importacao.tmdb import extrair_trailer as _extrair_trailer
from importacao.tmdb import headers as _headers
from importacao.tmdb import sessao_thread as _sessao_thread
from importacao.tmdb import url_imagem as _url_imagem
from importacao.utils import (
    ImportStats,
    RateLimiter,
    executar_em_paralelo,
    formatar_data_parcial,
    logger,
    nota_fonte_tmdb,
    registrar_falha_importacao,
    truncar,
)


def token_tmdb() -> str:
    """Token Bearer v4 do TMDB configurado no ambiente ou no config."""
    return (os.getenv('TMDB_ACCESS_TOKEN') or TMDB_ACCESS_TOKEN or '').strip()

STATUS_MAP = {
    'Released': 'lancado',
    'In Production': 'em_producao',
    'Post Production': 'em_producao',
    'Planned': 'anunciado',
    'Rumored': 'anunciado',
    'Canceled': 'cancelado',
}


def _extrair_diretor(credits: Any) -> str | None:
    if not isinstance(credits, dict):
        return None
    crew = credits.get('crew') or []
    nomes = []
    for pessoa in crew:
        if isinstance(pessoa, dict) and pessoa.get('job') == 'Director':
            nome = (pessoa.get('name') or '').strip()
            if nome and nome not in nomes:
                nomes.append(nome)
    return truncar(', '.join(nomes[:3]), 300) if nomes else None


def converter_detalhe_tmdb(detalhe: dict) -> tuple[dict[str, Any], list[str]]:
    """Converte resposta de `GET /3/movie/{id}?append_to_response=credits,external_ids,videos`."""
    tmdb_id = detalhe.get('id')
    if not isinstance(tmdb_id, int) or tmdb_id <= 0:
        raise ValueError(f'tmdb_id inválido: {tmdb_id!r}')

    titulo_ingles = truncar((detalhe.get('title') or '').strip() or None, 300)
    titulo_original = truncar((detalhe.get('original_title') or '').strip() or titulo_ingles or '', 300)
    if not titulo_original:
        raise ValueError(f'Filme TMDB {tmdb_id} sem título')

    duracao = detalhe.get('runtime')
    duracao_minutos = duracao if isinstance(duracao, int) and duracao > 0 else None

    votos = detalhe.get('vote_count') or 0
    nota = nota_fonte_tmdb(detalhe.get('vote_average')) if votos > 0 else None

    pop = detalhe.get('popularity')
    popularidade = float(pop) if isinstance(pop, (int, float)) and pop >= 0 else None

    colecao = detalhe.get('belongs_to_collection')
    colecao_id = colecao.get('id') if isinstance(colecao, dict) and isinstance(colecao.get('id'), int) else None

    idioma = (detalhe.get('original_language') or '').strip().lower() or None
    generos = []
    for g in detalhe.get('genres') or []:
        if isinstance(g, dict) and g.get('name'):
            nome = GENERO_MAP.get(g['name'], g['name'])
            if nome not in generos:
                generos.append(nome)

    dados = {
        'titulo_original': titulo_original,
        'titulo_ingles': titulo_ingles,
        'titulo_romaji': None,
        'sinopse': truncar((detalhe.get('overview') or '').strip() or None, 5000),
        'data_lancamento': formatar_data_parcial((detalhe.get('release_date') or '').strip() or None),
        'nota_fonte': nota,
        'poster_url': _url_imagem(detalhe.get('poster_path'), IMAGE_BASE_POSTER),
        'banner_url': _url_imagem(detalhe.get('backdrop_path'), IMAGE_BASE_BANNER),
        'status_filme': STATUS_MAP.get(str(detalhe.get('status') or ''), 'lancado'),
        'duracao_minutos': duracao_minutos,
        'diretor': _extrair_diretor(detalhe.get('credits')),
        'idioma_original': truncar(idioma, 16),
        'trailer_url': _extrair_trailer(detalhe.get('videos')),
        'adulto': bool(detalhe.get('adult')),
        'popularidade_fonte': popularidade,
        'tmdb_id': tmdb_id,
        'imdb_id': _extrair_imdb_id(detalhe),
        'colecao_tmdb_id': colecao_id,
    }
    return dados, generos


def processar_e_inserir_filme(detalhe: dict, t=None) -> dict:
    """Converte e faz upsert do filme pelo `tmdb_id` (mesma rotina em lote e sob demanda)."""
    dados, generos = converter_detalhe_tmdb(detalhe)
    return salvar_filme(dados, generos, t)


def buscar_detalhe_filme(
    tmdb_id: int,
    *,
    sessao=None,
    limiter: RateLimiter | None = None,
    timeout: float = 15,
) -> dict | None:
    """Busca `GET /3/movie/{id}` com créditos, external_ids e vídeos. None em 404."""
    if limiter:
        limiter.wait()
    http = sessao or _sessao_thread()
    resp = http.get(
        f'{_api_url()}/movie/{tmdb_id}',
        headers=_headers(),
        params={'language': 'en-US', 'append_to_response': 'credits,external_ids,videos'},
        timeout=timeout,
    )
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


def buscar_filmes_tmdb(
    query: str,
    ano: int | None = None,
    *,
    sessao=None,
    limiter: RateLimiter | None = None,
    timeout: float = 10,
) -> list[dict]:
    """Busca filmes no TMDB (`/3/search/movie`) sem conteúdo adulto, para casamento seguro."""
    if limiter:
        limiter.wait()
    http = sessao or _sessao_thread()
    params: dict[str, Any] = {'query': query, 'include_adult': 'false', 'language': 'en-US', 'page': 1}
    if ano is not None:
        params['year'] = ano
    resp = http.get(f'{_api_url()}/search/movie', headers=_headers(), params=params, timeout=timeout)
    resp.raise_for_status()
    return list((resp.json() or {}).get('results') or [])


def buscar_pagina_populares(
    pagina: int,
    *,
    sessao=None,
    limiter: RateLimiter | None = None,
    timeout: float = 15,
) -> dict:
    """Busca uma página de `/3/discover/movie` ordenada por popularidade decrescente."""
    if limiter:
        limiter.wait()
    http = sessao or _sessao_thread()
    resp = http.get(
        f'{_api_url()}/discover/movie',
        headers=_headers(),
        params={
            'sort_by': 'popularity.desc',
            'include_adult': 'false',
            'include_video': 'false',
            'language': 'en-US',
            'page': pagina,
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()


def baixar_ids_exportacao(data_ref: date | None = None, *, sessao=None, timeout: float = 30) -> list[int]:
    """Baixa o Daily ID Export de filmes mais recente (hoje UTC ou até 2 dias antes)."""
    return _baixar_export('movie_ids', data_ref, pular_video=True, sessao=sessao, timeout=timeout)


def _elegivel_em_lote(detalhe: dict) -> bool:
    """Na carga em lote, pula adulto, sem pôster ou sem data de lançamento (como no RAWG)."""
    return (
        not detalhe.get('adult')
        and bool(detalhe.get('poster_path'))
        and bool((detalhe.get('release_date') or '').strip())
    )


def _importar_lote_ids(
    ids: list[int],
    stats: ImportStats,
    *,
    workers: int,
    limiter: RateLimiter,
    buscar_detalhe,
) -> None:
    detalhes: list[dict] = []
    for tmdb_id, detalhe, exc in executar_em_paralelo(ids, lambda mid: buscar_detalhe(mid, limiter=limiter), workers):
        if exc is not None:
            stats.registrar_falha()
            registrar_falha_importacao(
                tipo_midia='filme', origem='TMDB', exc=exc, identificador=tmdb_id, extra={'etapa': 'detalhe'},
            )
            continue
        if detalhe is None or not _elegivel_em_lote(detalhe):
            stats.registrar_pulados(1)
            continue
        detalhes.append(detalhe)

    if not detalhes:
        return

    with autocommit() as t:
        for detalhe in detalhes:
            try:
                resultado = processar_e_inserir_filme(detalhe, t)
                stats.registrar_sucesso(ja_existia=resultado['ja_existia'])
            except Indisponivel:
                raise
            except Exception as exc:
                stats.registrar_falha()
                registrar_falha_importacao(
                    tipo_midia='filme',
                    origem='TMDB',
                    exc=exc,
                    identificador=detalhe.get('id'),
                    titulo=detalhe.get('title') or detalhe.get('original_title'),
                    extra={'etapa': 'salvar'},
                )


def importar_filmes(
    paginas: int = 20,
    paginas_atualizacao: int = PAGINAS_ATUALIZACAO_PADRAO,
    workers: int = 4,
    do_inicio: bool = False,
    *,
    buscar_export=baixar_ids_exportacao,
    buscar_detalhe=buscar_detalhe_filme,
    buscar_populares=buscar_pagina_populares,
) -> ImportStats:
    """Importa filmes do TMDB em duas passadas: crescimento (Daily ID Export) e populares (discover)."""
    stats = ImportStats(tipo_midia='filme', origem='TMDB')
    if not token_tmdb():
        logger.warning('TMDB_ACCESS_TOKEN ausente: pulando importação de filmes.')
        stats.pulado = 'TMDB_ACCESS_TOKEN ausente'
        return stats

    limiter = RateLimiter(0.05)

    # Passada 1: crescimento contínuo via Daily ID Export (sem teto de 10.000).
    if paginas > 0:
        try:
            todos_ids = buscar_export()
        except Exception as exc:
            stats.registrar_falha_pagina(1)
            registrar_falha_importacao(
                tipo_midia='filme', origem='TMDB', exc=exc, identificador='daily-export',
                extra={'etapa': 'daily_export'},
            )
            todos_ids = []

        if todos_ids:
            def paginas_export(inicio: int):
                for passo in range(paginas):
                    pagina = inicio + passo
                    offset = (pagina - 1) * ITENS_POR_PAGINA
                    lote = todos_ids[offset : offset + ITENS_POR_PAGINA]
                    if not lote:
                        yield {'pagina': pagina, 'itens': [], 'erro': None, 'fim': True}
                        return
                    fim = (offset + ITENS_POR_PAGINA) >= len(todos_ids)
                    yield {'pagina': pagina, 'itens': lote, 'erro': None, 'fim': fim}

            cursor.importar_paginas(
                'filme',
                'TMDB',
                stats,
                paginas_export,
                lambda p: _importar_lote_ids(
                    p['itens'], stats, workers=workers, limiter=limiter, buscar_detalhe=buscar_detalhe,
                ),
                do_inicio=do_inicio,
            )

    # Passada 2: atualização rotativa das páginas 1–100 de populares no discover.
    if paginas_atualizacao > 0:
        atual = 1 if do_inicio else cursor.ler_atualizacao('filme')
        if do_inicio:
            cursor.gravar_atualizacao('filme', 1)

        def paginas_pop():
            pagina = atual
            for _ in range(paginas_atualizacao):
                try:
                    corpo = buscar_populares(pagina, limiter=limiter)
                    resultados = corpo.get('results') or []
                    ids = [
                        item['id'] for item in resultados
                        if isinstance(item, dict)
                        and isinstance(item.get('id'), int)
                        and not item.get('adult')
                        and item.get('poster_path')
                        and (item.get('release_date') or '').strip()
                    ]
                    pulados = len(resultados) - len(ids)
                    if pulados > 0:
                        stats.registrar_pulados(pulados)
                    yield {'pagina': pagina, 'itens': ids, 'erro': None, 'total_pages': corpo.get('total_pages', 1)}
                except Exception as exc:
                    yield {'pagina': pagina, 'itens': [], 'erro': exc}
                    return
                pagina = 1 if pagina >= PAGINAS_ATUALIZACAO_MAX else pagina + 1

        cursor.importar(
            'filme',
            'TMDB',
            stats,
            paginas_pop(),
            lambda p: _importar_lote_ids(
                p['itens'], stats, workers=workers, limiter=limiter, buscar_detalhe=buscar_detalhe,
            ),
            lambda p: cursor.gravar_atualizacao(
                'filme',
                1 if p['pagina'] >= min(PAGINAS_ATUALIZACAO_MAX, p.get('total_pages') or 1) else p['pagina'] + 1,
            ),
        )

    return stats
