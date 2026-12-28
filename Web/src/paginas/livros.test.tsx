import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';

import { SessaoProvider } from '../sessao/SessaoContext';
import { abrirLogado, rotasDaSessao } from '../testes/app';
import { simularFetch } from '../testes/fetchSimulado';
import { EditorItemProvider, useEditorItem } from './lista/EditorItemContext';
import { rotasDaLista, umaMidia, umItem } from './lista/fixtures';

const atomicHabits = umaMidia({
  id_midia: 'MID-LIVRO-1',
  tipo: 'livro',
  titulo_ingles: 'Atomic Habits',
  titulo_original: 'Atomic Habits',
  sinopse: 'Tiny changes, remarkable results.',
  data_lancamento: '2016-01-01',
  nota_fonte: 7.9,
  origem_nota: 'Open Library',
  status_anime: null,
  status_livro: 'publicado',
  status_catalogo: 'publicado',
  numero_paginas: 322,
  autor: 'James Clear',
  generos: 'Desenvolvimento Pessoal, Psicologia',
  generos_lista: ['Desenvolvimento Pessoal', 'Psicologia'],
});

const itemLivro = umItem({
  ...atomicHabits,
  id_lista: 'LST-LIVRO-1',
  status_consumo: 'lendo',
  progresso_atual: 120,
  progresso_total: 322,
  numero_episodios: null,
  nota_usuario: 9,
  total_rewatches: 0,
});

describe('Livros no Web', () => {
  it('troca para o Recorte Livros na nav e exibe filtro Autor no Explorar', async () => {
    const { user } = await abrirLogado('/explorar', {
      rotas: {
        'GET /midias': { status: 200, corpo: { itens: [atomicHabits], total: 1, pagina: 1, por_pagina: 30 } },
        'GET /generos': {
          status: 200,
          corpo: { generos: [{ id_genero: '1', nome_genero: 'Psicologia', aplicavel_a: ['livro'] }] },
        },
        'GET /midias/facetas': { status: 200, corpo: { plataformas: [], estudios: [], temporada_minima: null } },
      },
    });

    const grupo = await screen.findByRole('group', { name: 'Catálogo' });
    const botaoLivros = within(grupo).getByRole('button', { name: 'Livros' });
    await user.click(botaoLivros);

    expect(botaoLivros).toHaveAttribute('aria-pressed', 'true');
    expect(await screen.findByRole('searchbox', { name: 'Autor' })).toBeInTheDocument();
  });

  it('Detalhe do livro exibe Páginas, Autor e Nota Open Library', async () => {
    await abrirLogado('/midia/MID-LIVRO-1', {
      rotas: {
        'GET /midias/MID-LIVRO-1': { status: 200, corpo: { ...atomicHabits, avaliacoes: [], atualizacoes: [] } },
        'GET /avaliacoes/MID-LIVRO-1': { status: 200, corpo: { itens: [], total: 0, pagina: 1, por_pagina: 20 } },
        'GET /midias/MID-LIVRO-1/notas': { status: 200, corpo: { distribuicao: [], minha_avaliacao: null } },
        'GET /midias/MID-LIVRO-1/atividade': { status: 200, corpo: { inicio: '2025-12-01', fim: '2026-12-16', dias: [] } },
        'GET /midias/MID-LIVRO-1/relacoes': { status: 200, corpo: { relacoes: [] } },
        ...rotasDaLista([]),
      },
    });

    expect(await screen.findByRole('heading', { level: 1, name: 'Atomic Habits' })).toBeInTheDocument();
    expect(screen.getByText('322')).toBeInTheDocument();
    expect(screen.getByText('James Clear')).toBeInTheDocument();
    expect(screen.getByText('Nota Open Library')).toBeInTheDocument();
  });

  it('Editor de livro mostra campo Páginas e conclui automaticamente ao atingir o total', async () => {
    const api = simularFetch({
      ...rotasDaSessao(),
      ...rotasDaLista([itemLivro]),
      'PUT /lista/LST-LIVRO-1': { status: 200, corpo: { mensagem: 'ok' } },
    });
    const user = userEvent.setup();

    function Abrir() {
      const { abrirEditor } = useEditorItem();
      return (
        <button type="button" onClick={() => abrirEditor(itemLivro, itemLivro)}>
          Editar livro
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

    await user.click(screen.getByRole('button', { name: 'Editar livro' }));
    const dialogo = screen.getByRole('dialog', { name: 'Atomic Habits' });

    const campoPaginas = within(dialogo).getByLabelText(/Páginas/);
    await user.clear(campoPaginas);
    await user.type(campoPaginas, '322');

    expect(within(dialogo).getByRole('radio', { name: 'Concluído' })).toBeChecked();

    await user.click(within(dialogo).getByRole('button', { name: 'Salvar' }));
    expect(api.para('PUT /lista/LST-LIVRO-1')).toHaveLength(1);
    expect((api.para('PUT /lista/LST-LIVRO-1')[0]!.corpo as Record<string, unknown>).status_consumo).toBe('lido');
  });
});
