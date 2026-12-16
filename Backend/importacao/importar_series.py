"""
Importador de séries via TMDB TV API (spec `series`, ADR 0017).

Duas passadas com cursor em `importacao_cursor` (`tipo_midia = 'serie'`):
- Crescimento contínuo: lê o Daily ID Export do TMDB (`tv_series_ids_MM_DD_YYYY.json.gz`),
  ordena por popularidade decrescente e hidrata lotes de 20 séries via
  `GET /3/tv/{id}?append_to_response=external_ids,videos`.
- Atualização das populares: rodízio pelas páginas 1–100 de `GET /3/discover/tv?sort_by=popularity.desc`.

Na carga em lote (Q298), pula séries adultas, sem pôster, sem `first_air_date`, tipos
`Talk Show` e `News`, e animações japonesas (`JP` em `origin_country` + gênero `Animation`),
evitando duplicar animes mantidos pelo AniList.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from banco import Indisponivel, autocommit
from importacao import cursor
from importacao.db import salvar_serie
from importacao.tmdb import (
    GENERO_MAP_BASE,
    IMAGE_BASE_BANNER,
    IMAGE_BASE_POSTER,
    ITENS_POR_PAGINA,
    PAGINAS_ATUALIZACAO_MAX,
    PAGINAS_ATUALIZACAO_PADRAO,
    api_url,
    extrair_imdb_id,
    extrair_trailer,
    headers,
    sessao_thread,
    token_tmdb,
    url_imagem,
)
from importacao.tmdb import (
    baixar_ids_exportacao as _baixar_export,
)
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

STATUS_MAP = {
    'Returning Series': 'em_exibicao',
    'Ended': 'finalizado',
    'Canceled': 'cancelado',
    'In Production': 'em_producao',
    'Planned': 'anunciado',
    'Pilot': 'anunciado',
}

#: Gêneros compostos da TV no TMDB → gêneros canônicos do MediaList.
GENEROS_COMPOSTOS_TV: dict[str, tuple[str, ...]] = {
    'Action & Adventure': ('Ação', 'Aventura'),
    'Sci-Fi & Fantasy': ('Ficção Científica', 'Fantasia'),
    'War & Politics': ('Guerra',),
    'Kids': ('Família',),
}

#: Tipos de programa do TMDB descartados na importação de séries (Q298).
TIPOS_EXCLUIDOS = frozenset({'Talk Show', 'News'})
#: ID do gênero Animation no TMDB (usado junto com `origin_country: JP` para evitar duplicar animes).
GENERO_ANIMATION_TMDB_ID = 16


def _eh_animacao_japonesa(item: dict) -> bool:
    paises = item.get('origin_country') or []
    if 'JP' not in paises:
        return False
    genre_ids = item.get('genre_ids') or []
    if GENERO_ANIMATION_TMDB_ID in genre_ids:
        return True
    for g in item.get('genres') or []:
        if isinstance(g, dict) and (g.get('id') == GENERO_ANIMATION_TMDB_ID or g.get('name') == 'Animation'):
            return True
    return False


def elegivel_em_lote(detalhe: dict) -> bool:
    """Critério Q298: pula adulto, sem pôster/data, Talk Show, News e animação japonesa."""
    return (
        not detalhe.get('adult')
        and bool(detalhe.get('poster_path'))
        and bool((detalhe.get('first_air_date') or '').strip())
        and detalhe.get('type') not in TIPOS_EXCLUIDOS
        and not _eh_animacao_japonesa(detalhe)
    )


def _extrair_nomes(lista: Any, limite: int = 3) -> str | None:
    if not isinstance(lista, list):
        return None
    nomes: list[str] = []
    for item in lista:
        if isinstance(item, dict):
            nome = (item.get('name') or '').strip()
            if nome and nome not in nomes:
                nomes.append(nome)
    return truncar(', '.join(nomes[:limite]), 300) if nomes else None


def _extrair_duracao_episodio(detalhe: dict) -> int | None:
    for valor in detalhe.get('episode_run_time') or []:
        if isinstance(valor, int) and valor > 0:
            return valor
    for chave in ('last_episode_to_air', 'next_episode_to_air'):
        ep = detalhe.get(chave)
        if isinstance(ep, dict):
            runtime = ep.get('runtime')
            if isinstance(runtime, int) and runtime > 0:
                return runtime
    return None


def _calcular_episodios_lancados(
    detalhe: dict, status_serie: str, numero_episodios: int | None,
) -> int | None:
    if status_serie in ('finalizado', 'cancelado'):
        return numero_episodios if isinstance(numero_episodios, int) and numero_episodios > 0 else None
    if status_serie != 'em_exibicao':
        return None

    ultimo = detalhe.get('last_episode_to_air')
    if not isinstance(ultimo, dict):
        return None
    temporada = ultimo.get('season_number')
    episodio = ultimo.get('episode_number')
    if not isinstance(temporada, int) or temporada <= 0 or not isinstance(episodio, int) or episodio <= 0:
        return None

    anteriores = 0
    for s in detalhe.get('seasons') or []:
        if not isinstance(s, dict):
            continue
        num = s.get('season_number')
        qtd = s.get('episode_count')
        if isinstance(num, int) and 0 < num < temporada and isinstance(qtd, int) and qtd > 0:
            anteriores += qtd
    lancados = anteriores + episodio
    if isinstance(numero_episodios, int) and numero_episodios > 0:
        lancados = min(lancados, numero_episodios)
    return lancados


def _extrair_proximo_episodio_em(detalhe: dict) -> str | None:
    proximo = detalhe.get('next_episode_to_air')
    if not isinstance(proximo, dict):
        return None
    data_iso = formatar_data_parcial((proximo.get('air_date') or '').strip() or None)
    return f'{data_iso}T00:00:00+00:00' if data_iso else None


def _mapear_generos(detalhe: dict) -> list[str]:
    generos: list[str] = []
    for g in detalhe.get('genres') or []:
        if not isinstance(g, dict) or not g.get('name'):
            continue
        nome_raw = str(g['name'])
        mapeados = GENEROS_COMPOSTOS_TV.get(nome_raw)
        if mapeados:
            nomes = mapeados
        else:
            nomes = (GENERO_MAP_BASE.get(nome_raw, nome_raw),)
        for nome in nomes:
            if nome not in generos:
                generos.append(nome)
    return generos


def converter_detalhe_tmdb_tv(detalhe: dict) -> tuple[dict[str, Any], list[str]]:
    """Converte resposta de `GET /3/tv/{id}?append_to_response=external_ids,videos`."""
    tmdb_id = detalhe.get('id')
    if not isinstance(tmdb_id, int) or tmdb_id <= 0:
        raise ValueError(f'tmdb_id inválido: {tmdb_id!r}')

    titulo_ingles = truncar((detalhe.get('name') or '').strip() or None, 300)
    titulo_original = truncar((detalhe.get('original_name') or '').strip() or titulo_ingles or '', 300)
    if not titulo_original:
        raise ValueError(f'Série TMDB {tmdb_id} sem título')

    temporadas = detalhe.get('number_of_seasons')
    numero_temporadas = temporadas if isinstance(temporadas, int) and temporadas >= 0 else None

    episodios = detalhe.get('number_of_episodes')
    numero_episodios = episodios if isinstance(episodios, int) and episodios > 0 else None

    status_serie = STATUS_MAP.get(str(detalhe.get('status') or ''), 'em_exibicao')

    votos = detalhe.get('vote_count') or 0
    nota = nota_fonte_tmdb(detalhe.get('vote_average')) if votos > 0 else None

    pop = detalhe.get('popularity')
    popularidade = float(pop) if isinstance(pop, (int, float)) and pop >= 0 else None

    idioma = (detalhe.get('original_language') or '').strip().lower() or None

    dados = {
        'titulo_original': titulo_original,
        'titulo_ingles': titulo_ingles,
        'titulo_romaji': None,
        'sinopse': truncar((detalhe.get('overview') or '').strip() or None, 5000),
        'data_lancamento': formatar_data_parcial((detalhe.get('first_air_date') or '').strip() or None),
        'nota_fonte': nota,
        'poster_url': url_imagem(detalhe.get('poster_path'), IMAGE_BASE_POSTER),
        'banner_url': url_imagem(detalhe.get('backdrop_path'), IMAGE_BASE_BANNER),
        'status_serie': status_serie,
        'numero_temporadas': numero_temporadas,
        'numero_episodios': numero_episodios,
        'episodios_lancados': _calcular_episodios_lancados(detalhe, status_serie, numero_episodios),
        'proximo_episodio_em': _extrair_proximo_episodio_em(detalhe),
        'duracao_episodio': _extrair_duracao_episodio(detalhe),
        'emissora': _extrair_nomes(detalhe.get('networks')),
        'criador': _extrair_nomes(detalhe.get('created_by')),
        'idioma_original': truncar(idioma, 16),
        'trailer_url': extrair_trailer(detalhe.get('videos')),
        'adulto': bool(detalhe.get('adult')),
        'popularidade_fonte': popularidade,
        'tmdb_id': tmdb_id,
        'imdb_id': extrair_imdb_id(detalhe),
    }
    return dados, _mapear_generos(detalhe)


def processar_e_inserir_serie(detalhe: dict, t=None) -> dict:
    """Converte e faz upsert da série pelo `tmdb_id`."""
    dados, generos = converter_detalhe_tmdb_tv(detalhe)
    return salvar_serie(dados, generos, t)


def buscar_detalhe_serie(
    tmdb_id: int,
    *,
    sessao=None,
    limiter: RateLimiter | None = None,
    timeout: float = 15,
) -> dict | None:
    """Busca `GET /3/tv/{id}` com external_ids e vídeos. None em 404."""
    if limiter:
        limiter.wait()
    http = sessao or sessao_thread()
    resp = http.get(
        f'{api_url()}/tv/{tmdb_id}',
        headers=headers(),
        params={'language': 'en-US', 'append_to_response': 'external_ids,videos'},
        timeout=timeout,
    )
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


def buscar_pagina_populares_tv(
    pagina: int,
    *,
    sessao=None,
    limiter: RateLimiter | None = None,
    timeout: float = 15,
) -> dict:
    """Busca uma página de `/3/discover/tv` ordenada por popularidade decrescente."""
    if limiter:
        limiter.wait()
    http = sessao or sessao_thread()
    resp = http.get(
        f'{api_url()}/discover/tv',
        headers=headers(),
        params={
            'sort_by': 'popularity.desc',
            'include_adult': 'false',
            'language': 'en-US',
            'page': pagina,
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()


def baixar_ids_exportacao_tv(data_ref: date | None = None, *, sessao=None, timeout: float = 30) -> list[int]:
    """Baixa o Daily ID Export de séries (`tv_series_ids_*.json.gz`) ordenado por popularidade."""
    return _baixar_export('tv_series_ids', data_ref, pular_video=False, sessao=sessao, timeout=timeout)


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
                tipo_midia='serie', origem='TMDB', exc=exc, identificador=tmdb_id, extra={'etapa': 'detalhe'},
            )
            continue
        if detalhe is None or not elegivel_em_lote(detalhe):
            stats.registrar_pulados(1)
            continue
        detalhes.append(detalhe)

    if not detalhes:
        return

    with autocommit() as t:
        for detalhe in detalhes:
            try:
                resultado = processar_e_inserir_serie(detalhe, t)
                stats.registrar_sucesso(ja_existia=resultado['ja_existia'])
            except Indisponivel:
                raise
            except Exception as exc:
                stats.registrar_falha()
                registrar_falha_importacao(
                    tipo_midia='serie',
                    origem='TMDB',
                    exc=exc,
                    identificador=detalhe.get('id'),
                    titulo=detalhe.get('name') or detalhe.get('original_name'),
                    extra={'etapa': 'salvar'},
                )


def importar_series(
    paginas: int = 20,
    paginas_atualizacao: int = PAGINAS_ATUALIZACAO_PADRAO,
    workers: int = 4,
    do_inicio: bool = False,
    *,
    buscar_export=baixar_ids_exportacao_tv,
    buscar_detalhe=buscar_detalhe_serie,
    buscar_populares=buscar_pagina_populares_tv,
) -> ImportStats:
    """Importa séries do TMDB em duas passadas: crescimento (Daily ID Export) e populares (discover/tv)."""
    stats = ImportStats(tipo_midia='serie', origem='TMDB')
    if not token_tmdb():
        logger.warning('TMDB_ACCESS_TOKEN ausente: pulando importação de séries.')
        stats.pulado = 'TMDB_ACCESS_TOKEN ausente'
        return stats

    limiter = RateLimiter(0.05)

    # Passada 1: crescimento contínuo via Daily ID Export.
    if paginas > 0:
        try:
            todos_ids = buscar_export()
        except Exception as exc:
            stats.registrar_falha_pagina(1)
            registrar_falha_importacao(
                tipo_midia='serie', origem='TMDB', exc=exc, identificador='daily-export',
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
                'serie',
                'TMDB',
                stats,
                paginas_export,
                lambda p: _importar_lote_ids(
                    p['itens'], stats, workers=workers, limiter=limiter, buscar_detalhe=buscar_detalhe,
                ),
                do_inicio=do_inicio,
            )

    # Passada 2: atualização rotativa das páginas 1–100 de populares no discover/tv.
    if paginas_atualizacao > 0:
        atual = 1 if do_inicio else cursor.ler_atualizacao('serie')
        if do_inicio:
            cursor.gravar_atualizacao('serie', 1)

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
                        and (item.get('first_air_date') or '').strip()
                        and not _eh_animacao_japonesa(item)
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
            'serie',
            'TMDB',
            stats,
            paginas_pop(),
            lambda p: _importar_lote_ids(
                p['itens'], stats, workers=workers, limiter=limiter, buscar_detalhe=buscar_detalhe,
            ),
            lambda p: cursor.gravar_atualizacao(
                'serie',
                1 if p['pagina'] >= min(PAGINAS_ATUALIZACAO_MAX, p.get('total_pages') or 1) else p['pagina'] + 1,
            ),
        )

    return stats
