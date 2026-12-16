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

import gzip
import io
import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from threading import local
from typing import Any

from banco import Indisponivel, autocommit
from importacao import cursor
from importacao.config import TMDB_ACCESS_TOKEN, TMDB_API_URL, TMDB_EXPORTS_URL
from importacao.db import salvar_filme
from importacao.utils import (
    ImportStats,
    RateLimiter,
    criar_sessao_http,
    executar_em_paralelo,
    formatar_data_parcial,
    imagem_https,
    logger,
    nota_fonte_tmdb,
    registrar_falha_importacao,
    truncar,
)

#: Hosts de imagem aceitos do TMDB (mesmos da CSP em `Web/nginx.conf` e `vercel.json`).
HOSTS_DE_IMAGEM_TMDB = ('image.tmdb.org',)
IMAGE_BASE_POSTER = 'https://image.tmdb.org/t/p/w500'
IMAGE_BASE_BANNER = 'https://image.tmdb.org/t/p/w1280'

ITENS_POR_PAGINA = 20
PAGINAS_ATUALIZACAO_MAX = 100
PAGINAS_ATUALIZACAO_PADRAO = 10

STATUS_MAP = {
    'Released': 'lancado',
    'In Production': 'em_producao',
    'Post Production': 'em_producao',
    'Planned': 'anunciado',
    'Rumored': 'anunciado',
    'Canceled': 'cancelado',
}

GENERO_MAP = {
    'Action': 'Ação',
    'Adventure': 'Aventura',
    'Animation': 'Animação',
    'Comedy': 'Comédia',
    'Crime': 'Crime',
    'Documentary': 'Documentário',
    'Drama': 'Drama',
    'Family': 'Família',
    'Fantasy': 'Fantasia',
    'History': 'História',
    'Horror': 'Terror',
    'Music': 'Música',
    'Mystery': 'Mistério',
    'Romance': 'Romance',
    'Science Fiction': 'Ficção Científica',
    'Thriller': 'Suspense',
    'War': 'Guerra',
    'Western': 'Faroeste',
}

_YOUTUBE_KEY = re.compile(r'^[A-Za-z0-9_-]{1,64}$')
_TMDB_THREAD_LOCAL = local()


def token_tmdb() -> str:
    """Token Bearer v4 do TMDB configurado no ambiente ou no config."""
    return (os.getenv('TMDB_ACCESS_TOKEN') or TMDB_ACCESS_TOKEN or '').strip()


def _api_url() -> str:
    return (os.getenv('TMDB_API_URL') or TMDB_API_URL).rstrip('/')


def _exports_url() -> str:
    return (os.getenv('TMDB_EXPORTS_URL') or TMDB_EXPORTS_URL).rstrip('/')


def _headers(token: str | None = None) -> dict[str, str]:
    chave = token if token is not None else token_tmdb()
    return {'Authorization': f'Bearer {chave}', 'Accept': 'application/json'}


def _sessao_thread():
    sessao = getattr(_TMDB_THREAD_LOCAL, 'sessao', None)
    if sessao is None:
        sessao = criar_sessao_http(total_retries=3, backoff_factor=0.8)
        _TMDB_THREAD_LOCAL.sessao = sessao
    return sessao


def _url_imagem(path: Any, base: str) -> str | None:
    if not isinstance(path, str) or not path.startswith('/'):
        return None
    return imagem_https(f'{base}{path}', HOSTS_DE_IMAGEM_TMDB)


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


def _extrair_trailer(videos: Any) -> str | None:
    if not isinstance(videos, dict):
        return None
    resultados = [v for v in (videos.get('results') or []) if isinstance(v, dict)]
    candidatos = [
        v for v in resultados
        if v.get('site') == 'YouTube' and v.get('type') == 'Trailer' and _YOUTUBE_KEY.match(str(v.get('key') or ''))
    ]
    if not candidatos:
        return None
    candidatos.sort(key=lambda v: (not bool(v.get('official')), str(v.get('iso_639_1') or '') != 'en'))
    return f"https://www.youtube.com/watch?v={candidatos[0]['key']}"


def _extrair_imdb_id(detalhe: dict) -> str | None:
    externo = detalhe.get('external_ids') if isinstance(detalhe.get('external_ids'), dict) else {}
    raw = detalhe.get('imdb_id') or externo.get('imdb_id')
    if isinstance(raw, str) and re.match(r'^tt\d+$', raw.strip()):
        return raw.strip()
    return None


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


def _parsear_export_ndjson(stream) -> list[int]:
    """Lê NDJSON de `movie_ids_*.json.gz` filtrando adultos/vídeos e ordena por popularidade desc."""
    pares: list[tuple[float, int]] = []
    for linha in stream:
        linha = linha.strip()
        if not linha:
            continue
        try:
            item = json.loads(linha)
        except json.JSONDecodeError:
            continue
        if item.get('adult') or item.get('video'):
            continue
        mid = item.get('id')
        if not isinstance(mid, int) or mid <= 0:
            continue
        pop = item.get('popularity') or 0.0
        pares.append((float(pop), mid))
    pares.sort(key=lambda par: (-par[0], par[1]))
    return [mid for _, mid in pares]


def baixar_ids_exportacao(data_ref: date | None = None, *, sessao=None, timeout: float = 30) -> list[int]:
    """Baixa o Daily ID Export mais recente (hoje UTC ou até 2 dias antes) ordenado por popularidade."""
    base_data = data_ref or datetime.now(timezone.utc).date()
    http = sessao or criar_sessao_http(total_retries=2, backoff_factor=0.5)
    ultimo_erro: Exception | None = None
    for atraso in range(3):
        dia = base_data - timedelta(days=atraso)
        url = f"{_exports_url()}/movie_ids_{dia.strftime('%m_%d_%Y')}.json.gz"
        try:
            resp = http.get(url, timeout=timeout)
            if resp.status_code == 404:
                continue
            resp.raise_for_status()
            with gzip.GzipFile(fileobj=io.BytesIO(resp.content)) as gz:
                return _parsear_export_ndjson(gz)
        except Exception as exc:
            ultimo_erro = exc
    if ultimo_erro:
        raise ultimo_erro
    raise RuntimeError('Nenhum arquivo Daily ID Export do TMDB encontrado nos últimos 3 dias')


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
