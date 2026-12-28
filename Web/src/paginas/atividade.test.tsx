import { screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import type { Esquemas } from '../api/tipos';
import { abrirLogado } from '../testes/app';
import { erro, type Requisicao } from '../testes/fetchSimulado';

type Entrada = Esquemas['EntradaHistorico'];

function entrada(id: string, extra: Partial<Entrada> = {}): Entrada {
  return {
    id_atividade: id,
    tipo: 'avanco',
    status_consumo: 'assistindo',
    progresso_de: 3,
    progresso_para: 6,
    oculta: false,
    registrado_em: '2026-12-01T14:05:00',
    atualizado_em: '2026-12-01T14:05:00',
    id_lista: `L-${id}`,
    id_midia: `M-${id}`,
    tipo_midia: 'anime',
    titulo: `Obra ${id}`,
    poster_url: null,
    ...extra,
  };
}

const pagina = (itens: Entrada[], proximo: string | null = null) => ({ status: 200, corpo: { itens, proximo } });

describe('Atividade', () => {
  it('lista o histórico próprio com a frase, a hora do registro e "Só você" na oculta', async () => {
    const { api } = await abrirLogado('/perfil/atividade', {
      rotas: {
        'GET /atividade': pagina([
          entrada('A1'),
          entrada('A2', { tipo: 'conclusao', status_consumo: 'completo', progresso_de: 11, progresso_para: 12, oculta: true }),
        ]),
      },
    });

    await screen.findByRole('link', { name: 'Obra A1' });
    const itens = within(document.getElementById('conteudo')!).getAllByRole('listitem');
    expect(within(itens[0]!).getByRole('link', { name: 'Obra A1' })).toHaveAttribute('href', '/midia/M-A1');
    expect(within(itens[0]!).getByText('Avançou do episódio 3 ao 6')).toBeInTheDocument();
    expect(within(itens[0]!).getByText('01/12/2026 às 14:05')).toBeInTheDocument();
    expect(within(itens[0]!).queryByText('Só você')).not.toBeInTheDocument();
    expect(within(itens[1]!).getByText('Concluiu')).toBeInTheDocument();
    expect(within(itens[1]!).getByText('Só você')).toBeInTheDocument();
    expect(screen.getByText('Só eu')).toBeInTheDocument();
    expect(api.para('GET /atividade')[0]!.query.get('escopo')).toBe('eu');
  });

  it('"Carregar mais" pede a página seguinte pelo cursor e põe embaixo', async () => {
    const { user, api } = await abrirLogado('/perfil/atividade', {
      rotas: {
        'GET /atividade': (req: Requisicao) =>
          req.query.get('cursor') === 'C1' ? pagina([entrada('A21')]) : pagina([entrada('A1')], 'C1'),
      },
    });

    await user.click(await screen.findByRole('button', { name: 'Carregar mais' }));

    expect(await screen.findByRole('link', { name: 'Obra A21' })).toBeInTheDocument();
    expect(within(document.getElementById('conteudo')!).getAllByRole('listitem')).toHaveLength(2);
    expect(screen.queryByRole('button', { name: 'Carregar mais' })).not.toBeInTheDocument();
    expect(api.para('GET /atividade').map((c) => c.query.get('cursor'))).toEqual([null, 'C1']);
  });

  it('sem nada, diz que as próximas mudanças aparecem ali', async () => {
    await abrirLogado('/perfil/atividade', { rotas: { 'GET /atividade': pagina([]) } });

    expect(await screen.findByText(/Nenhuma atividade ainda/)).toBeInTheDocument();
  });

  it('falha mostra o erro e "Tentar de novo" recupera', async () => {
    let falhar = true;
    const { user } = await abrirLogado('/perfil/atividade', {
      rotas: {
        'GET /atividade': () => (falhar ? erro(500, 'erro_interno', 'Erro interno') : pagina([entrada('A1')])),
      },
    });

    // 5xx tenta de novo uma vez sozinho (App.tsx) antes de mostrar o erro.
    expect(await screen.findByRole('alert', {}, { timeout: 3000 })).toHaveTextContent('Erro interno');
    falhar = false;
    await user.click(screen.getByRole('button', { name: 'Tentar de novo' }));

    expect(await screen.findByRole('link', { name: 'Obra A1' })).toBeInTheDocument();
  });

  it('ocultar grava e relê; a entrada volta marcada "Só você"', async () => {
    let oculta = false;
    const { user, api } = await abrirLogado('/perfil/atividade', {
      rotas: {
        'GET /atividade': () => pagina([entrada('A1', { oculta })]),
        'PUT /atividade/A1': (req: Requisicao) => {
          oculta = req.corpo.oculta;
          return { status: 200, corpo: { mensagem: 'ok' } };
        },
      },
    });

    await user.click(await screen.findByRole('button', { name: 'Ocultar: Obra A1, Avançou do episódio 3 ao 6' }));

    expect(await screen.findByText('Só você')).toBeInTheDocument();
    expect(api.para('PUT /atividade/A1')[0]!.corpo).toEqual({ oculta: true });
    await user.click(screen.getByRole('button', { name: /^Mostrar: Obra A1/ }));
    await waitFor(() => expect(screen.queryByText('Só você')).not.toBeInTheDocument());
  });
});
