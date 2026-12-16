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

from importacao.config import TMDB_ACCESS_TOKEN, TMDB_API_URL, TMDB_EXPORTS_URL
from importacao.utils import criar_sessao_http, imagem_https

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
