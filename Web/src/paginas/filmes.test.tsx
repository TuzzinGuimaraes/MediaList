import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { SessaoProvider } from '../sessao/SessaoContext';
import { abrirLogado, rotasDaSessao } from '../testes/app';
import { simularFetch } from '../testes/fetchSimulado';
import { EditorItemProvider, useEditorItem } from './lista/EditorItemContext';
import { rotasDaLista, umaMidia, umItem } from './lista/fixtures';

const laHaine = umaMidia({
  id_midia: 'MID-FILME-1',
  tipo: 'filme',
  titulo_ingles: 'La Haine',
  titulo_original: 'La Haine',
  sinopse: '24 hours in the French suburbs.',
  data_lancamento: '1995-05-31',
  nota_fonte: 8.1,
  origem_nota: 'TMDB',
  status_anime: null,
  status_filme: 'lancado',
  status_catalogo: 'lancado',
  duracao_minutos: 98,
  diretor: 'Mathieu Kassovitz',
  idioma_original: 'fr',
  generos: 'Drama, Crime',
  generos_lista: ['Drama', 'Crime'],
});

const itemFilme = umItem({
  ...laHaine,
  id_lista: 'LST-FILME-1',
  status_consumo: 'assistido',
  progresso_atual: 0,
  progresso_total: null,
  numero_episodios: null,
  nota_usuario: 9,
  total_rewatches: 1,
});

describe('Filmes no Web', () => {
  it('troca para o Recorte Filmes na nav e mostra atribuição TMDB no rodapé', async () => {
    const { user } = await abrirLogado('/explorar', {
      rotas: {
        'GET /midias': { status: 200, corpo: { itens: [laHaine], total: 1, pagina: 1, por_pagina: 30 } },
        'GET /generos': { status: 200, corpo: { generos: [{ id_genero: '1', nome_genero: 'Drama', aplicavel_a: ['filme'] }] } },
        'GET /midias/facetas': { status: 200, corpo: { plataformas: [], estudios: [], temporada_minima: null } },
      },
    });

    const grupo = await screen.findByRole('group', { name: 'Catálogo' });
    const botaoFilmes = within(grupo).getByRole('button', { name: 'Filmes & Séries' });
    await user.click(botaoFilmes);

    expect(botaoFilmes).toHaveAttribute('aria-pressed', 'true');
    expect(await screen.findByRole('searchbox', { name: 'Diretor' })).toBeInTheDocument();
    expect(
      screen.getByText(/This website uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB\./),
    ).toBeInTheDocument();
  });

  it('Detalhe do filme exibe Duração, Diretor, Idioma original, Nota TMDB e player embutido de trailer', async () => {
    await abrirLogado('/midia/MID-FILME-1', {
      rotas: {
        'GET /midias/MID-FILME-1': {
          status: 200,
          corpo: {
            ...laHaine,
            trailer_url: 'https://www.youtube.com/watch?v=abcDEF123_-',
            avaliacoes: [],
            atualizacoes: [],
          },
        },
        'GET /midias/MID-FILME-1/avaliacoes': { status: 200, corpo: { itens: [], total: 0, pagina: 1, por_pagina: 10 } },
        'GET /midias/MID-FILME-1/distribuicao': { status: 200, corpo: { distribuicao: [] } },
        'GET /midias/MID-FILME-1/notas': { status: 200, corpo: { notas: [] } },
        'GET /midias/MID-FILME-1/atividade': { status: 200, corpo: { atividade: [] } },
        'GET /midias/MID-FILME-1/atualizacoes': { status: 200, corpo: { atualizacoes: [] } },
        'GET /midias/MID-FILME-1/relacoes': { status: 200, corpo: { relacoes: [] } },
        'GET /lista': { status: 200, corpo: { lista: [] } },
      },
    });

    expect(await screen.findByRole('heading', { level: 1, name: 'La Haine' })).toBeInTheDocument();
    expect(screen.getByText('1 h 38 min')).toBeInTheDocument();
    expect(screen.getByText('Mathieu Kassovitz')).toBeInTheDocument();
    expect(screen.getByText('Francês')).toBeInTheDocument();
    expect(screen.getByText('Nota TMDB')).toBeInTheDocument();

    const player = screen.getByTitle('Trailer de La Haine');
    expect(player).toHaveAttribute('src', 'https://www.youtube-nocookie.com/embed/abcDEF123_-?rel=0');
    expect(screen.queryByRole('link', { name: 'Assistir trailer' })).not.toBeInTheDocument();
  });

  it('Detalhe sem trailer válido não exibe seção Trailer', async () => {
    await abrirLogado('/midia/MID-FILME-1', {
      rotas: {
        'GET /midias/MID-FILME-1': {
          status: 200,
          corpo: { ...laHaine, trailer_url: 'https://exemplo.com/video', avaliacoes: [], atualizacoes: [] },
        },
        'GET /midias/MID-FILME-1/avaliacoes': { status: 200, corpo: { itens: [], total: 0, pagina: 1, por_pagina: 10 } },
        'GET /midias/MID-FILME-1/distribuicao': { status: 200, corpo: { distribuicao: [] } },
        'GET /midias/MID-FILME-1/notas': { status: 200, corpo: { notas: [] } },
        'GET /midias/MID-FILME-1/atividade': { status: 200, corpo: { atividade: [] } },
        'GET /midias/MID-FILME-1/atualizacoes': { status: 200, corpo: { atualizacoes: [] } },
        'GET /midias/MID-FILME-1/relacoes': { status: 200, corpo: { relacoes: [] } },
        'GET /lista': { status: 200, corpo: { lista: [] } },
      },
    });

    expect(await screen.findByRole('heading', { level: 1, name: 'La Haine' })).toBeInTheDocument();
    expect(screen.queryByRole('heading', { name: 'Trailer' })).not.toBeInTheDocument();
  });

  it('Editor de filme oculta campo de progresso/horas e salva em assistido', async () => {
    const api = simularFetch({
      ...rotasDaSessao(),
      ...rotasDaLista([itemFilme]),
      'PUT /lista/LST-FILME-1': { status: 200, corpo: { mensagem: 'ok' } },
    });
    const user = userEvent.setup();

    function Abrir() {
      const { abrirEditor } = useEditorItem();
      return (
        <button type="button" onClick={() => abrirEditor(itemFilme, itemFilme)}>
          Editar filme
        </button>
      );
    }

    render(
      <QueryClientProvider client={new QueryClient()}>
        <SessaoProvider>
          <EditorItemProvider>
            <Abrir />
          </EditorItemProvider>
        </SessaoProvider>
      </QueryClientProvider>,
    );

    await user.click(screen.getByRole('button', { name: 'Editar filme' }));
    const dialogo = screen.getByRole('dialog', { name: 'La Haine' });

    expect(within(dialogo).queryByLabelText(/Episódios|Capítulos|Horas/)).not.toBeInTheDocument();
    expect(within(dialogo).getByRole('radio', { name: 'Concluído' })).toBeChecked();

    await user.click(within(dialogo).getByRole('button', { name: 'Salvar' }));
    expect(api.para('PUT /lista/LST-FILME-1')).toHaveLength(1);
    expect((api.para('PUT /lista/LST-FILME-1')[0]!.corpo as Record<string, unknown>).status_consumo).toBe('assistido');
  });
});
