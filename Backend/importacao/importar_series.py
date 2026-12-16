"""
Importador de séries via TMDB TV API (spec `series`, ADR 0017).

Duas passadas com cursor em `importacao_cursor` (`tipo_midia = 'serie'`):
- Crescimento contínuo: lê o Daily ID Export do TMDB (`tv_series_ids_MM_DD_YYYY.json.gz`),
  ordena por popularidade decrescente e hidrata lotes de 20 séries via
  `GET /3/tv/{id}?append_to_response=external_ids,videos`.
- Atualização das populares: rodízio pelas páginas 1–100 de `GET /3/discover/tv?sort_by=popularity.desc`.

Na carga em lote (ADR 0017), pula séries adultas, sem pôster, sem `first_air_date`, tipos
`Talk Show` e `News`, e animações japonesas (`JP` em `origin_country` + gênero `Animation`),
evitando duplicar animes mantidos pelo AniList.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from importacao.db import salvar_serie
from importacao.tmdb import (
    GENERO_MAP_BASE,
    IMAGE_BASE_BANNER,
    IMAGE_BASE_POSTER,
    PAGINAS_ATUALIZACAO_PADRAO,
    api_url,
    extrair_imdb_id,
    extrair_trailer,
    headers,
    importar_duas_passadas,
    sessao_thread,
    url_imagem,
)
from importacao.tmdb import (
    baixar_ids_exportacao as _baixar_export,
)
from importacao.utils import ImportStats, RateLimiter, formatar_data_parcial, nota_fonte_tmdb, truncar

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

#: Gêneros simples aceitos para séries (evita vazar termos crus em inglês na tabela `generos`).
GENERO_MAP_TV: dict[str, str] = {
    **GENERO_MAP_BASE,
    'Soap': 'Drama',
    'Reality': 'Reality',
}

#: Tipos de programa do TMDB descartados na importação de séries (ADR 0017).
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
    """Critério ADR 0017: pula adulto, sem pôster/data, Talk Show, News e animação japonesa."""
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
    ultimo = detalhe.get('last_episode_to_air')
    if isinstance(ultimo, dict):
        runtime = ultimo.get('runtime')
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
        elif nome_raw in GENERO_MAP_TV:
            nomes = (GENERO_MAP_TV[nome_raw],)
        else:
            continue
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
    return importar_duas_passadas(
        'serie',
        paginas=paginas,
        paginas_atualizacao=paginas_atualizacao,
        workers=workers,
        do_inicio=do_inicio,
        buscar_export=buscar_export,
        buscar_detalhe=buscar_detalhe,
        buscar_populares=buscar_populares,
        elegivel_discover=elegivel_em_lote,
        elegivel_detalhe=elegivel_em_lote,
        processar=processar_e_inserir_serie,
        extrair_titulo=lambda d: d.get('name') or d.get('original_name'),
    )
