"""Letterboxd: importação via arquivo `.zip` oficial exportado pelo Usuário (spec `filmes`, ADR 0016).

O Letterboxd não tem API pública aberta e proíbe scraping nos Termos de Uso. O Usuário exporta
seus dados em `Settings -> Data -> Export Your Data` (`.zip`) e envia pelo Web.

Arquivos lidos no `.zip`:
- `watched.csv`: filmes assistidos (`Date, Name, Year, Letterboxd URI`).
- `watchlist.csv`: filmes planejados (`Date, Name, Year, Letterboxd URI`).
- `ratings.csv`: notas 0.5..5.0 (`Date, Name, Year, Letterboxd URI, Rating`).
- `diary.csv`: datas e rewatches (`Date, Name, Year, Letterboxd URI, Rating, Rewatch, Tags, Watched Date`).
`likes/films.csv` e `reviews.csv` são ignorados deliberadamente (ADR 0015 / ADR 0016).

Casamento seguro (sem palpite):
1. Catálogo local (título normalizado + ano exato, candidato único).
2. Busca no TMDB (título normalizado + ano exato único; fallback ±1 ano só se título idêntico e único).
3. Vínculo global (`vinculos_origem`) como reserva (executado por `integracoes.casamento`).
4. Restante vai para Não encontrados com link `https://boxd.it/...`.
"""
from __future__ import annotations

import csv
import io
import logging
import re
import time
import zipfile
from dataclasses import dataclass

import banco
from importacao.importar_filmes import buscar_detalhe_filme, buscar_filmes_tmdb, token_tmdb
from importacao.importar_jogos import titulo_normalizado
from importacao.utils import RateLimiter, executar_em_paralelo, ocultar_segredos
from integracoes import prazo
from integracoes.mapeamento import nota_letterboxd
from integracoes.plataforma import (
    Conta,
    ErroDaIntegracao,
    ItemDeOrigem,
    RefCatalogo,
    conferir_tamanho,
    link_seguro,
)
from schemas.estado_consumo import CONCLUIDO, PLANEJADO

logger = logging.getLogger(__name__)

LIMITE_ZIP = 10 * 1024 * 1024
LIMITE_ZIP_DESCOMPRIMIDO = 40 * 1024 * 1024
ORCAMENTO_BUSCA_SEGUNDOS = 22.0
WORKERS_TMDB = 6

MENSAGEM_ARQUIVO = 'Arquivo inválido: envie o arquivo .zip exportado do Letterboxd (Export Your Data).'
MENSAGEM_GRANDE = 'O arquivo passa de 10 MB.'
MENSAGEM_SEM_FILMES = 'O arquivo .zip não contém watched.csv, watchlist.csv, ratings.csv nem diary.csv.'

_ARQUIVOS_ALVO = frozenset({'watched.csv', 'watchlist.csv', 'ratings.csv', 'diary.csv'})
_BOXD_URI = re.compile(r'^https?://boxd\.it/([A-Za-z0-9_-]{2,40})/?$', re.IGNORECASE)
_FILM_URI = re.compile(r'^https?://(?:www\.)?letterboxd\.com/film/([A-Za-z0-9_-]{1,80})/?$', re.IGNORECASE)
_DATA_ISO = re.compile(r'^\d{4}-\d{2}-\d{2}$')


class ArquivoInvalido(ErroDaIntegracao):
    """O arquivo enviado não é um `.zip` do Letterboxd legível com segurança."""


class ArquivoGrandeDemais(ArquivoInvalido):
    """O `.zip` (ou os CSVs descomprimidos) passa do limite."""


@dataclass
class _FilmeExportado:
    nome: str
    ano: int | None
    origem_id: str
    link: str | None
    assistido: bool = False
    watchlist: bool = False
    nota: float | None = None
    data_conclusao: str | None = None
    entradas_diario: int = 0
    rewatches_marcados: int = 0


def _normalizar_caminho_zip(nome: str) -> str | None:
    limpo = nome.replace('\\', '/').strip('/')
    if not limpo or limpo.startswith('__MACOSX/'):
        return None
    partes = limpo.split('/')
    if any(p in ('', '.', '..') for p in partes):
        raise ArquivoInvalido(MENSAGEM_ARQUIVO)
    # Ignora pastas auxiliares do export (`deleted/`, `orphaned/`, `likes/`, `lists/`).
    if len(partes) == 1 and partes[0] in _ARQUIVOS_ALVO:
        return partes[0]
    if len(partes) == 2 and partes[1] in _ARQUIVOS_ALVO and partes[0] not in ('deleted', 'orphaned', 'likes', 'lists'):
        return partes[1]
    return None


