// Regras do Início que não dependem da tela.

import { diaIso } from './datas';
import { APRESENTACAO_DO_TIPO, type TipoMidia } from './estadoConsumo';

/** Quantos carrosséis "Porque você curte <gênero>" o Início mostra, no máximo. */
export const MAX_GENEROS_CURTIDOS = 2;

/** Gêneros de conteúdo sexual/erótico que não geram fileira "Porque você curte" no Início. */
export const GENEROS_OCULTOS_NO_INICIO = new Set(['ecchi', 'hentai', 'erotica']);

/** Gêneros em texto, como a API manda ("Ação, Drama"); null sem gênero. */
type ComGeneros = { generos: string | null };

/** Gêneros do mais frequente para o menos; no empate, ordem alfabética. */
function maisFrequentes(midias: ComGeneros[], limite: number): string[] {
  const contagem = new Map<string, number>();
  for (const { generos } of midias) {
    for (const genero of generos?.split(',') ?? []) {
      const nome = genero.trim();
      if (nome && !GENEROS_OCULTOS_NO_INICIO.has(nome.toLowerCase())) {
        contagem.set(nome, (contagem.get(nome) ?? 0) + 1);
      }
    }
  }
  return [...contagem]
    .sort(([a, na], [b, nb]) => nb - na || a.localeCompare(b, 'pt-BR'))
    .slice(0, limite)
    .map(([nome]) => nome);
}

/**
 * Gêneros dos carrosséis "Porque você curte <gênero>": os mais frequentes nos Itens da Lista;
 * sem Lista (ou sem gênero nela), os mais frequentes entre as Mídias populares.
 */
export function generosQueVoceCurte(
  lista: ComGeneros[],
  populares: ComGeneros[],
  limite = MAX_GENEROS_CURTIDOS,
): string[] {
  const daLista = maisFrequentes(lista, limite);
  return daLista.length ? daLista : maisFrequentes(populares, limite);
}

/**
 * Título do carrossel de "mais concluídos" (ordem `mais_concluidos`). Com um Tipo só, o verbo
 * dele; com Anime e Mangá juntos, nenhum dos dois verbos serve e fica "Mais concluídos",
 * do Status Concluído.
 */
export function rotuloMaisConcluidos(tipos: readonly TipoMidia[]): string {
  const rotulos = new Set(tipos.map((t) => APRESENTACAO_DO_TIPO[t].maisConcluidos));
  return rotulos.size === 1 ? [...rotulos][0]! : 'Mais concluídos';
}

/**
 * As Mídias de `midias` que não estão em `ja` (outro carrossel com a mesma ordem no backend,
 * ou a Lista). Sem `midias` (ainda carregando), lista vazia.
 */
export function foraDe<M extends { id_midia: string }>(
  midias: readonly M[] | undefined,
  ja: readonly { id_midia: string }[] | undefined,
): M[] {
  const ids = new Set(ja?.map((m) => m.id_midia));
  return (midias ?? []).filter((m) => !ids.has(m.id_midia));
}

/** As Mídias já lançadas até `hoje` (dia do aparelho); data futura ou ausente fica de fora. */
export function jaLancadas<M extends { data_lancamento: string | null }>(midias: M[], hoje = new Date()): M[] {
  const limite = diaIso(hoje);
  return midias.filter((m) => m.data_lancamento !== null && m.data_lancamento.slice(0, 10) <= limite);
}
