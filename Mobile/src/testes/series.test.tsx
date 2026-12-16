import { screen } from 'expo-router/testing-library';

import type { ItemLista } from '../api/tipos';
import { pagina as paginaDe } from './contrato';
import { simularFetch } from './fetchSimulado';
import { anime, itemDaLista } from './midias';
import { abrirLogado } from './sessao';

const serie = anime({
    id_midia: 'MID-SERIE-1',
    tipo: 'serie',
    titulo_original: 'Breaking Bad',
    titulo_ingles: 'Breaking Bad',
    titulo_romaji: null,
    nota_fonte: 8.9,
    origem_nota: 'TMDB',
    status_anime: null,
    status_serie: 'em_exibicao',
    status_catalogo: 'em_exibicao',
    numero_temporadas: 5,
    numero_episodios: 62,
    episodios_lancados: 14,
    duracao_episodio: 47,
    emissora: 'AMC',
    criador: 'Vince Gilligan',
    idioma_original: 'en',
    trailer_url: 'https://www.youtube.com/watch?v=HhesaQXLuRY',
  });

const itemSerie: ItemLista = itemDaLista(serie, {
  id_lista: 'LST-SERIE-1',
  status_consumo: 'assistindo',
  progresso_atual: 10,
  progresso_total: 62,
});

describe('Séries no Mobile', () => {
  it('exibe Detalhe da série com Ficha, destaque de episódio novo e player embutido de trailer', async () => {
    simularFetch({
      'GET /midias/MID-SERIE-1': {
        status: 200,
        corpo: { ...serie, avaliacoes: [], atualizacoes: [] },
      },
      'GET /midias/MID-SERIE-1/avaliacoes?pagina=1&por_pagina=20': paginaDe([], { pagina: 1, por_pagina: 20 }),
      'GET /midias/MID-SERIE-1/notas': { status: 200, corpo: { distribuicao: [], minha_avaliacao: null } },
      'GET /midias/MID-SERIE-1/distribuicao': { status: 200, corpo: { distribuicao: [] } },
      'GET /midias/MID-SERIE-1/relacoes': { status: 200, corpo: { relacoes: [] } },
      'GET /lista': { status: 200, corpo: { lista: [itemSerie] } },
    });

    await abrirLogado('/midia/MID-SERIE-1');

    expect(await screen.findByRole('header', { name: 'Breaking Bad' })).toBeOnTheScreen();
    expect(await screen.findByText('Você parou no ep. 10; saiu o 14')).toBeOnTheScreen();
    expect(screen.getByText('AMC')).toBeOnTheScreen();
    expect(screen.getByText('Vince Gilligan')).toBeOnTheScreen();
    expect(await screen.findByLabelText('Trailer de Breaking Bad')).toBeOnTheScreen();
  });
});
