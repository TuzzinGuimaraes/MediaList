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

    await trocarRecorte('Filmes & Séries');

    const resultados = await screen.findByLabelText('Resultados');
    expect(await within(resultados).findByRole('link', { name: 'La Haine, Filme' })).toBeOnTheScreen();
  });

  it('exibe player embutido de trailer no Detalhe quando há URL válida do YouTube', async () => {
    simularFetch({
      'GET /midias/MID-FILME-1': {
        status: 200,
        corpo: {
          ...filme,
          trailer_url: 'https://www.youtube.com/watch?v=abcDEF123_-',
          avaliacoes: [],
          atualizacoes: [],
        },
      },
      'GET /midias/MID-FILME-1/avaliacoes?pagina=1&por_pagina=20': paginaDe([], { pagina: 1, por_pagina: 20 }),
      'GET /midias/MID-FILME-1/notas': { status: 200, corpo: { distribuicao: [], minha_avaliacao: null } },
      'GET /midias/MID-FILME-1/distribuicao': { status: 200, corpo: { distribuicao: [] } },
      'GET /midias/MID-FILME-1/relacoes': { status: 200, corpo: { relacoes: [] } },
      'GET /lista': { status: 200, corpo: { lista: [] } },
    });

    await abrirLogado('/midia/MID-FILME-1');
    const player = await screen.findByLabelText('Trailer de La Haine');
    expect(player.props.source).toEqual({
      uri: 'https://www.youtube-nocookie.com/embed/abcDEF123_-?rel=0',
      headers: { Referer: 'https://dev.medialist.app' },
    });
    expect(screen.queryByRole('link', { name: 'Assistir trailer' })).toBeNull();
  });

  it('omite a seção Trailer no Detalhe quando não há trailer válido', async () => {
    simularFetch({
      'GET /midias/MID-FILME-1': {
        status: 200,
        corpo: { ...filme, trailer_url: 'https://exemplo.com/trailer', avaliacoes: [], atualizacoes: [] },
      },
      'GET /midias/MID-FILME-1/avaliacoes?pagina=1&por_pagina=20': paginaDe([], { pagina: 1, por_pagina: 20 }),
      'GET /midias/MID-FILME-1/notas': { status: 200, corpo: { distribuicao: [], minha_avaliacao: null } },
      'GET /midias/MID-FILME-1/distribuicao': { status: 200, corpo: { distribuicao: [] } },
      'GET /midias/MID-FILME-1/relacoes': { status: 200, corpo: { relacoes: [] } },
      'GET /lista': { status: 200, corpo: { lista: [] } },
    });

    await abrirLogado('/midia/MID-FILME-1');
    await screen.findByRole('header', { name: 'La Haine' });
    expect(screen.queryByLabelText('Trailer de La Haine')).toBeNull();
  });
});
