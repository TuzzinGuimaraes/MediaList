"""
Importador de livros via Open Library API (spec `livros`, ADR 0018).

Percorre páginas de `GET /search.json?q=ratings_count:[5 TO *]&sort=readinglog` com cursor
em `importacao_cursor` (`tipo_midia = 'livro'`), pula obras sem capa, sem ano de publicação
ou sem autor, e hidrata a sinopse via `GET /works/{olid}.json`.

Sem chave de API (CC0 / Internet Archive). Envia `User-Agent` identificado e respeita
rate limit conservador (`RateLimiter(0.35)`, abaixo do teto de 3 req/s).
"""
from __future__ import annotations

import os
import re
from decimal import Decimal
from threading import local
from typing import Any

from banco import Indisponivel, autocommit
from importacao import cursor
from importacao.db import salvar_livro
from importacao.utils import (
    ImportStats,
    RateLimiter,
    criar_sessao_http,
    executar_em_paralelo,
    imagem_https,
    logger,
    registrar_falha_importacao,
    truncar,
)

#: Hosts de imagem aceitos do Open Library (mesmos da CSP em `Web/nginx.conf` e `vercel.json`).
HOSTS_DE_IMAGEM_OPENLIBRARY = ('covers.openlibrary.org',)
OPENLIBRARY_API_URL = 'https://openlibrary.org'
COVER_BASE_URL = 'https://covers.openlibrary.org/b/id'
USER_AGENT = 'MediaList/1.0 (https://github.com/TuzzinGuimaraes/MediaList)'

ITENS_POR_PAGINA = 20
CONSULTA_PADRAO = 'ratings_count:[5 TO *]'
CAMPOS_BUSCA = (
    'key,title,author_name,first_publish_year,number_of_pages_median,'
    'cover_i,isbn,subject,ratings_average,ratings_count,readinglog_count'
)
MAX_GENEROS_POR_LIVRO = 5

_OLID_WORK = re.compile(r'^OL\d+W$')
_ISBN13 = re.compile(r'^97[89]\d{10}$')
_OL_THREAD_LOCAL = local()

#: Regras curadas (termo em minúsculas -> gênero canônico em português).
#: A ordem importa: subgêneros específicos vêm antes de `Ficção` / `Não-ficção`.
_REGRAS_GENERO: tuple[tuple[tuple[str, ...], str], ...] = (
    (('science fiction', 'sci-fi', 'dystopia', 'cyberpunk'), 'Ficção Científica'),
    (('fantasy', 'magic', 'epic fantasy'), 'Fantasia'),
    (('romance', 'love stories'), 'Romance'),
    (('mystery', 'detective', 'whodunit'), 'Mistério'),
    (('thriller', 'suspense'), 'Suspense'),
    (('horror', 'ghost stories', 'gothic'), 'Terror'),
    (('crime', 'true crime'), 'Crime'),
    (('adventure',), 'Aventura'),
    (('action',), 'Ação'),
    (('drama',), 'Drama'),
    (('comedy', 'humor', 'satire'), 'Comédia'),
    (('history', 'historical'), 'História'),
    (('war', 'military'), 'Guerra'),
    (('music',), 'Música'),
    (('biography', 'autobiography', 'memoir'), 'Biografia'),
    (('classic', 'classics'), 'Clássico'),
    (('self-help', 'self-actualization', 'self-improvement', 'personal growth', 'habit'), 'Desenvolvimento Pessoal'),
    (('philosophy', 'stoicism', 'ethics'), 'Filosofia'),
    (('psychology', 'mental health', 'behavioral'), 'Psicologia'),
    (('business', 'economics', 'finance', 'leadership', 'entrepreneurship'), 'Negócios'),
    (('poetry', 'poems'), 'Poesia'),
    (('young adult', 'ya fiction'), 'Jovem Adulto'),
    (('children', 'juvenile'), 'Infantil'),
    (('nonfiction', 'non-fiction'), 'Não-ficção'),
)

_SUBGENEROS_FICCAO = frozenset({
    'Ficção Científica', 'Fantasia', 'Romance', 'Mistério', 'Suspense', 'Terror', 'Crime', 'Aventura',
})
_TERMO_FICCAO = re.compile(r'(?<!non)(?<!non-)\bfiction\b')


def _api_url() -> str:
    return (os.getenv('OPENLIBRARY_API_URL') or OPENLIBRARY_API_URL).rstrip('/')


def _headers() -> dict[str, str]:
    return {'User-Agent': USER_AGENT, 'Accept': 'application/json'}


def _sessao_thread():
    sessao = getattr(_OL_THREAD_LOCAL, 'sessao', None)
    if sessao is None:
        sessao = criar_sessao_http(total_retries=3, backoff_factor=1.0)
        _OL_THREAD_LOCAL.sessao = sessao
    return sessao


