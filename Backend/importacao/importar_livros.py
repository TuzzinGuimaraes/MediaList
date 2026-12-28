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
from importacao.config import OPENLIBRARY_API_URL
from importacao.db import salvar_livro
from importacao.utils import (
    ImportStats,
    RateLimiter,
    criar_sessao_http,
    executar_em_paralelo,
    imagem_https,
    logger,
    nota_fonte_openlibrary,
    registrar_falha_importacao,
    truncar,
)

#: Hosts de imagem aceitos do Open Library (gravados em `poster_url`).
HOSTS_DE_IMAGEM_OPENLIBRARY = ('covers.openlibrary.org',)
#: Destinos de redirect 302 das capas (`covers.openlibrary.org` -> `archive.org` -> `ia*.us.archive.org`).
HOSTS_DE_REDIRECT_OPENLIBRARY = ('archive.org', '*.archive.org')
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


def _padrao_termos(termos: tuple[str, ...]) -> re.Pattern[str]:
    alternativas = '|'.join(re.escape(t) for t in termos)
    return re.compile(rf'\b(?:{alternativas})\b')


#: Regras curadas com fronteira de palavra (`\b...\b`), evitando falsos positivos como
#: "Award" -> Guerra, "Interaction" -> Ação ou "Habitat" -> Desenvolvimento Pessoal.
_REGRAS_GENERO: tuple[tuple[re.Pattern[str], str], ...] = tuple(
    (_padrao_termos(termos), canonico)
    for termos, canonico in (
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
        (
            ('self-help', 'self-actualization', 'self-improvement', 'personal growth', 'habit', 'habits'),
            'Desenvolvimento Pessoal',
        ),
        (('philosophy', 'stoicism', 'ethics'), 'Filosofia'),
        (('psychology', 'mental health', 'behavioral'), 'Psicologia'),
        (('business', 'economics', 'finance', 'leadership', 'entrepreneurship'), 'Negócios'),
        (('poetry', 'poems'), 'Poesia'),
        (('young adult', 'ya fiction'), 'Jovem Adulto'),
        (('children', 'juvenile'), 'Infantil'),
        (('nonfiction', 'non-fiction', 'non fiction'), 'Não-ficção'),
    )
)

_SUBGENEROS_FICCAO = frozenset({
    'Ficção Científica', 'Fantasia', 'Romance', 'Mistério', 'Suspense', 'Terror', 'Crime', 'Aventura',
})
_TERMO_FICCAO = re.compile(r'(?<!non)(?<!non-)(?<!non )\bfiction\b')
#: Subjects do Open Library que indicam conteúdo erótico/sexual explícito (sem pegar "Adult Fiction" genérico).
_PADRAO_ADULTO = _padrao_termos((
    'erotica', 'erotic fiction', 'erotic stories', 'erotic literature', 'erotic poetry',
    'erotic romance', 'pornography', 'pornographic', 'hentai', 'ecchi', 'smut',
))


def eh_livro_adulto(subjects: Any) -> bool:
    """True quando algum `subject` do Open Library indica conteúdo erótico/adulto."""
    if not isinstance(subjects, list):
        return False
    return any(isinstance(s, str) and _PADRAO_ADULTO.search(s.strip().lower()) for s in subjects)


def _int_positivo(valor: Any) -> int | None:
    return valor if isinstance(valor, int) and not isinstance(valor, bool) and valor > 0 else None


def _num_nao_negativo(valor: Any) -> float | None:
    return float(valor) if isinstance(valor, (int, float)) and not isinstance(valor, bool) and valor >= 0 else None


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
    if _int_positivo(total) is None:
        return None
    valor = _num_nao_negativo(media)
    if valor is None or valor <= 0 or valor > 5:
        return None
    return nota_fonte_openlibrary(valor)


def mapear_generos(subjects: Any) -> list[str]:
    if not isinstance(subjects, list):
        return []
    textos = [s.strip().lower() for s in subjects if isinstance(s, str) and s.strip()]
    generos: list[str] = []
    for padrao, canonico in _REGRAS_GENERO:
        if any(padrao.search(texto) for texto in textos):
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
    if _int_positivo(doc.get('cover_i')) is None:
        return False
    ano = _int_positivo(doc.get('first_publish_year'))
    if ano is None or ano > 9999:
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

    ano = _int_positivo(doc.get('first_publish_year'))
    data_lancamento = f'{ano:04d}-01-01' if ano is not None and ano <= 9999 else None

    numero_paginas = _int_positivo(doc.get('number_of_pages_median'))

    cover_i = _int_positivo(doc.get('cover_i'))
    poster_url = (
        imagem_https(f'{COVER_BASE_URL}/{cover_i}-L.jpg', HOSTS_DE_IMAGEM_OPENLIBRARY)
        if cover_i is not None
        else None
    )

    popularidade = _num_nao_negativo(doc.get('readinglog_count'))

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
        'adulto': eh_livro_adulto(subjects),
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
    por_id: dict[str, dict] = {}
    for doc in docs:
        if not elegivel_em_lote(doc):
            stats.registrar_pulados(1)
            continue
        olid = normalizar_openlibrary_key(doc.get('key'))
        if olid and olid not in por_id:
            por_id[olid] = doc

    if not por_id:
        return

    prontos: list[tuple[dict, dict | None]] = []
    for olid, obra, exc in executar_em_paralelo(
        list(por_id), lambda oid: buscar_obra(oid, limiter=limiter), workers,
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