def _ler_csvs_do_zip(conteudo: bytes) -> dict[str, list[dict[str, str]]]:
    """Extrai com segurança apenas os 4 CSVs alvo, protegendo contra zip-bomb e path traversal."""
    if len(conteudo) > LIMITE_ZIP:
        raise ArquivoGrandeDemais(MENSAGEM_GRANDE)
    try:
        zf = zipfile.ZipFile(io.BytesIO(conteudo))
    except zipfile.BadZipFile as exc:
        raise ArquivoInvalido(MENSAGEM_ARQUIVO) from exc

    lidos: dict[str, list[dict[str, str]]] = {}
    total_descomprimido = 0
    with zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            alvo = _normalizar_caminho_zip(info.filename)
            if alvo is None or alvo in lidos:
                continue
            chunks: list[bytes] = []
            with zf.open(info, 'r') as entrada:
                while True:
                    pedaco = entrada.read(64 * 1024)
                    if not pedaco:
                        break
                    total_descomprimido += len(pedaco)
                    if total_descomprimido > LIMITE_ZIP_DESCOMPRIMIDO:
                        raise ArquivoGrandeDemais('O conteúdo do .zip passa do limite permitido.')
                    chunks.append(pedaco)
            texto = b''.join(chunks).decode('utf-8-sig', errors='replace')
            lidos[alvo] = list(csv.DictReader(io.StringIO(texto)))

    if not lidos:
        raise ArquivoInvalido(MENSAGEM_SEM_FILMES)
    return lidos


def _ano(valor: str | None) -> int | None:
    texto = (valor or '').strip()
    if texto.isdigit():
        n = int(texto)
        if 1850 <= n <= 2100:
            return n
    return None


def _data(valor: str | None) -> str | None:
    texto = (valor or '').strip()
    return texto if _DATA_ISO.match(texto) else None


def _uri_para_id_e_link(uri: str | None, nome: str, ano: int | None) -> tuple[str, str | None]:
    texto = (uri or '').strip()
    m_boxd = _BOXD_URI.match(texto)
    if m_boxd:
        codigo = m_boxd.group(1)
        return f'boxd:{codigo}', f'https://boxd.it/{codigo}'
    m_film = _FILM_URI.match(texto)
    if m_film:
        slug = m_film.group(1)
        return f'film:{slug}', f'https://letterboxd.com/film/{slug}/'
    base = f'{titulo_normalizado(nome)[:48]}:{ano or ""}'
    return f'filme:{base}', link_seguro(texto)


def extrair_filmes_do_zip(conteudo: bytes) -> list[_FilmeExportado]:
    """Mescla `watched.csv`, `watchlist.csv`, `ratings.csv` e `diary.csv` num registro por filme.

    Chave primária: `origem_id` da URI do filme (`boxd:`/`film:`), preservando filmes distintos
    com mesmo título e ano; `diary.csv` (cujo URI aponta para a entrada do diário) casa por
    `(titulo_normalizado, ano)` somente quando único.
    """
    csvs = _ler_csvs_do_zip(conteudo)
    por_id: dict[str, _FilmeExportado] = {}
    por_titulo_ano: dict[tuple[str, int | None], list[str]] = {}

    def registrar_filme(nome: str, ano: int | None, uri: str | None) -> _FilmeExportado | None:
        nome_limpo = (nome or '').strip()
        norm = titulo_normalizado(nome_limpo)
        if not norm:
            return None
        origem_id, link = _uri_para_id_e_link(uri, nome_limpo, ano)
        existente = por_id.get(origem_id)
        if existente is None:
            existente = _FilmeExportado(nome=nome_limpo, ano=ano, origem_id=origem_id, link=link)
            por_id[origem_id] = existente
            por_titulo_ano.setdefault((norm, ano), []).append(origem_id)
        return existente

    def obter_para_diario(nome: str, ano: int | None, uri: str | None) -> _FilmeExportado | None:
        nome_limpo = (nome or '').strip()
        norm = titulo_normalizado(nome_limpo)
        if not norm:
            return None
        candidatos = por_titulo_ano.get((norm, ano)) or []
        if len(candidatos) == 1:
            return por_id[candidatos[0]]
        if len(candidatos) > 1:
            # Dois filmes diferentes com mesmo título e ano: não adivinhar a qual entrada o diário pertence.
            return None
        origem_id, _ = _uri_para_id_e_link(None, nome_limpo, ano)
        existente = por_id.get(origem_id)
        if existente is None:
            link = link_seguro((uri or '').strip())
            existente = _FilmeExportado(nome=nome_limpo, ano=ano, origem_id=origem_id, link=link)
            por_id[origem_id] = existente
            por_titulo_ano.setdefault((norm, ano), []).append(origem_id)
        return existente

    for linha in csvs.get('watched.csv', []):
        reg = registrar_filme(linha.get('Name', ''), _ano(linha.get('Year')), linha.get('Letterboxd URI'))
        if reg:
            reg.assistido = True

    for linha in csvs.get('ratings.csv', []):
        reg = registrar_filme(linha.get('Name', ''), _ano(linha.get('Year')), linha.get('Letterboxd URI'))
        if reg:
            reg.assistido = True
            nota = nota_letterboxd(linha.get('Rating'))
            if nota is not None:
                reg.nota = nota

    for linha in csvs.get('watchlist.csv', []):
        reg = registrar_filme(linha.get('Name', ''), _ano(linha.get('Year')), linha.get('Letterboxd URI'))
        if reg:
            reg.watchlist = True

    for linha in csvs.get('diary.csv', []):
        reg = obter_para_diario(linha.get('Name', ''), _ano(linha.get('Year')), linha.get('Letterboxd URI'))
        if not reg:
            continue
        reg.assistido = True
        reg.entradas_diario += 1
        if (linha.get('Rewatch') or '').strip().lower() == 'yes':
            reg.rewatches_marcados += 1
        data_visto = _data(linha.get('Watched Date')) or _data(linha.get('Date'))
        if data_visto and (reg.data_conclusao is None or data_visto > reg.data_conclusao):
            reg.data_conclusao = data_visto
        if reg.nota is None:
            nota = nota_letterboxd(linha.get('Rating'))
            if nota is not None:
                reg.nota = nota

    filmes = list(por_id.values())
    conferir_tamanho(len(filmes))
    return filmes