def normalizar_openlibrary_key(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    limpo = raw.strip().removeprefix('/works/').strip('/')
    return limpo if _OLID_WORK.match(limpo) else None


def _extrair_isbn13(isbns: Any) -> str | None:
    if not isinstance(isbns, list):
        return None
    for item in isbns:
        if not isinstance(item, str):
            continue
        digitos = re.sub(r'[^0-9]', '', item)
        if _ISBN13.match(digitos):
            return digitos
    return None


def _extrair_autores(autores: Any) -> str | None:
    if not isinstance(autores, list):
        return None
    nomes: list[str] = []
    for item in autores:
        if isinstance(item, str):
            nome = item.strip()
            if nome and nome not in nomes:
                nomes.append(nome)
    return truncar(', '.join(nomes[:3]), 300) if nomes else None


def _extrair_sinopse(obra: Any) -> str | None:
    if not isinstance(obra, dict):
        return None
    desc = obra.get('description')
    if isinstance(desc, dict):
        desc = desc.get('value')
    if not isinstance(desc, str):
        return None
    texto = desc.strip()
    return truncar(texto, 5000) if texto else None


def _nota_openlibrary(media: Any, total: Any) -> Decimal | None:
    if not isinstance(total, int) or total <= 0:
        return None
    if not isinstance(media, (int, float)) or media <= 0 or media > 5:
        return None
    convertida = round(float(media) * 2.0, 1)
    return Decimal(f'{min(10.0, max(0.0, convertida)):.1f}')


def mapear_generos(subjects: Any) -> list[str]:
    if not isinstance(subjects, list):
        return []
    textos = [s.strip().lower() for s in subjects if isinstance(s, str) and s.strip()]
    generos: list[str] = []
    for termos, canonico in _REGRAS_GENERO:
        if any(any(t in texto for t in termos) for texto in textos):
            generos.append(canonico)
            if len(generos) >= MAX_GENEROS_POR_LIVRO:
                return generos
    if (
        'Não-ficção' not in generos
        and not (_SUBGENEROS_FICCAO & set(generos))
        and any(_TERMO_FICCAO.search(texto) for texto in textos)
    ):
        generos.append('Ficção')
    return generos


def elegivel_em_lote(doc: dict) -> bool:
    """Critério ADR 0018: exige OLID de obra, título, capa (`cover_i`), ano de publicação e autor."""
    if not isinstance(doc, dict):
        return False
    if not normalizar_openlibrary_key(doc.get('key')):
        return False
    if not (isinstance(doc.get('title'), str) and doc['title'].strip()):
        return False
    cover_i = doc.get('cover_i')
    if not isinstance(cover_i, int) or cover_i <= 0:
        return False
    ano = doc.get('first_publish_year')
    if not isinstance(ano, int) or ano < 1 or ano > 9999:
        return False
    return bool(_extrair_autores(doc.get('author_name')))


def converter_obra_openlibrary(doc: dict, obra: dict | None = None) -> tuple[dict[str, Any], list[str]]:
    """Converte um item de `/search.json` + detalhe opcional de `/works/{olid}.json`."""
    olid = normalizar_openlibrary_key(doc.get('key'))
    if not olid:
        raise ValueError(f"openlibrary_key inválido: {doc.get('key')!r}")

    titulo = truncar((doc.get('title') or '').strip(), 300)
    if not titulo:
        raise ValueError(f'Livro Open Library {olid} sem título')

    ano = doc.get('first_publish_year')
    data_lancamento = f'{ano:04d}-01-01' if isinstance(ano, int) and 1 <= ano <= 9999 else None

    paginas = doc.get('number_of_pages_median')
    numero_paginas = paginas if isinstance(paginas, int) and paginas > 0 else None

    cover_i = doc.get('cover_i')
    poster_url = (
        imagem_https(f'{COVER_BASE_URL}/{cover_i}-L.jpg', HOSTS_DE_IMAGEM_OPENLIBRARY)
        if isinstance(cover_i, int) and cover_i > 0
        else None
    )

    leitores = doc.get('readinglog_count')
    popularidade = float(leitores) if isinstance(leitores, (int, float)) and leitores >= 0 else None

    subjects = list(doc.get('subject') or [])
    if isinstance(obra, dict) and isinstance(obra.get('subjects'), list):
        subjects.extend(obra['subjects'])

    dados = {
        'titulo_original': titulo,
        'titulo_ingles': titulo,
        'titulo_romaji': None,
        'sinopse': _extrair_sinopse(obra),
        'data_lancamento': data_lancamento,
        'nota_fonte': _nota_openlibrary(doc.get('ratings_average'), doc.get('ratings_count')),
        'poster_url': poster_url,
        'banner_url': None,
        'status_livro': 'publicado',
        'numero_paginas': numero_paginas,
        'autor': _extrair_autores(doc.get('author_name')),
        'idioma_original': None,
        'isbn13': _extrair_isbn13(doc.get('isbn')),
        'openlibrary_key': olid,
        'popularidade_fonte': popularidade,
    }
    return dados, mapear_generos(subjects)


def processar_e_inserir_livro(doc: dict, obra: dict | None = None, t=None) -> dict:
    """Converte e faz upsert do livro pelo `openlibrary_key`."""
    dados, generos = converter_obra_openlibrary(doc, obra)
    return salvar_livro(dados, generos, t)


def buscar_pagina_livros(
    pagina: int,
    *,
    sessao=None,
    limiter: RateLimiter | None = None,
    timeout: float = 20,
) -> dict:
    """Busca uma página de `/search.json` ordenada por popularidade (`readinglog`)."""
    if limiter:
        limiter.wait()
    http = sessao or _sessao_thread()
    resp = http.get(
        f'{_api_url()}/search.json',
        headers=_headers(),
        params={
            'q': CONSULTA_PADRAO,
            'sort': 'readinglog',
            'limit': ITENS_POR_PAGINA,
            'page': pagina,
            'fields': CAMPOS_BUSCA,
        },
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()


def buscar_detalhe_obra(
    olid: str,
    *,
    sessao=None,
    limiter: RateLimiter | None = None,
    timeout: float = 15,
) -> dict | None:
    """Busca `GET /works/{olid}.json` para hidratar sinopse e assuntos. None em 404."""
    if limiter:
        limiter.wait()
    http = sessao or _sessao_thread()
    resp = http.get(f'{_api_url()}/works/{olid}.json', headers=_headers(), timeout=timeout)
    if resp.status_code == 404:
        return None
    resp.raise_for_status()
    return resp.json()


def _importar_pagina(
    docs: list[dict],
    stats: ImportStats,
    *,
    workers: int,
    limiter: RateLimiter,
    buscar_obra,
) -> None:
    elegiveis: list[tuple[str, dict]] = []
    for doc in docs:
        if not elegivel_em_lote(doc):
            stats.registrar_pulados(1)
            continue
        olid = normalizar_openlibrary_key(doc.get('key'))
        if olid:
            elegiveis.append((olid, doc))

    if not elegiveis:
        return

    prontos: list[tuple[dict, dict | None]] = []
    por_id = {olid: doc for olid, doc in elegiveis}
    for olid, obra, exc in executar_em_paralelo(
        [o for o, _ in elegiveis], lambda oid: buscar_obra(oid, limiter=limiter), workers,
    ):
        doc = por_id[olid]
        if exc is not None:
            logger.warning('Falha ao hidratar obra %s do Open Library: %s', olid, exc)
            obra = None
        prontos.append((doc, obra))

    with autocommit() as t:
        for doc, obra in prontos:
            try:
                resultado = processar_e_inserir_livro(doc, obra, t)
                stats.registrar_sucesso(ja_existia=resultado['ja_existia'])
            except Indisponivel:
                raise
            except Exception as exc:
                stats.registrar_falha()
                registrar_falha_importacao(
                    tipo_midia='livro',
                    origem='Open Library',
                    exc=exc,
                    identificador=doc.get('key'),
                    titulo=doc.get('title'),
                    extra={'etapa': 'salvar'},
                )


def importar_livros(
    paginas: int = 20,
    workers: int = 2,
    do_inicio: bool = False,
    *,
    buscar_pagina=buscar_pagina_livros,
    buscar_obra=buscar_detalhe_obra,
) -> ImportStats:
    """Importa livros do Open Library por popularidade (`readinglog`), retomando do cursor."""
    stats = ImportStats(tipo_midia='livro', origem='Open Library')
    if paginas <= 0:
        return stats

    limiter = RateLimiter(0.35)

    def paginas_busca(inicio: int):
        for passo in range(paginas):
            pagina = inicio + passo
            try:
                corpo = buscar_pagina(pagina, limiter=limiter)
                docs = list((corpo or {}).get('docs') or [])
                total = int((corpo or {}).get('numFound') or 0)
                fim = not docs or (pagina * ITENS_POR_PAGINA >= total)
                yield {'pagina': pagina, 'itens': docs, 'erro': None, 'fim': fim}
                if fim:
                    return
            except Exception as exc:
                yield {'pagina': pagina, 'itens': [], 'erro': exc, 'fim': False}
                return

    cursor.importar_paginas(
        'livro',
        'Open Library',
        stats,
        paginas_busca,
        lambda p: _importar_pagina(p['itens'], stats, workers=workers, limiter=limiter, buscar_obra=buscar_obra),
        do_inicio=do_inicio,
    )
    return stats
