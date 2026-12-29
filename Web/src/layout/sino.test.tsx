import { screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import type { Esquemas } from '../api/tipos';
import { abrirLogado } from '../testes/app';
import { erro, type Rotas } from '../testes/fetchSimulado';

type Notificacao = Esquemas['Notificacao'];

function notificacao(titulo: string, lida: boolean, midia = 'Frieren'): Notificacao {
  return {
    origem: 'atualizacao',
    id_noticia: null,
    titulo,
    mensagem: `Mensagem de ${titulo}`,
    lida,
    id_midia: 'MID-1',
    midia_nome: midia,
    tipo: 'episodio',
    tipo_midia: 'anime',
    data_criacao: '2026-11-04T09:00:00',
  };
}

function notificacaoDeNoticia(titulo: string, lida: boolean): Notificacao {
  return {
    origem: 'noticia',
    id_noticia: 'NOT-1',
    titulo,
    mensagem: 'Nova Notícia no MediaList',
    lida,
    id_midia: null,
    midia_nome: null,
    tipo: 'noticia',
    tipo_midia: null,
    data_criacao: '2026-11-05T09:00:00',
  };
}

/** GET /notificacoes que reflete o "Marcar todas como lidas". */
function rotasDoSino(iniciais: Notificacao[]): Rotas {
  let notificacoes = iniciais;
  return {
    'GET /notificacoes': () => ({ status: 200, corpo: { notificacoes } }),
    'PUT /notificacoes/marcar-todas-lidas': () => {
      notificacoes = notificacoes.map((n) => ({ ...n, lida: true }));
      return { status: 200, corpo: { mensagem: 'ok' } };
    },
    'GET /usuario/perfil': { status: 500 },
    'GET /usuario/estatisticas': { status: 500 },
    'GET /lista': { status: 200, corpo: { lista: [] } },
    'GET /noticias/NOT-1': {
      status: 200,
      corpo: {
        id_noticia: 'NOT-1',
        titulo: 'Temporada de inverno',
        conteudo: 'Texto da Notícia',
        autor: 'Bia Admin',
        categoria: 'geral',
        tags: [],
        imagem_url: null,
        data_publicacao: '2026-11-05T09:00:00',
      },
    },
  };
}

const sino = (nome: RegExp | string = /^Notificações/) => screen.findByRole('button', { name: nome });

describe('sino de Notificações na nav', () => {
  it('sem não lidas, o sino fica sem o ponto', async () => {
    await abrirLogado('/lista', { rotas: rotasDoSino([notificacao('Episódio 11', true)]) });

    const botao = await sino('Notificações');
    expect(within(botao).queryByTestId('ponto-nao-lidas')).not.toBeInTheDocument();
  });

  it('com não lidas, mostra o ponto e diz quantas', async () => {
    await abrirLogado('/lista', {
      rotas: rotasDoSino([notificacao('Episódio 12', false), notificacao('Episódio 3', false, 'Berserk'), notificacao('Episódio 11', true)]),
    });

    const botao = await sino('Notificações, 2 não lidas');
    expect(within(botao).getByTestId('ponto-nao-lidas')).toBeInTheDocument();
  });

  it('o painel mostra as recentes e marca todas como lidas', async () => {
    const { user, api } = await abrirLogado('/lista', {
      rotas: rotasDoSino([notificacao('Episódio 12', false), notificacao('Episódio 11', true)]),
    });

    await user.click(await sino('Notificações, 1 não lida'));
    const painel = screen.getByRole('dialog', { name: 'Notificações' });
    expect(within(painel).getByRole('listitem', { name: /Episódio 12/ })).toHaveTextContent('Frieren · 04/11/2026');
    expect(within(painel).getByRole('listitem', { name: /Episódio 11/ })).toBeInTheDocument();

    await user.click(within(painel).getByRole('button', { name: 'Marcar todas como lidas' }));

    expect(api.para('PUT /notificacoes/marcar-todas-lidas')).toHaveLength(1);
    expect(await sino('Notificações')).toBeInTheDocument();
    await waitFor(() =>
      expect(within(painel).queryByRole('button', { name: 'Marcar todas como lidas' })).not.toBeInTheDocument(),
    );
  });

  it('o painel mostra só as 5 mais recentes e leva ao Perfil para ver todas', async () => {
    const muitas = Array.from({ length: 7 }, (_, i) => notificacao(`Episódio ${7 - i}`, false));
    const { user, historico } = await abrirLogado('/lista', { rotas: rotasDoSino(muitas) });

    await user.click(await sino(/^Notificações, 7/));
    const painel = screen.getByRole('dialog', { name: 'Notificações' });
    expect(within(painel).getAllByRole('listitem')).toHaveLength(5);

    await user.click(within(painel).getByRole('link', { name: 'Ver todas no Perfil' }));

    await waitFor(() => expect(historico.location.pathname).toBe('/perfil'));
    expect(screen.queryByRole('dialog', { name: 'Notificações' })).not.toBeInTheDocument();
  });

  it('Esc fecha o painel e devolve o foco ao sino', async () => {
    const { user } = await abrirLogado('/lista', { rotas: rotasDoSino([notificacao('Episódio 12', false)]) });

    const botao = await sino(/^Notificações/);
    await user.click(botao);
    await user.keyboard('{Escape}');

    expect(screen.queryByRole('dialog', { name: 'Notificações' })).not.toBeInTheDocument();
    expect(botao).toHaveFocus();
  });

  it('o sino e o Perfil dividem a mesma consulta', async () => {
    const { api } = await abrirLogado('/perfil', { rotas: rotasDoSino([notificacao('Episódio 12', false)]) });

    await sino('Notificações, 1 não lida');
    await screen.findByRole('region', { name: 'Notificações' });

    expect(api.para('GET /notificacoes')).toHaveLength(1);
  });

  it('a Notícia não lida conta no sino e o painel a mostra como Notícia', async () => {
    const { user } = await abrirLogado('/lista', {
      rotas: rotasDoSino([notificacaoDeNoticia('Temporada de inverno', false), notificacao('Episódio 11', true)]),
    });

    await user.click(await sino('Notificações, 1 não lida'));
    const item = within(screen.getByRole('dialog', { name: 'Notificações' })).getByRole('listitem', {
      name: /Temporada de inverno/,
    });
    expect(item).toHaveTextContent('Notícia · 05/11/2026');
    expect(item).toHaveTextContent('Nova Notícia no MediaList');
  });

  it('o link da Notícia fecha o painel e abre a Notícia', async () => {
    const { user, historico } = await abrirLogado('/lista', {
      rotas: rotasDoSino([notificacaoDeNoticia('Temporada de inverno', false)]),
    });

    await user.click(await sino(/^Notificações/));
    await user.click(screen.getByRole('link', { name: /Temporada de inverno/ }));

    await waitFor(() => expect(historico.location.pathname).toBe('/noticias/NOT-1'));
    expect(screen.queryByRole('dialog', { name: 'Notificações' })).not.toBeInTheDocument();
    const artigo = await screen.findByRole('article', { name: 'Temporada de inverno' });
    expect(artigo).toHaveTextContent('Texto da Notícia');
  });
});


describe('pedidos para seguir no sino (perfil-social, ticket 03)', () => {
  type Pedido = Esquemas['Pedido'];
  const pedido = (arroba: string, nome: string): Pedido => ({ arroba, nome_exibicao: nome, pedido_em: '2026-12-01T10:00:00Z' });

  /** O sino com o social ligado e os pedidos que o servidor tem; decidir tira o pedido da lista. */
  function rotasComPedidos(avisos: Notificacao[], iniciais: Pedido[], extra: Rotas = {}): Rotas {
    let pedidos = iniciais;
    return {
      ...rotasDoSino(avisos),
      'GET /ping': { status: 200, corpo: { status: 'ok', social_ativo: true } },
      'GET /social/pedidos': () => ({ status: 200, corpo: { pedidos } }),
      'POST /social/pedidos/bruno': () => {
        pedidos = pedidos.filter((p) => p.arroba !== 'bruno');
        return { status: 200, corpo: { mensagem: 'Pedido aceito' } };
      },
      ...extra,
    };
  }

  it('com o social desligado, não pede os pedidos', async () => {
    const { api } = await abrirLogado('/lista', { rotas: rotasDoSino([notificacao('Episódio 1', true)]) });

    await sino('Notificações');
    expect(api.chamadas.some((c) => c.caminho.startsWith('/social'))).toBe(false);
  });

  it('pendência sem não lidas acende o indicador com rótulo próprio', async () => {
    await abrirLogado('/lista', { rotas: rotasComPedidos([notificacao('Episódio 1', true)], [pedido('bruno', 'Bruno')]) });

    const botao = await sino('Notificações, 1 pedido');
    expect(within(botao).getByTestId('ponto-nao-lidas')).toBeInTheDocument();
  });

  it('o rótulo separa não lidas de pedidos', async () => {
    await abrirLogado('/lista', {
      rotas: rotasComPedidos(
        [notificacao('Episódio 1', false), notificacao('Episódio 2', false)],
        [pedido('bruno', 'Bruno')],
      ),
    });

    expect(await sino('Notificações, 2 não lidas, 1 pedido')).toBeInTheDocument();
  });

  it('pedidos ficam no topo do painel e marcar lidas não os resolve', async () => {
    const { user, api } = await abrirLogado('/lista', {
      rotas: rotasComPedidos([notificacao('Episódio 12', false)], [pedido('bruno', 'Bruno'), pedido('carla', 'Carla')]),
    });

    await user.click(await sino('Notificações, 1 não lida, 2 pedidos'));
    const painel = screen.getByRole('dialog', { name: 'Notificações' });
    const secao = within(painel).getByRole('region', { name: 'Pedidos para seguir' });
    const itens = within(painel).getAllByRole('listitem');
    expect(itens[0]).toHaveAccessibleName('Bruno, @bruno');
    expect(itens[1]).toHaveAccessibleName('Carla, @carla');
    expect(secao.compareDocumentPosition(within(painel).getByRole('listitem', { name: /Episódio 12/ }))).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    );

    await user.click(within(painel).getByRole('button', { name: 'Marcar todas como lidas' }));

    expect(await sino('Notificações, 2 pedidos')).toBeInTheDocument();
    expect(within(secao).getAllByRole('listitem')).toHaveLength(2);
    expect(api.chamadas.some((c) => c.caminho.startsWith('/social/pedidos/'))).toBe(false);
  });

  it('aceitar fica pendente durante a ação e tira o pedido, sem aviso novo', async () => {
    let soltar: () => void = () => {};
    let aceito = false;
    const { user, api } = await abrirLogado('/lista', {
      rotas: rotasComPedidos([], [], {
        'POST /social/pedidos/bruno': () =>
          new Promise((resolver) => {
            soltar = () => {
              aceito = true;
              resolver({ status: 200, corpo: { mensagem: 'Pedido aceito' } });
            };
          }),
        'GET /social/pedidos': () => ({ status: 200, corpo: { pedidos: aceito ? [] : [pedido('bruno', 'Bruno')] } }),
      }),
    });

    await user.click(await sino('Notificações, 1 pedido'));
    const linha = screen.getByRole('listitem', { name: 'Bruno, @bruno' });
    await user.click(within(linha).getByRole('button', { name: 'Aceitar Bruno' }));

    expect(within(linha).getByRole('button', { name: 'Aceitar Bruno' })).toHaveAttribute('aria-busy', 'true');
    expect(within(linha).getByRole('button', { name: 'Recusar Bruno' })).toBeDisabled();
    expect(api.para('POST /social/pedidos/bruno')[0]?.corpo).toEqual({ decisao: 'aceitar' });
    soltar();

    await waitFor(() => expect(screen.queryByRole('listitem', { name: 'Bruno, @bruno' })).not.toBeInTheDocument());
    expect(await sino('Notificações')).toBeInTheDocument();
    expect(api.para('GET /notificacoes')).toHaveLength(1);
  });

  it('recusar envia a decisão', async () => {
    const { user, api } = await abrirLogado('/lista', { rotas: rotasComPedidos([], [pedido('bruno', 'Bruno')]) });

    await user.click(await sino('Notificações, 1 pedido'));
    await user.click(screen.getByRole('button', { name: 'Recusar Bruno' }));

    await waitFor(() => expect(api.para('POST /social/pedidos/bruno')[0]?.corpo).toEqual({ decisao: 'recusar' }));
    await waitFor(() => expect(screen.queryByRole('listitem', { name: 'Bruno, @bruno' })).not.toBeInTheDocument());
  });

  it('pedido já cancelado avisa que não está mais pendente', async () => {
    const { user } = await abrirLogado('/lista', {
      rotas: rotasComPedidos([], [pedido('bruno', 'Bruno')], {
        'POST /social/pedidos/bruno': erro(404, 'nao_encontrado', 'Este pedido não está mais pendente.'),
      }),
    });

    await user.click(await sino('Notificações, 1 pedido'));
    await user.click(screen.getByRole('button', { name: 'Aceitar Bruno' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Este pedido não está mais pendente.');
  });
});
