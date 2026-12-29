// Perfil social no app (spec perfil-social, ticket 01): adesão no Perfil, cadastro com audiência,
// busca por @, link /u/[arroba] (com volta depois do login) e Perfil de visitante só de leitura.
import { fireEvent, renderRouter, screen, waitFor, within } from 'expo-router/testing-library';

import type { Identidade, RespostaPerfil, RespostaPerfilVisitado } from '../api/tipos';
import { erro } from './contrato';
import { loginOk, simularFetch, usuarioAna } from './fetchSimulado';
import { APP, aba, abrirLogado, preencherLogin } from './sessao';

jest.mock('expo-constants', () => {
  const real = jest.requireActual('expo-constants').default;
  return {
    __esModule: true,
    default: Object.create(real, { expoConfig: { get: () => ({ ...real.expoConfig, version: '1.0.0' }) } }),
  };
});

function perfil(social_ativo: boolean): { status: 200; corpo: RespostaPerfil } {
  return {
    status: 200,
    corpo: {
      perfil: {
        id_usuario: usuarioAna.id, nome_completo: usuarioAna.nome, email: usuarioAna.email, nivel_acesso: 'usuario',
        data_cadastro: '2025-03-02T12:00:00Z', biografia: null, foto_perfil: null, nota_media_usuario: null,
        total_midias: 0, total_animes: 0, total_mangas: 0, total_jogos: 0, total_favoritos: 0, social_ativo,
      },
    },
  };
}

function rotasDoPerfil(social_ativo: boolean, extra = {}) {
  return {
    'POST /auth/login': loginOk({ access: 'A1', refresh: 'R1' }),
    'GET /auth/me': {
      status: 200,
      corpo: {
        usuario: { id_usuario: usuarioAna.id, nome_completo: 'Ana Souza', email: 'ana@exemplo.com', foto_perfil: null },
        deve_trocar_senha: false,
      },
    },
    'GET /usuario/permissoes': { status: 200, corpo: { permissoes: { nivel_acesso: 'usuario' } } },
    'GET /usuario/perfil': perfil(social_ativo),
    'GET /ping': { status: 200, corpo: { status: 'ok', social_ativo } },
    'GET /usuario/estatisticas': {
      status: 200,
      corpo: { estatisticas: [], resumo: { total_midias: 0, concluidos: 0, em_andamento: 0, favoritos: 0 } },
    },
    'GET /lista': { status: 200, corpo: { lista: [] } },
    'GET /integracoes': { status: 200, corpo: { integracoes: [] } },
    'GET /preferencias': {
      status: 200,
      corpo: { preferencias: { tema: 'light', idioma: 'pt-BR', notificacoes_ativas: true, avisar_noticias: true, avisar_episodios: true } },
    },
    'GET /usuario/conquistas/destaques': {
      status: 200,
      corpo: { destaques: [], automaticos: true, total: { conquistas: 0, jogos: 0 } },
    },
    'GET /social/seguidores': { status: 200, corpo: { pessoas: [] } },
    'GET /social/seguindo': { status: 200, corpo: { pessoas: [] } },
    'GET /social/bloqueios': { status: 200, corpo: { pessoas: [] } },
    ...extra,
  };
}

const identidadeAna: Identidade = { arroba: 'ana_souza', nome_exibicao: 'Ana', visibilidade: 'publico' };

function visitado(dados: Partial<RespostaPerfilVisitado> = {}): { status: 200; corpo: RespostaPerfilVisitado } {
  return {
    status: 200,
    corpo: {
      perfil: { arroba: 'bruno', nome_exibicao: 'Bruno Lima', visibilidade: 'publico', proprio: false, relacao: 'nenhuma' },
      lista: [
        { id_midia: 'MID-1', titulo: 'Frieren', tipo: 'anime', capa: null, total: 28, status_consumo: 'assistindo', progresso_atual: 3, favorito: true },
        { id_midia: 'MID-2', titulo: 'Hades', tipo: 'jogo', capa: null, total: null, status_consumo: 'jogando', progresso_atual: 40, favorito: false },
      ],
      ...dados,
    },
  };
}

async function abrirPerfil() {
  await abrirLogado('/');
  await fireEvent.press(await aba('Perfil'));
}

