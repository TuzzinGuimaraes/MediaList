import { screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { abrirLogado } from '../testes/app';
import { rotasDaLista, umaMidia, umItem } from './lista/fixtures';

const breakingBad = umaMidia({
  id_midia: 'MID-SERIE-1',
  tipo: 'serie',
  titulo_ingles: 'Breaking Bad',
  titulo_original: 'Breaking Bad',
  sinopse: 'A chemistry teacher turns to manufacturing meth.',
  data_lancamento: '2008-01-20',
  nota_fonte: 8.9,
  origem_nota: 'TMDB',
  status_anime: null,
  status_filme: null,
  status_serie: 'em_exibicao',
  status_catalogo: 'em_exibicao',
  numero_temporadas: 5,
  numero_episodios: 62,
  episodios_lancados: 14,
  proximo_episodio_em: '2026-12-20T00:00:00Z',
  duracao_episodio: 47,
  emissora: 'AMC',
  criador: 'Vince Gilligan',
  idioma_original: 'en',
  trailer_url: 'https://www.youtube.com/watch?v=HhesaQXLuRY',
  generos: 'Drama, Crime',
  generos_lista: ['Drama', 'Crime'],
});

const itemSerie = umItem({
  ...breakingBad,
  id_lista: 'LST-SERIE-1',
  status_consumo: 'assistindo',
  progresso_atual: 10,
  progresso_total: 62,
  nota_usuario: 9.5,
  total_rewatches: 0,
});

describe('Séries no Web', () => {
  it('Recorte Filmes & Séries permite trocar para Série no Explorar e filtrar por Emissora', async () => {
    const { user } = await abrirLogado('/explorar', {
      rotas: {
        'GET /midias': { status: 200, corpo: { itens: [breakingBad], total: 1, pagina: 1, por_pagina: 30 } },
        'GET /generos': {
          status: 200,
          corpo: { generos: [{ id_genero: '1', nome_genero: 'Drama', aplicavel_a: ['filme', 'serie'] }] },
        },
        'GET /midias/facetas': { status: 200, corpo: { plataformas: [], estudios: [], temporada_minima: null } },
      },
    });

    const grupo = await screen.findByRole('group', { name: 'Catálogo' });
    await user.click(within(grupo).getByRole('button', { name: 'Filmes & Séries' }));

    const botaoSerie = await screen.findByRole('radio', { name: 'Série' });
    await user.click(botaoSerie);

    expect(await screen.findByRole('searchbox', { name: 'Emissora' })).toBeInTheDocument();
  });

  it('Detalhe da série exibe Temporadas, Episódios, Emissora, Criador, Episódio novo e player de trailer', async () => {
    await abrirLogado('/midia/MID-SERIE-1', {
      rotas: {
        'GET /midias/MID-SERIE-1': { status: 200, corpo: { ...breakingBad, avaliacoes: [], atualizacoes: [] } },
        'GET /avaliacoes/MID-SERIE-1': { status: 200, corpo: { itens: [], total: 0, pagina: 1, por_pagina: 20 } },
        'GET /midias/MID-SERIE-1/notas': { status: 200, corpo: { distribuicao: [], minha_avaliacao: null } },
        'GET /midias/MID-SERIE-1/atividade': { status: 200, corpo: { inicio: '2025-12-01', fim: '2026-12-16', dias: [] } },
        'GET /midias/MID-SERIE-1/relacoes': { status: 200, corpo: { relacoes: [] } },
        ...rotasDaLista([itemSerie]),
      },
    });

    expect(await screen.findByRole('heading', { level: 1, name: 'Breaking Bad' })).toBeInTheDocument();
    expect(screen.getByText('AMC')).toBeInTheDocument();
    expect(screen.getByText('Vince Gilligan')).toBeInTheDocument();
    expect(screen.getByText('47 min')).toBeInTheDocument();
    expect(await screen.findByText('Você parou no ep. 10; saiu o 14')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: '+1 episódio' })).toBeInTheDocument();
    expect(screen.getByTitle('Trailer de Breaking Bad')).toHaveAttribute(
      'src',
      'https://www.youtube-nocookie.com/embed/HhesaQXLuRY?rel=0',
    );
  });
});
