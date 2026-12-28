"""Helpers compartilhados da API do TMDB para Filmes e Séries (ADR 0016 e ADR 0017)."""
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
from importacao.utils import (
    ImportStats,
    RateLimiter,
    criar_sessao_http,
    executar_em_paralelo,
    imagem_https,
    logger,
    registrar_falha_importacao,
)

#: Hosts de imagem aceitos do TMDB (mesmos da CSP em `Web/nginx.conf` e `vercel.json`).
HOSTS_DE_IMAGEM_TMDB = ('image.tmdb.org',)
IMAGE_BASE_POSTER = 'https://image.tmdb.org/t/p/w500'
IMAGE_BASE_BANNER = 'https://image.tmdb.org/t/p/w1280'

ITENS_POR_PAGINA = 20
PAGINAS_ATUALIZACAO_MAX = 100
PAGINAS_ATUALIZACAO_PADRAO = 10

GENERO_MAP_BASE = {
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


def api_url() -> str:
    return (os.getenv('TMDB_API_URL') or TMDB_API_URL).rstrip('/')


def exports_url() -> str:
    return (os.getenv('TMDB_EXPORTS_URL') or TMDB_EXPORTS_URL).rstrip('/')


def headers(token: str | None = None) -> dict[str, str]:
    chave = token if token is not None else token_tmdb()
    return {'Authorization': f'Bearer {chave}', 'Accept': 'application/json'}


def sessao_thread():
    sessao = getattr(_TMDB_THREAD_LOCAL, 'sessao', None)
    if sessao is None:
        sessao = criar_sessao_http(total_retries=3, backoff_factor=0.8)
        _TMDB_THREAD_LOCAL.sessao = sessao
    return sessao


def url_imagem(path: Any, base: str) -> str | None:
    if not isinstance(path, str) or not path.startswith('/'):
        return None
    return imagem_https(f'{base}{path}', HOSTS_DE_IMAGEM_TMDB)


def extrair_trailer(videos: Any) -> str | None:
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


def extrair_imdb_id(detalhe: dict) -> str | None:
    externo = detalhe.get('external_ids') if isinstance(detalhe.get('external_ids'), dict) else {}
    raw = detalhe.get('imdb_id') or externo.get('imdb_id')
    if isinstance(raw, str) and re.match(r'^tt\d+$', raw.strip()):
        return raw.strip()
    return None


def parsear_export_ndjson(stream, *, pular_video: bool = True) -> list[int]:
    """Lê NDJSON do Daily ID Export filtrando adultos (e vídeos quando aplicável) e ordena por popularidade desc."""
    pares: list[tuple[float, int]] = []
    for linha in stream:
        linha = linha.strip()
        if not linha:
            continue
        try:
            item = json.loads(linha)
        except json.JSONDecodeError:
            continue
        if item.get('adult') or (pular_video and item.get('video')):
            continue
        mid = item.get('id')
        if not isinstance(mid, int) or mid <= 0:
            continue
        pop = item.get('popularity') or 0.0
        pares.append((float(pop), mid))
    pares.sort(key=lambda par: (-par[0], par[1]))
    return [mid for _, mid in pares]


def baixar_ids_exportacao(
    prefixo: str,
    data_ref: date | None = None,
    *,
    pular_video: bool = True,
    sessao=None,
    timeout: float = 30,
) -> list[int]:
    """Baixa o Daily ID Export mais recente (`<prefixo>_MM_DD_YYYY.json.gz`, hoje UTC ou até 2 dias antes)."""
    base_data = data_ref or datetime.now(timezone.utc).date()
    http = sessao or criar_sessao_http(total_retries=2, backoff_factor=0.5)
    ultimo_erro: Exception | None = None
    for atraso in range(3):
        dia = base_data - timedelta(days=atraso)
        url = f"{exports_url()}/{prefixo}_{dia.strftime('%m_%d_%Y')}.json.gz"
        try:
            resp = http.get(url, timeout=timeout)
            if resp.status_code == 404:
                continue
            resp.raise_for_status()
            with gzip.GzipFile(fileobj=io.BytesIO(resp.content)) as gz:
                return parsear_export_ndjson(gz, pular_video=pular_video)
        except Exception as exc:
            ultimo_erro = exc
    if ultimo_erro:
        raise ultimo_erro
    raise RuntimeError(f'Nenhum arquivo Daily ID Export ({prefixo}) do TMDB encontrado nos últimos 3 dias')


def importar_lote_ids(
    tipo_midia: str,
    ids: list[int],
    stats: ImportStats,
    *,
    workers: int,
    limiter: RateLimiter,
    buscar_detalhe,
    elegivel,
    processar,
    extrair_titulo,
) -> None:
    """Hidrata um lote de IDs do TMDB em paralelo, filtra elegíveis e grava em autocommit."""
    detalhes: list[dict] = []
    for tmdb_id, detalhe, exc in executar_em_paralelo(ids, lambda mid: buscar_detalhe(mid, limiter=limiter), workers):
        if exc is not None:
            stats.registrar_falha()
            registrar_falha_importacao(
                tipo_midia=tipo_midia, origem='TMDB', exc=exc, identificador=tmdb_id, extra={'etapa': 'detalhe'},
            )
            continue
        if detalhe is None or not elegivel(detalhe):
            stats.registrar_pulados(1)
            continue
        detalhes.append(detalhe)

    if not detalhes:
        return

    with autocommit() as t:
        for detalhe in detalhes:
            try:
                resultado = processar(detalhe, t)
                stats.registrar_sucesso(ja_existia=resultado['ja_existia'])
            except Indisponivel:
                raise
            except Exception as exc:
                stats.registrar_falha()
                registrar_falha_importacao(
                    tipo_midia=tipo_midia,
                    origem='TMDB',
                    exc=exc,
                    identificador=detalhe.get('id'),
                    titulo=extrair_titulo(detalhe),
                    extra={'etapa': 'salvar'},
                )


def importar_duas_passadas(
    tipo_midia: str,
    *,
    paginas: int,
    paginas_atualizacao: int,
    workers: int,
    do_inicio: bool,
    buscar_export,
    buscar_detalhe,
    buscar_populares,
    elegivel_discover,
    elegivel_detalhe,
    processar,
    extrair_titulo,
) -> ImportStats:
    """Executa crescimento via Daily ID Export + atualização rotativa de populares no TMDB."""
    stats = ImportStats(tipo_midia=tipo_midia, origem='TMDB')
    if not token_tmdb():
        logger.warning('TMDB_ACCESS_TOKEN ausente: pulando importação de %s.', tipo_midia)
        stats.pulado = 'TMDB_ACCESS_TOKEN ausente'
        return stats

    limiter = RateLimiter(0.05)

    def _lote(itens: list[int]) -> None:
        importar_lote_ids(
            tipo_midia,
            itens,
            stats,
            workers=workers,
            limiter=limiter,
            buscar_detalhe=buscar_detalhe,
            elegivel=elegivel_detalhe,
            processar=processar,
            extrair_titulo=extrair_titulo,
        )

    if paginas > 0:
        try:
            todos_ids = buscar_export()
        except Exception as exc:
            stats.registrar_falha_pagina(1)
            registrar_falha_importacao(
                tipo_midia=tipo_midia, origem='TMDB', exc=exc, identificador='daily-export',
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
                tipo_midia, 'TMDB', stats, paginas_export, lambda p: _lote(p['itens']), do_inicio=do_inicio,
            )

    if paginas_atualizacao > 0:
        atual = 1 if do_inicio else cursor.ler_atualizacao(tipo_midia)
        if do_inicio:
            cursor.gravar_atualizacao(tipo_midia, 1)

        def paginas_pop():
            pagina = atual
            for _ in range(paginas_atualizacao):
                try:
                    corpo = buscar_populares(pagina, limiter=limiter)
                    resultados = corpo.get('results') or []
                    ids = [
                        item['id'] for item in resultados
                        if isinstance(item, dict) and isinstance(item.get('id'), int) and elegivel_discover(item)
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
            tipo_midia,
            'TMDB',
            stats,
            paginas_pop(),
            lambda p: _lote(p['itens']),
            lambda p: cursor.gravar_atualizacao(
                tipo_midia,
                1 if p['pagina'] >= min(PAGINAS_ATUALIZACAO_MAX, p.get('total_pages') or 1) else p['pagina'] + 1,
            ),
        )

    return stats
