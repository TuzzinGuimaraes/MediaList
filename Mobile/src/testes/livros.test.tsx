import { screen, within } from 'expo-router/testing-library';

import type { RespostaGeneros } from '../api/tipos';
import { pagina as paginaDe } from './contrato';
import { simularFetch } from './fetchSimulado';
import { anime, livro as criarLivro } from './midias';
import { trocarRecorte } from './recorte';
import { abrirLogado } from './sessao';

const livro = criarLivro({ id_midia: 'MID-LIVRO-1' });

function generos(...nomes: string[]): { status: 200; corpo: RespostaGeneros } {
  return {
    status: 200,
    corpo: {
      generos: nomes.map((nome_genero, i) => ({
        id_genero: String(i + 1),
        nome_genero,
        aplicavel_a: ['livro'],
      })),
    },
  };
}

describe('Livros no Mobile', () => {
  it('permite trocar para o Recorte Livros no Explorar', async () => {
    simularFetch({
      'GET /midias?tipo=anime&pagina=1&por_pagina=24': paginaDe([anime()], { pagina: 1, por_pagina: 24 }),
      'GET /generos?tipo=anime': generos('Ação'),
      'GET /midias?tipo=livro&pagina=1&por_pagina=24': paginaDe([livro], { pagina: 1, por_pagina: 24 }),
      'GET /generos?tipo=livro': generos('Psicologia'),
    });

    await abrirLogado('/explorar');
    await screen.findByRole('link', { name: /Sousou no Frieren/ });

    await trocarRecorte('Livros');

    const resultados = await screen.findByLabelText('Resultados');
    expect(await within(resultados).findByRole('link', { name: 'Atomic Habits, Livro' })).toBeOnTheScreen();
  });

  it('exibe Detalhe do livro com Páginas, Autor e Nota Open Library', async () => {
    simularFetch({
      'GET /midias/MID-LIVRO-1': { status: 200, corpo: { ...livro, avaliacoes: [], atualizacoes: [] } },
      'GET /midias/MID-LIVRO-1/avaliacoes?pagina=1&por_pagina=20': paginaDe([], { pagina: 1, por_pagina: 20 }),
      'GET /midias/MID-LIVRO-1/notas': { status: 200, corpo: { distribuicao: [], minha_avaliacao: null } },
      'GET /midias/MID-LIVRO-1/distribuicao': { status: 200, corpo: { distribuicao: [] } },
      'GET /midias/MID-LIVRO-1/relacoes': { status: 200, corpo: { relacoes: [] } },
      'GET /lista': { status: 200, corpo: { lista: [] } },
    });

    await abrirLogado('/midia/MID-LIVRO-1');

    expect(await screen.findByRole('header', { name: 'Atomic Habits' })).toBeOnTheScreen();
    expect(screen.getByText('322')).toBeOnTheScreen();
    expect(screen.getByText('James Clear')).toBeOnTheScreen();
    expect(screen.getByText('Nota Open Library')).toBeOnTheScreen();
  });
});
