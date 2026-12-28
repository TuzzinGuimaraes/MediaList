import type { Midia, NotasDaMidia } from './tipos';
import { nomeDaSituacao, situacaoDe } from './situacao';

/** Os títulos de uma Mídia (CONTEXT.md: Título). */
export type TitulosDaMidia = Pick<Midia, 'titulo_ingles' | 'titulo_romaji' | 'titulo_original'>;

/**
 * O título exibido da Mídia (CONTEXT.md: Título): o inglês, senão o romanizado, senão o original;
 * vazio conta como ausente. Mesma regra do `titulo_exibido` do backend.
 */
export function tituloDaMidia(midia: TitulosDaMidia): string {
  return midia.titulo_ingles || midia.titulo_romaji || midia.titulo_original;
}

/** "nenhum episódio", "1 episódio", "3 episódios". */
export function contagemDeEpisodios(n: number): string {
  if (n === 0) return 'nenhum episódio';
  return n === 1 ? '1 episódio' : `${n} episódios`;
}

/** Os outros títulos que o Detalhe mostra abaixo do título exibido: o romanizado e o original,
 * nessa ordem, sem os vazios e sem repetir o exibido nem um ao outro. O inglês nunca entra: se
 * existe, é o exibido. */
export function outrosTitulos(midia: TitulosDaMidia): string[] {
  const exibido = tituloDaMidia(midia);
  const outros = [midia.titulo_romaji, midia.titulo_original].filter((t): t is string => !!t && t !== exibido);
  return [...new Set(outros)];
}

/** Uma nota pronta para a tela: rótulo inteiro (detalhe, leitor de tela) e curto (card). */
export type NotaExibida = { rotulo: string; curto: string; valor: string };

/** Rótulo da Nota média na tela. */
export const ROTULO_NOTA_MEDIA = 'Nota dos Usuários';

const comUmaCasa = (nota: number) => nota.toFixed(1);

/**
 * As notas que a Mídia mostra (CONTEXT.md: Nota média, Nota da fonte), cada uma com o seu
 * rótulo: a Nota média ("Nota dos Usuários") só existe com Avaliações, e o backend a manda
 * null sem elas; a Nota da fonte leva o nome da fonte ("Nota AniList", "Nota RAWG").
 * Sem nenhuma das duas, lista vazia.
 */
export function notasDaMidia(midia: NotasDaMidia): NotaExibida[] {
  const notas: NotaExibida[] = [];
  if (midia.nota_media != null) {
    notas.push({ rotulo: ROTULO_NOTA_MEDIA, curto: 'Usuários', valor: comUmaCasa(midia.nota_media) });
  }
  if (midia.nota_fonte != null) {
    const fonte = midia.origem_nota;
    notas.push({
      rotulo: fonte ? `Nota ${fonte}` : 'Nota da fonte',
      curto: fonte ?? 'Fonte',
      valor: comUmaCasa(midia.nota_fonte),
    });
  }
  return notas;
}

/** "Mais bem avaliadas": a Nota média, senão a Nota da fonte (mesma regra do backend). */
export function notaDeRanking(midia: Pick<NotasDaMidia, 'nota_media' | 'nota_fonte'>): number | null {
  return midia.nota_media ?? midia.nota_fonte ?? null;
}

type Atributo = [rotulo: string, valor: string | number | null | undefined];

/** Nomes na tela das Demografias (o enum da API vem em minúsculas). */
const NOMES_DEMOGRAFIA: Record<NonNullable<Midia['demografia']>, string> = {
  shounen: 'Shounen',
  shoujo: 'Shoujo',
  seinen: 'Seinen',
  josei: 'Josei',
  kodomomuke: 'Kodomomuke',
};

/** "2 h 15 min", "2 h", "45 min"; nulo ou zero fica fora. */
export function formatarDuracao(minutos: number | null | undefined): string | null {
  if (minutos == null || minutos <= 0) return null;
  const horas = Math.floor(minutos / 60);
  const resto = minutos % 60;
  if (horas === 0) return `${resto} min`;
  return resto === 0 ? `${horas} h` : `${horas} h ${resto} min`;
}

