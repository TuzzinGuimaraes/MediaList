"""
Entrypoint dos importadores.
"""
from __future__ import annotations

import argparse
import sys

from importacao import relacoes, serie_jogos
from importacao.anilist import PAGINAS_ATUALIZACAO, TEMPORADAS
from importacao.importar_animes import importar_animes
from importacao.importar_filmes import importar_filmes
from importacao.importar_jogos import importar_jogos
from importacao.importar_livros import importar_livros
from importacao.importar_mangas import importar_mangas
from importacao.importar_series import importar_series
from importacao.utils import ImportStats, configurar_log, logger, registrar_falha_importacao


def executar_importacao(tipo_midia: str, origem: str, funcao, *args, **kwargs) -> tuple[ImportStats, bool]:
    """Executa uma importação isolando falhas fatais por etapa."""
    try:
        resultado = funcao(*args, **kwargs)
        return resultado, False
    except Exception as exc:
        registrar_falha_importacao(
            tipo_midia=tipo_midia,
            origem=origem,
            exc=exc,
            identificador='execucao',
            titulo=f'importacao_{tipo_midia}',
            extra={'etapa': 'execucao'},
        )
        logger.exception('Falha fatal na importação de %s.', tipo_midia)
        stats = ImportStats(tipo_midia=tipo_midia, origem=origem)
        stats.registrar_falha()
        return stats, True


def carregar_relacoes(tipo: str) -> None:
    """A carga única das Relações e recomendações (`--so-relacoes`) de anime e mangá; sai com erro
    se um lote falhou."""
    resumo, houve_erro_fatal = [], False
    for tipo_midia in ('anime', 'manga'):
        if tipo in (tipo_midia, 'todos'):
            print(f'=== Carregando as Relações de {tipo_midia} (AniList) ===')
            stats, erro_fatal = executar_importacao(tipo_midia, 'AniList', relacoes.carregar, tipo_midia)
            resumo.append(stats)
            houve_erro_fatal = houve_erro_fatal or erro_fatal
    if tipo in ('jogo', 'filme', 'serie', 'livro'):
        print(f'{tipo.capitalize()} não tem carga única de Relações.')

    print('=== Resumo da carga das Relações ===')
    for stats in resumo:
        print(stats.resumo())
    if houve_erro_fatal or any(stats.paginas_com_falha for stats in resumo):
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description='Importador de mídias para MediaList DB')
    parser.add_argument(
        '--tipo', choices=['anime', 'manga', 'jogo', 'filme', 'serie', 'livro', 'todos'], default='todos',
    )
    parser.add_argument(
        '--paginas', type=int, default=20,
        help='Páginas a importar a partir do cursor de cada Tipo de mídia (no AniList, as do crescimento)',
    )
    parser.add_argument(
        '--paginas-atualizacao', type=int, default=PAGINAS_ATUALIZACAO,
        help='AniList: páginas da atualização das populares (rodízio pelas páginas 1–100)',
    )
    parser.add_argument(
        '--temporadas', type=int, default=TEMPORADAS,
        help='Anime: Temporadas trazidas inteiras, a atual e as seguintes (0 desliga)',
    )
    parser.add_argument(
        '--do-inicio', action='store_true',
        help='Ignora o cursor da Importação e recomeça do início (no AniList, as duas passadas)',
    )
    parser.add_argument('--workers', type=int, default=4, help='Concorrência para etapas paralelizáveis')
    parser.add_argument(
        '--serie-jogos', type=int, default=serie_jogos.LIMITE,
        help='Jogo: jogos da passada lenta da série (os do Catálogo sem contagem da série; 0 desliga)',
    )
    parser.add_argument(
        '--so-relacoes', action='store_true',
        help='Anime e mangá: carga única das Relações e recomendações de todo o Catálogo, sem gravar '
             'as Mídias (jogo: nada)',
    )
    args = parser.parse_args()
    configurar_log()

    if args.so_relacoes:
        carregar_relacoes(args.tipo)
        return

    resumo = []
    houve_erro_fatal = False

    if args.tipo in ('anime', 'todos'):
        print('=== Importando Animes (AniList) ===')
        stats, erro_fatal = executar_importacao(
            'anime', 'AniList', importar_animes, paginas=args.paginas,
            paginas_atualizacao=args.paginas_atualizacao, temporadas=args.temporadas, do_inicio=args.do_inicio,
        )
        resumo.append(stats)
        houve_erro_fatal = houve_erro_fatal or erro_fatal

    if args.tipo in ('manga', 'todos'):
        print('=== Importando Mangás (AniList) ===')
        stats, erro_fatal = executar_importacao(
            'manga', 'AniList', importar_mangas, paginas=args.paginas,
            paginas_atualizacao=args.paginas_atualizacao, do_inicio=args.do_inicio,
        )
        resumo.append(stats)
        houve_erro_fatal = houve_erro_fatal or erro_fatal

    if args.tipo in ('jogo', 'todos'):
        print('=== Importando Jogos (RAWG) ===')
        stats, erro_fatal = executar_importacao(
            'jogo', 'RAWG', importar_jogos, paginas=args.paginas, workers=args.workers,
            do_inicio=args.do_inicio,
        )
        resumo.append(stats)
        houve_erro_fatal = houve_erro_fatal or erro_fatal

        if args.serie_jogos > 0:
            print('=== Passada lenta da série dos jogos (RAWG) ===')
            stats, erro_fatal = executar_importacao('jogo', 'RAWG', serie_jogos.passada, limite=args.serie_jogos)
            resumo.append(stats)
            houve_erro_fatal = houve_erro_fatal or erro_fatal

    if args.tipo in ('filme', 'todos'):
        print('=== Importando Filmes (TMDB) ===')
        stats, erro_fatal = executar_importacao(
            'filme', 'TMDB', importar_filmes, paginas=args.paginas,
            paginas_atualizacao=args.paginas_atualizacao, workers=args.workers, do_inicio=args.do_inicio,
        )
        resumo.append(stats)
        houve_erro_fatal = houve_erro_fatal or erro_fatal

    if args.tipo in ('serie', 'todos'):
        print('=== Importando Séries (TMDB) ===')
        stats, erro_fatal = executar_importacao(
            'serie', 'TMDB', importar_series, paginas=args.paginas,
            paginas_atualizacao=args.paginas_atualizacao, workers=args.workers, do_inicio=args.do_inicio,
        )
        resumo.append(stats)
        houve_erro_fatal = houve_erro_fatal or erro_fatal

    if args.tipo in ('livro', 'todos'):
        print('=== Importando Livros (Open Library) ===')
        stats, erro_fatal = executar_importacao(
            'livro', 'Open Library', importar_livros, paginas=args.paginas,
            workers=min(args.workers, 2), do_inicio=args.do_inicio,
        )
        resumo.append(stats)
        houve_erro_fatal = houve_erro_fatal or erro_fatal

    print('=== Resumo da importação ===')
    for stats in resumo:
        print(stats.resumo())

    # Página com falha é a fonte fora do ar (ou o cursor parado): sai com erro
    # para o workflow importacao ficar vermelho. Falha de um item isolado, não.
    if houve_erro_fatal or any(stats.paginas_com_falha for stats in resumo):
        sys.exit(1)


if __name__ == '__main__':
    main()