def _para_item(reg: _FilmeExportado, catalogo: RefCatalogo | None = None) -> ItemDeOrigem:
    estado = CONCLUIDO if reg.assistido else PLANEJADO
    recontagem = max(reg.rewatches_marcados, max(reg.entradas_diario - 1, 0)) if reg.assistido else 0
    return ItemDeOrigem(
        origem_id=reg.origem_id,
        tipo='filme',
        titulo=f'{reg.nome} ({reg.ano})' if reg.ano else reg.nome,
        link=reg.link,
        status=estado,
        nota=reg.nota,
        data_conclusao=reg.data_conclusao if estado == CONCLUIDO else None,
        recontagem=recontagem if recontagem > 0 else None,
        catalogo=catalogo,
    )


def _catalogo_local_por_titulo_ano(anos: set[int]) -> dict[tuple[str, int], set[str]]:
    """Mapa `(titulo_normalizado, ano) -> {id_midia}` dos filmes já presentes no Catálogo."""
    if not anos:
        return {}
    linhas = banco.consultar(
        """
        SELECT m.id_midia::text AS id_midia, m.titulo_ingles, m.titulo_original,
               EXTRACT(YEAR FROM m.data_lancamento)::int AS ano
        FROM midias m
        JOIN filmes f ON f.id_midia = m.id_midia
        WHERE m.data_lancamento IS NOT NULL
          AND EXTRACT(YEAR FROM m.data_lancamento)::int = ANY(%s)
        """,
        (sorted(anos),),
    )
    indice: dict[tuple[str, int], set[str]] = {}
    for linha in linhas:
        ano = linha['ano']
        for campo in ('titulo_ingles', 'titulo_original'):
            norm = titulo_normalizado(linha.get(campo))
            if norm:
                indice.setdefault((norm, ano), set()).add(linha['id_midia'])
    return indice


def _ano_tmdb(item: dict) -> int | None:
    return _ano(str(item.get('release_date') or '')[:4])


def _classificar_candidatos_tmdb(nome: str, ano: int | None, resultados: list[dict]) -> tuple[list[int], list[int]]:
    alvo = titulo_normalizado(nome)
    if not alvo or ano is None:
        return [], []
    exatos: list[int] = []
    vizinhos: list[int] = []
    vistos: set[int] = set()
    for r in resultados:
        if not isinstance(r, dict) or r.get('adult'):
            continue
        mid = r.get('id')
        if not isinstance(mid, int) or mid <= 0 or mid in vistos:
            continue
        vistos.add(mid)
        titulos = {titulo_normalizado(r.get('title')), titulo_normalizado(r.get('original_title'))}
        if alvo not in titulos:
            continue
        ano_r = _ano_tmdb(r)
        if ano_r == ano:
            exatos.append(mid)
        elif ano_r is not None and abs(ano_r - ano) == 1:
            vizinhos.append(mid)
    return exatos, vizinhos


def escolher_candidato_tmdb(nome: str, ano: int | None, resultados: list[dict]) -> int | None:
    """Devolve `tmdb_id` somente quando há match inequívoco (ano exato único, ou ±1 ano único)."""
    exatos, vizinhos = _classificar_candidatos_tmdb(nome, ano, resultados)
    if len(exatos) == 1:
        return exatos[0]
    if len(exatos) > 1:
        return None
    if len(vizinhos) == 1:
        return vizinhos[0]
    return None