const nomesDeIdioma =
  typeof Intl !== 'undefined' && typeof Intl.DisplayNames === 'function'
    ? new Intl.DisplayNames(['pt-BR'], { type: 'language' })
    : null;

/** Código ISO 639-1 ("en", "ja", "pt") em português capitalizado; código desconhecido volta em maiúsculas. */
export function nomeDoIdioma(codigo: string | null | undefined): string | null {
  const limpo = codigo?.trim();
  if (!limpo) return null;
  try {
    const nome = nomesDeIdioma?.of(limpo);
    if (nome && nome.toLowerCase() !== limpo.toLowerCase()) {
      return nome.charAt(0).toUpperCase() + nome.slice(1);
    }
  } catch {
    // Código fora do padrão ISO cai no fallback em maiúsculas.
  }
  return limpo.toUpperCase();
}

const URL_TRAILER_YOUTUBE =
  /^https:\/\/(?:www\.youtube\.com\/watch\?v=|youtu\.be\/|www\.youtube-nocookie\.com\/embed\/)([A-Za-z0-9_-]{1,64})$/;

/** Extrai o ID de um trailer do YouTube (watch, youtu.be ou embed); outra URL vira null. */
export function idYoutubeDoTrailer(url: string | null | undefined): string | null {
  if (!url) return null;
  const match = URL_TRAILER_YOUTUBE.exec(url.trim());
  return match?.[1] ?? null;
}

/** URL de embed privacy-enhanced (`youtube-nocookie.com`) para o player de trailer; null se inválida. */
export function urlEmbedTrailer(url: string | null | undefined): string | null {
  const id = idYoutubeDoTrailer(url);
  return id ? `https://www.youtube-nocookie.com/embed/${id}?rel=0` : null;
}

/** Atributos específicos do Tipo de mídia; os vazios ficam de fora. O status de lançamento aparece como
 * "Situação", com o nome legível, porque "Status" na tela é o Estado de consumo. */
export function atributosDoTipo(midia: Midia): [string, string][] {
  const situacao = situacaoDe(midia);
  const nomeSituacao = situacao && nomeDaSituacao(situacao);
  const porTipo: Record<Midia['tipo'], Atributo[]> = {
    anime: [
      ['Episódios', midia.numero_episodios],
      ['Situação', nomeSituacao],
      ['Estúdio', midia.estudio],
    ],
    manga: [
      ['Capítulos', midia.numero_capitulos],
      ['Volumes', midia.numero_volumes],
      ['Situação', nomeSituacao],
      ['Autor', midia.autor],
      ['Demografia', midia.demografia && NOMES_DEMOGRAFIA[midia.demografia]],
    ],
    jogo: [
      ['Plataformas', midia.plataformas],
      ['Situação', nomeSituacao],
      ['Desenvolvedor', midia.desenvolvedor],
      ['Publicadora', midia.publicadora],
    ],
    filme: [
      ['Duração', formatarDuracao(midia.duracao_minutos)],
      ['Diretor', midia.diretor],
      ['Situação', nomeSituacao],
      ['Idioma original', nomeDoIdioma(midia.idioma_original)],
    ],
    serie: [
      ['Temporadas', midia.numero_temporadas],
      ['Episódios', midia.numero_episodios],
      ['Situação', nomeSituacao],
      ['Duração', formatarDuracao(midia.duracao_episodio)],
      ['Emissora', midia.emissora],
      ['Criador', midia.criador],
      ['Idioma original', nomeDoIdioma(midia.idioma_original)],
    ],
    livro: [
      ['Páginas', midia.numero_paginas],
      ['Autor', midia.autor],
      ['Idioma original', nomeDoIdioma(midia.idioma_original)],
    ],
  };
  return (porTipo[midia.tipo] ?? [])
    .filter(([, valor]) => valor != null && valor !== '')
    .map(([rotulo, valor]) => [rotulo, String(valor)]);
}