describe('Perfil social no Perfil', () => {
  it('com o social desligado, não há seção nem chamada social', async () => {
    const api = simularFetch(rotasDoPerfil(false));

    await abrirPerfil();

    expect(await screen.findByText('ana@exemplo.com')).toBeOnTheScreen();
    await waitFor(() => expect(api.para('GET /usuario/perfil')).toHaveLength(1));
    expect(screen.queryByText('Perfil social')).not.toBeOnTheScreen();
    expect(api.chamadas.some((c) => c.caminho.startsWith('/social'))).toBe(false);
  });

  it('conta sem identidade confirma nome, @ e audiência, com Privado pré-selecionado', async () => {
    const api = simularFetch(
      rotasDoPerfil(true, {
        'GET /social/identidade': { status: 200, corpo: { identidade: null } },
        'POST /social/identidade': ({ corpo }: { corpo: object }) => ({ status: 201, corpo: { identidade: corpo } }),
      }),
    );

    await abrirPerfil();

    expect(await screen.findByRole('radio', { name: 'Privado' })).toBeChecked();
    expect(screen.getByRole('radio', { name: 'Público' })).not.toBeChecked();
    await fireEvent.changeText(screen.getByLabelText('Nome de exibição'), 'Ana');
    await fireEvent.changeText(screen.getByLabelText('@ (não muda depois)'), '@Ana_Souza');
    await fireEvent.press(screen.getByRole('radio', { name: 'Público' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Confirmar identidade' }));

    expect(await screen.findByText('@ana_souza')).toBeOnTheScreen();
    expect(screen.getByLabelText('Link do perfil: /u/ana_souza')).toBeOnTheScreen();
    expect(api.para('POST /social/identidade')[0].corpo).toEqual({
      arroba: 'ana_souza', nome_exibicao: 'Ana', visibilidade: 'publico',
    });
  });

  it('@ em uso mostra a mensagem do servidor', async () => {
    simularFetch(
      rotasDoPerfil(true, {
        'GET /social/identidade': { status: 200, corpo: { identidade: null } },
        'POST /social/identidade': erro(409, 'conflito', 'Esse @ já está em uso. Escolha outro.'),
      }),
    );

    await abrirPerfil();
    await fireEvent.changeText(await screen.findByLabelText('Nome de exibição'), 'Ana');
    await fireEvent.changeText(screen.getByLabelText('@ (não muda depois)'), 'ana_souza');
    await fireEvent.press(screen.getByRole('button', { name: 'Confirmar identidade' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Esse @ já está em uso. Escolha outro.');
  });

  it('busca pelo @ e abre o perfil do visitante', async () => {
    const api = simularFetch(
      rotasDoPerfil(true, {
        'GET /social/identidade': { status: 200, corpo: { identidade: identidadeAna } },
        'GET /social/usuarios?busca=br': {
          status: 200,
          corpo: { usuarios: [{ arroba: 'bruno', nome_exibicao: 'Bruno Lima', visibilidade: 'privado' }] },
        },
        'GET /social/perfis/bruno': visitado(),
      }),
    );

    await abrirPerfil();
    await fireEvent.changeText(await screen.findByLabelText('Buscar pelo @'), '@Br');
    await fireEvent.press(await screen.findByLabelText('Bruno Lima, @bruno, Privado'));

    expect(await screen.findByRole('header', { name: 'Bruno Lima' })).toBeOnTheScreen();
    expect(api.para('GET /social/usuarios?busca=br')).toHaveLength(1);
  });

  it('busca fora do alfabeto do @ não chama o servidor e diz que ninguém tem esse @', async () => {
    const api = simularFetch(rotasDoPerfil(true, { 'GET /social/identidade': { status: 200, corpo: { identidade: identidadeAna } } }));

    await abrirPerfil();
    await fireEvent.changeText(await screen.findByLabelText('Buscar pelo @'), 'pg-');

    expect(await screen.findByText('Ninguém com esse @.')).toBeOnTheScreen();
    expect(api.chamadas.filter((c) => c.caminho.startsWith('/social/usuarios'))).toEqual([]);
  });
});

describe('Perfil de visitante', () => {
  it('público mostra a Lista visível com estado, progresso e favorito', async () => {
    simularFetch(rotasDoPerfil(false, { 'GET /social/perfis/bruno': visitado() }));

    await abrirLogado('/u/bruno');

    expect(await screen.findByRole('header', { name: 'Bruno Lima' })).toBeOnTheScreen();
    expect(screen.getByText('@bruno · Público')).toBeOnTheScreen();
    expect(screen.getByLabelText('Frieren, Anime · Em progresso · 3 de 28 · Favorito')).toBeOnTheScreen();
    expect(screen.getByLabelText('Hades, Jogo · Em progresso · 40 h')).toBeOnTheScreen();
  });

  it('privado mostra só a identidade mínima', async () => {
    simularFetch(
      rotasDoPerfil(false, {
        'GET /social/perfis/bruno': visitado({
          perfil: { arroba: 'bruno', nome_exibicao: 'Bruno Lima', visibilidade: 'privado', proprio: false, relacao: 'nenhuma' },
          lista: null,
        }),
      }),
    );

    await abrirLogado('/u/bruno');

    expect(await screen.findByText('Só a pessoa vê a Lista deste perfil.')).toBeOnTheScreen();
    expect(screen.queryByText('Lista')).not.toBeOnTheScreen();
    expect(screen.queryByText('Frieren')).not.toBeOnTheScreen();
  });

  it('@ inexistente diz que o perfil não foi encontrado', async () => {
    simularFetch(rotasDoPerfil(false, { 'GET /social/perfis/ninguem': erro(404, 'nao_encontrado', 'Perfil não encontrado') }));

    await abrirLogado('/u/ninguem');

    expect(await screen.findByRole('header', { name: 'Perfil não encontrado' })).toBeOnTheScreen();
  });

  it('o próprio @ abre o Perfil próprio', async () => {
    simularFetch(
      rotasDoPerfil(false, { 'GET /social/perfis/ana_souza': visitado({ perfil: { ...identidadeAna, proprio: true, relacao: 'nenhuma' } }) }),
    );

    await abrirLogado('/u/ana_souza');

    expect(await screen.findByText('ana@exemplo.com')).toBeOnTheScreen();
    expect(screen).toHavePathname('/perfil');
  });

  it('sem sessão, o link pede para entrar e volta ao perfil', async () => {
    simularFetch(rotasDoPerfil(false, { 'GET /social/perfis/bruno': visitado() }));

    await renderRouter(APP, { initialUrl: '/u/bruno' });
    await preencherLogin('ana@exemplo.com', 'segredo1');

    expect(await screen.findByRole('header', { name: 'Bruno Lima' })).toBeOnTheScreen();
    expect(screen).toHavePathname('/u/bruno');
  });
});

describe('cadastro', () => {
  async function preencher() {
    await renderRouter(APP, { initialUrl: '/registro' });
    await fireEvent.changeText(await screen.findByLabelText('Nome'), 'Ana Souza');
    await fireEvent.changeText(screen.getByLabelText('Email'), 'ana@exemplo.com');
    await fireEvent.changeText(screen.getByLabelText('Senha'), 'segredo1');
    await fireEvent.changeText(screen.getByLabelText('Confirmar senha'), 'segredo1');
  }

  const registro = {
    'POST /auth/registro': { status: 201, corpo: { mensagem: 'ok', id_usuario: usuarioAna.id } },
  };

  it('com o social ligado, Público vem pré-selecionado e Privado fica ao lado, com a audiência', async () => {
    const api = simularFetch(
      rotasDoPerfil(false, { ...registro, 'GET /ping': { status: 200, corpo: { status: 'ok', social_ativo: true } } }),
    );

    await preencher();
    const publico = await screen.findByRole('radio', { name: 'Público' });
    expect(publico).toBeChecked();
    expect(within(publico).getByText(/vê sua Lista atual/)).toBeOnTheScreen();
    expect(within(screen.getByRole('radio', { name: 'Privado' })).getByText(/só seu nome e seu @/)).toBeOnTheScreen();
    await fireEvent.changeText(screen.getByLabelText('Nome de exibição'), 'Ana');
    await fireEvent.changeText(screen.getByLabelText('@ (não muda depois)'), 'ana_souza');
    await fireEvent.press(screen.getByRole('button', { name: 'Criar conta' }));

    expect(await aba('Início')).toBeOnTheScreen();
    expect(api.para('POST /auth/registro')[0].corpo).toEqual({
      nome_completo: 'Ana Souza', email: 'ana@exemplo.com', senha: 'segredo1',
      arroba: 'ana_souza', nome_exibicao: 'Ana', visibilidade: 'publico',
    });
  });

  it('com o social desligado, cadastra sem identidade', async () => {
    const api = simularFetch(
      rotasDoPerfil(false, { ...registro, 'GET /ping': { status: 200, corpo: { status: 'ok', social_ativo: false } } }),
    );

    await preencher();
    await waitFor(() => expect(api.para('GET /ping')).toHaveLength(1));
    expect(screen.queryByRole('radio', { name: 'Público' })).not.toBeOnTheScreen();
    await fireEvent.press(screen.getByRole('button', { name: 'Criar conta' }));

    expect(await aba('Início')).toBeOnTheScreen();
    expect(api.para('POST /auth/registro')[0].corpo).not.toHaveProperty('arroba');
  });
});


describe('seguir e solicitar no Perfil de visitante (ticket 03)', () => {
  type Relacao = RespostaPerfilVisitado['perfil']['relacao'];

  /** GET do perfil que reflete a relação atual, como o servidor. */
  function rotasDaRelacao(visibilidade: 'publico' | 'privado', inicial: Relacao, extra: (e: { relacao: Relacao }) => object) {
    const estado = { relacao: inicial };
    return rotasDoPerfil(false, {
      'GET /social/perfis/bruno': () =>
        visitado({
          perfil: { arroba: 'bruno', nome_exibicao: 'Bruno Lima', visibilidade, proprio: false, relacao: estado.relacao },
          lista: visibilidade === 'publico' || estado.relacao === 'seguindo' ? visitado().corpo.lista : null,
        }),
      ...extra(estado),
    });
  }

  it('segue o público na hora e mostra Seguindo', async () => {
    const api = simularFetch(
      rotasDaRelacao('publico', 'nenhuma', (estado) => ({
        'POST /social/perfis/bruno/seguir': () => {
          estado.relacao = 'seguindo';
          return { status: 200, corpo: { relacao: 'seguindo' } };
        },
      })),
    );
    await abrirLogado('/u/bruno');

    await fireEvent.press(await screen.findByRole('button', { name: 'Seguir' }));

    expect(await screen.findByText('Seguindo')).toBeOnTheScreen();
    expect(api.para('POST /social/perfis/bruno/seguir')).toHaveLength(1);
    expect(screen.queryByRole('button', { name: 'Seguir' })).not.toBeOnTheScreen();
  });

  it('solicita o privado, mostra Solicitado e cancela', async () => {
    const api = simularFetch(
      rotasDaRelacao('privado', 'nenhuma', (estado) => ({
        'POST /social/perfis/bruno/seguir': () => {
          estado.relacao = 'solicitado';
          return { status: 200, corpo: { relacao: 'solicitado' } };
        },
        'DELETE /social/perfis/bruno/pedido': () => {
          estado.relacao = 'nenhuma';
          return { status: 200, corpo: { relacao: 'nenhuma' } };
        },
      })),
    );
    await abrirLogado('/u/bruno');

    await fireEvent.press(await screen.findByRole('button', { name: 'Solicitar' }));
    expect(await screen.findByText('Solicitado')).toBeOnTheScreen();
    await fireEvent.press(screen.getByRole('button', { name: 'Cancelar pedido' }));

    expect(await screen.findByRole('button', { name: 'Solicitar' })).toBeOnTheScreen();
    expect(api.para('DELETE /social/perfis/bruno/pedido')).toHaveLength(1);
  });

  it('nova tentativa negada mostra o texto neutro do servidor', async () => {
    simularFetch(
      rotasDaRelacao('privado', 'nenhuma', () => ({
        'POST /social/perfis/bruno/seguir': erro(409, 'conflito', 'Não é possível solicitar acesso agora.'),
      })),
    );
    await abrirLogado('/u/bruno');

    await fireEvent.press(await screen.findByRole('button', { name: 'Solicitar' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Não é possível solicitar acesso agora.');
    expect(screen.getByRole('button', { name: 'Solicitar' })).toBeOnTheScreen();
  });

  it('aprovado no privado vê a Lista e Seguindo', async () => {
    simularFetch(rotasDaRelacao('privado', 'seguindo', () => ({})));
    await abrirLogado('/u/bruno');

    expect(await screen.findByText('Seguindo')).toBeOnTheScreen();
    expect(screen.getByLabelText('Frieren, Anime · Em progresso · 3 de 28 · Favorito')).toBeOnTheScreen();
  });
});

describe('pedidos em Notícias → Notificações (ticket 03)', () => {
  const pedido = (arroba: string, nome: string) => ({ arroba, nome_exibicao: nome, pedido_em: '2026-12-01T10:00:00Z' });
  const aviso = (titulo: string, lida: boolean) => ({
    origem: 'atualizacao' as const, id_noticia: null, id_midia: 'ANI-1', tipo_midia: 'anime' as const, tipo: 'episodio',
    titulo, midia_nome: 'Frieren', mensagem: 'Novidade', lida, data_criacao: '2026-11-06T10:00:00Z',
  });

  function rotasComPedidos(social: boolean, extra = {}) {
    let pedidos = [pedido('bruno', 'Bruno'), pedido('carla', 'Carla')];
    let lidas = false;
    return rotasDoPerfil(social, {
      'GET /noticias?por_pagina=20': { status: 200, corpo: { itens: [], pagina: 1, por_pagina: 20, total: 0 } },
      'GET /notificacoes': () => ({ status: 200, corpo: { notificacoes: [aviso('Episódio 12', lidas)] } }),
      'PUT /notificacoes/marcar-todas-lidas': () => {
        lidas = true;
        return { status: 200, corpo: { mensagem: 'ok' } };
      },
      'GET /social/pedidos': () => ({ status: 200, corpo: { pedidos } }),
      'POST /social/pedidos/bruno': () => {
        pedidos = pedidos.filter((p) => p.arroba !== 'bruno');
        return { status: 200, corpo: { mensagem: 'Pedido aceito' } };
      },
      ...extra,
    });
  }

  const abaNoticias = () => screen.findByRole('button', { name: /^Notícias,/ });

  it('com o social desligado, nada de pedidos', async () => {
    const api = simularFetch(rotasComPedidos(false));
    await abrirLogado('/noticias?aba=notificacoes');

    expect(await screen.findByText('Episódio 12')).toBeOnTheScreen();
    expect(screen.queryByText('Pedidos para seguir')).not.toBeOnTheScreen();
    expect(api.chamadas.some((c) => c.caminho.startsWith('/social'))).toBe(false);
  });

  it('pedidos no topo; o indicador separa não lidas de pedidos; marcar lidas não os resolve', async () => {
    const api = simularFetch(rotasComPedidos(true));
    await abrirLogado('/noticias?aba=notificacoes');

    expect(await screen.findByText('Pedidos para seguir')).toBeOnTheScreen();
    expect(screen.getByLabelText('Bruno, @bruno')).toBeOnTheScreen();
    await waitFor(async () => expect(await abaNoticias()).toHaveAccessibleName('Notícias, 1 não lida, 2 pedidos'));

    await fireEvent.press(screen.getByRole('button', { name: 'Marcar todas como lidas' }));

    await waitFor(async () => expect(await abaNoticias()).toHaveAccessibleName('Notícias, 2 pedidos'));
    expect(screen.getByLabelText('Carla, @carla')).toBeOnTheScreen();
    expect(api.chamadas.some((c) => c.caminho.startsWith('/social/pedidos/'))).toBe(false);
  });

  it('aceitar envia a decisão e tira o pedido, sem aviso novo', async () => {
    const api = simularFetch(rotasComPedidos(true));
    await abrirLogado('/noticias?aba=notificacoes');

    await fireEvent.press(await screen.findByRole('button', { name: 'Aceitar Bruno' }));

    await waitFor(() => expect(screen.queryByLabelText('Bruno, @bruno')).not.toBeOnTheScreen());
    expect(api.para('POST /social/pedidos/bruno')[0].corpo).toEqual({ decisao: 'aceitar' });
    expect(screen.getByLabelText('Carla, @carla')).toBeOnTheScreen();
    expect(api.para('GET /notificacoes')).toHaveLength(1);
  });

  it('pedido já cancelado avisa que não está mais pendente', async () => {
    simularFetch(
      rotasComPedidos(true, {
        'POST /social/pedidos/carla': erro(404, 'nao_encontrado', 'Este pedido não está mais pendente.'),
      }),
    );
    await abrirLogado('/noticias?aba=notificacoes');

    await fireEvent.press(await screen.findByRole('button', { name: 'Recusar Carla' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Este pedido não está mais pendente.');
  });
});


describe('Privacidade no Perfil (ticket 04)', () => {
  const pessoa = (arroba: string, nome: string) => ({ arroba, nome_exibicao: nome });

  it('separa a privacidade do perfil, do Item e da atividade', async () => {
    simularFetch(rotasDoPerfil(true, { 'GET /social/identidade': { status: 200, corpo: { identidade: identidadeAna } } }));

    await abrirPerfil();

    expect(await screen.findByText(/O perfil decide quem vê sua Lista/)).toHaveTextContent(
      /Item marcado como privado.*ocultar uma entrada/,
    );
  });

  it('fechar mantém só quem o dono marca, com ninguém marcado de início', async () => {
    const identidade = { ...identidadeAna };
    const api = simularFetch(
      rotasDoPerfil(true, {
        'GET /social/identidade': () => ({ status: 200, corpo: { identidade } }),
        'GET /social/seguidores': { status: 200, corpo: { pessoas: [pessoa('bruno', 'Bruno'), pessoa('carla', 'Carla')] } },
        'PATCH /social/identidade': ({ corpo }: { corpo: { visibilidade: 'privado' } }) => {
          identidade.visibilidade = corpo.visibilidade;
          return { status: 200, corpo: { identidade } };
        },
      }),
    );

    await abrirPerfil();
    await fireEvent.press(await screen.findByRole('button', { name: 'Tornar privado' }));

    expect(await screen.findByText(/Os outros perdem o acesso agora/)).toBeOnTheScreen();
    const bruno = await screen.findByRole('checkbox', { name: 'Bruno, @bruno' });
    expect(bruno).not.toBeChecked();
    expect(screen.getByRole('checkbox', { name: 'Carla, @carla' })).not.toBeChecked();
    await fireEvent.press(bruno);
    const botoes = screen.getAllByRole('button', { name: 'Tornar privado' });
    await fireEvent.press(botoes[botoes.length - 1]);

    expect(await screen.findByRole('button', { name: 'Tornar público' })).toBeOnTheScreen();
    expect(api.para('PATCH /social/identidade')[0].corpo).toEqual({ visibilidade: 'privado', manter: ['bruno'] });
  });

  it('publicar mostra quantos pedidos viram seguidores e, se o número mudou, pede nova confirmação', async () => {
    const identidade: Identidade = { ...identidadeAna, visibilidade: 'privado' };
    const previa = { pendentes: 2 };
    const api = simularFetch(
      rotasDoPerfil(true, {
        'GET /social/identidade': { status: 200, corpo: { identidade } },
        'GET /social/identidade/publicacao': () => ({ status: 200, corpo: { ...previa } }),
        'PATCH /social/identidade': ({ corpo }: { corpo: { pendentes_vistos: number } }) =>
          corpo.pendentes_vistos === previa.pendentes
            ? { status: 200, corpo: { identidade: { ...identidade, visibilidade: 'publico' } } }
            : erro(409, 'conflito', 'Os pedidos pendentes mudaram. Confirme de novo.'),
      }),
    );

    await abrirPerfil();
    await fireEvent.press(await screen.findByRole('button', { name: 'Tornar público' }));
    expect(await screen.findByText(/2 pedidos pendentes viram seguidores a partir de agora/)).toHaveTextContent(
      /Nada do que você registrou enquanto o perfil era privado fica público/,
    );
    previa.pendentes = 3;
    const confirmar = () => screen.getAllByRole('button', { name: 'Tornar público' }).at(-1)!;
    await fireEvent.press(confirmar());

    expect(await screen.findByRole('alert')).toHaveTextContent(/Os pedidos pendentes mudaram\./);
    expect(await screen.findByText(/3 pedidos pendentes viram seguidores/)).toBeOnTheScreen();
    await fireEvent.press(confirmar());

    expect(await screen.findByRole('button', { name: 'Tornar privado' })).toBeOnTheScreen();
    expect(api.para('PATCH /social/identidade').map((c) => c.corpo)).toEqual([
      { visibilidade: 'publico', pendentes_vistos: 2 },
      { visibilidade: 'publico', pendentes_vistos: 3 },
    ]);
  });

  it('remove seguidor, deixa de seguir e desbloqueia pelas listas do dono', async () => {
    const listas = {
      seguidores: [pessoa('bruno', 'Bruno')],
      seguindo: [pessoa('carla', 'Carla')],
      bloqueios: [pessoa('davi', 'Davi')],
    };
    const tirar = (qual: keyof typeof listas) => () => {
      listas[qual] = [];
      return { status: 200, corpo: { mensagem: 'ok' } };
    };
    const api = simularFetch(
      rotasDoPerfil(true, {
        'GET /social/identidade': { status: 200, corpo: { identidade: identidadeAna } },
        'GET /social/seguidores': () => ({ status: 200, corpo: { pessoas: listas.seguidores } }),
        'GET /social/seguindo': () => ({ status: 200, corpo: { pessoas: listas.seguindo } }),
        'GET /social/bloqueios': () => ({ status: 200, corpo: { pessoas: listas.bloqueios } }),
        'DELETE /social/seguidores/bruno': tirar('seguidores'),
        'DELETE /social/perfis/carla/seguir': tirar('seguindo'),
        'DELETE /social/bloqueios/davi': tirar('bloqueios'),
      }),
    );

    await abrirPerfil();
    await fireEvent.press(await screen.findByRole('button', { name: 'Remover @bruno' }));
    await fireEvent.press(await screen.findByRole('button', { name: 'Deixar de seguir @carla' }));
    await fireEvent.press(await screen.findByRole('button', { name: 'Desbloquear @davi' }));

    expect(await screen.findByText('Ninguém segue você.')).toBeOnTheScreen();
    expect(await screen.findByText('Você não segue ninguém.')).toBeOnTheScreen();
    expect(await screen.findByText('Ninguém bloqueado.')).toBeOnTheScreen();
    expect(api.para('DELETE /social/seguidores/bruno')).toHaveLength(1);
    expect(api.para('DELETE /social/perfis/carla/seguir')).toHaveLength(1);
    expect(api.para('DELETE /social/bloqueios/davi')).toHaveLength(1);
  });
});

describe('deixar de seguir e bloquear no Perfil de visitante (ticket 04)', () => {
  it('Seguindo tem Deixar de seguir, e o botão volta a Seguir', async () => {
    let relacao: RespostaPerfilVisitado['perfil']['relacao'] = 'seguindo';
    const api = simularFetch(
      rotasDoPerfil(false, {
        'GET /social/perfis/bruno': () => visitado({ perfil: { ...visitado().corpo.perfil, relacao } }),
        'DELETE /social/perfis/bruno/seguir': () => {
          relacao = 'nenhuma';
          return { status: 200, corpo: { relacao: 'nenhuma' } };
        },
      }),
    );
    await abrirLogado('/u/bruno');

    await fireEvent.press(await screen.findByRole('button', { name: 'Deixar de seguir' }));

    expect(await screen.findByRole('button', { name: 'Seguir' })).toBeOnTheScreen();
    expect(api.para('DELETE /social/perfis/bruno/seguir')).toHaveLength(1);
  });

  it('bloquear pede confirmação; cancelar não bloqueia e confirmar troca o perfil pelo aviso', async () => {
    const api = simularFetch(
      rotasDoPerfil(false, {
        'GET /social/perfis/bruno': visitado(),
        'POST /social/bloqueios/bruno': { status: 200, corpo: { mensagem: 'Perfil bloqueado' } },
      }),
    );
    await abrirLogado('/u/bruno');

    await fireEvent.press(await screen.findByRole('button', { name: 'Bloquear' }));
    expect(await screen.findByText(/Desbloquear depois não refaz os vínculos/)).toBeOnTheScreen();
    await fireEvent.press(screen.getByRole('button', { name: 'Cancelar' }));
    expect(api.para('POST /social/bloqueios/bruno')).toHaveLength(0);

    await fireEvent.press(screen.getByRole('button', { name: 'Bloquear' }));
    await fireEvent.press(await screen.findByRole('button', { name: 'Bloquear @bruno' }));

    expect(await screen.findByText(/Você bloqueou @bruno\./)).toBeOnTheScreen();
    expect(screen.queryByText('Frieren')).not.toBeOnTheScreen();
    expect(api.para('POST /social/bloqueios/bruno')).toHaveLength(1);
  });
});