def _buscar_no_tmdb(
    reg: _FilmeExportado,
    *,
    limiter: RateLimiter,
    buscar_busca=buscar_filmes_tmdb,
    buscar_detalhe=buscar_detalhe_filme,
) -> RefCatalogo | None:
    if reg.ano is None:
        return None
    resultados = buscar_busca(reg.nome, reg.ano, limiter=limiter)
    exatos, vizinhos = _classificar_candidatos_tmdb(reg.nome, reg.ano, resultados)
    if len(exatos) > 1:
        # Ambíguo no ano exato: não tentar fallback ±1 ano nem palpitar.
        return None
    tmdb_id = exatos[0] if len(exatos) == 1 else (vizinhos[0] if len(vizinhos) == 1 else None)
    if tmdb_id is None:
        # Fallback controlado ±1 ano (só quando não houve nenhum candidato no ano exato).
        resultados_amplos = buscar_busca(reg.nome, None, limiter=limiter)
        tmdb_id = escolher_candidato_tmdb(reg.nome, reg.ano, resultados_amplos)
    if tmdb_id is None:
        return None
    detalhe = buscar_detalhe(tmdb_id, limiter=limiter)
    if not detalhe or detalhe.get('adult'):
        return None
    return RefCatalogo('tmdb', str(tmdb_id), dados=detalhe)


def casar_do_zip(
    conteudo: bytes,
    *,
    carregar_local=_catalogo_local_por_titulo_ano,
    buscar_busca=buscar_filmes_tmdb,
    buscar_detalhe=buscar_detalhe_filme,
    orcamento_segundos: float = ORCAMENTO_BUSCA_SEGUNDOS,
) -> tuple[list[ItemDeOrigem], int]:
    """Lê o `.zip` e casa os filmes (local primeiro, TMDB paralelo dentro do orçamento).

    Devolve `(itens_para_previa, pendentes)`.
    """
    filmes = extrair_filmes_do_zip(conteudo)
    anos = {f.ano for f in filmes if f.ano is not None}
    local_idx = carregar_local(anos)

    itens: list[ItemDeOrigem] = []
    faltantes: list[_FilmeExportado] = []
    for reg in filmes:
        chave = (titulo_normalizado(reg.nome), reg.ano)
        ids_locais = local_idx.get(chave) if reg.ano is not None else None
        if ids_locais and len(ids_locais) == 1:
            id_midia = next(iter(ids_locais))
            itens.append(_para_item(reg, RefCatalogo('midia', id_midia)))
        else:
            faltantes.append(reg)

    if not faltantes:
        return itens, 0

    if not token_tmdb():
        # Sem TMDB configurado, todos os ausentes passam pelos Vínculos globais e Não encontrados.
        itens.extend(_para_item(reg) for reg in faltantes)
        return itens, 0

    restante_req = prazo.restante()
    limite_tempo = (
        min(orcamento_segundos, max(restante_req - 4.0, 2.0))
        if restante_req is not None
        else orcamento_segundos
    )
    fim_orcamento = time.monotonic() + limite_tempo
    limiter = RateLimiter(0.05)

    pendentes = 0
    idx = 0
    lote_tam = WORKERS_TMDB * 2
    while idx < len(faltantes):
        if time.monotonic() >= fim_orcamento:
            pendentes = len(faltantes) - idx
            break
        lote = faltantes[idx : idx + lote_tam]
        idx += len(lote)
        for reg, ref, exc in executar_em_paralelo(
            lote,
            lambda r: _buscar_no_tmdb(r, limiter=limiter, buscar_busca=buscar_busca, buscar_detalhe=buscar_detalhe),
            WORKERS_TMDB,
        ):
            if exc is not None:
                logger.warning(
                    'Falha ao buscar "%s" (%s) no TMDB: %s', reg.nome, reg.ano, ocultar_segredos(str(exc)),
                )
                ref = None
            itens.append(_para_item(reg, ref))

    return itens, pendentes


class Letterboxd:
    """Plataforma Letterboxd: importação por arquivo `.zip` oficial (sem perfil conectável)."""

    nome = 'letterboxd'
    rotulo = 'Letterboxd'

    def disponivel(self) -> bool:
        return True

    def conectar(self, identificador: str) -> Conta:
        raise ArquivoInvalido('O Letterboxd é importado enviando o arquivo .zip exportado no Web.')

    def ler(self, conta: Conta) -> list[ItemDeOrigem]:
        raise ArquivoInvalido('O Letterboxd é importado enviando o arquivo .zip exportado no Web.')

    def itens_do_zip(self, conteudo: bytes) -> tuple[list[ItemDeOrigem], int]:
        return casar_do_zip(conteudo)
