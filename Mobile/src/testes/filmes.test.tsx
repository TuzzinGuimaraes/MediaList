import { screen, within } from 'expo-router/testing-library';

import type { Midia, RespostaGeneros } from '../api/tipos';
import { pagina as paginaDe } from './contrato';
import { simularFetch } from './fetchSimulado';
import { anime } from './midias';
import { trocarRecorte } from './recorte';
import { abrirLogado } from './sessao';

const filme: Midia = {
  ...anime({
    id_midia: 'MID-FILME-1',
    tipo: 'filme',
    titulo_original: 'La Haine',
    titulo_ingles: 'La Haine',
    titulo_romaji: null,
    nota_fonte: 8.1,
    origem_nota: 'TMDB',
    status_anime: null,
    status_filme: 'lancado',
    status_catalogo: 'lancado',
    numero_episodios: null,
    duracao_minutos: 98,
    diretor: 'Mathieu Kassovitz',
    idioma_original: 'fr',
  }),
};

function generos(...nomes: string[]): { status: 200; corpo: RespostaGeneros } {
  return {
    status: 200,
    corpo: {
      generos: nomes.map((nome_genero, i) => ({
        id_genero: String(i + 1),
        nome_genero,
        aplicavel_a: ['filme'],
      })),
    },
  };
}

describe('Filmes no Mobile', () => {
  it('permite trocar para o Recorte Filmes no Explorar', async () => {
    simularFetch({
      'GET /midias?tipo=anime&pagina=1&por_pagina=24': paginaDe([anime()], { pagina: 1, por_pagina: 24 }),
      'GET /generos?tipo=anime': generos('Ação'),
      'GET /midias?tipo=filme&pagina=1&por_pagina=24': paginaDe([filme], { pagina: 1, por_pagina: 24 }),
      'GET /generos?tipo=filme': generos('Drama'),
    });

    await abrirLogado('/explorar');
    await screen.findByRole('link', { name: /Sousou no Frieren/ });

    await trocarRecorte('Filmes');

    const resultados = await screen.findByLabelText('Resultados');
    expect(await within(resultados).findByRole('link', { name: 'La Haine, Filme' })).toBeOnTheScreen();
  });
});
