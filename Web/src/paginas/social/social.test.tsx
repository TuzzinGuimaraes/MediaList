// Perfil social no web (spec perfil-social, ticket 01): adesão no Perfil próprio, cadastro com
// audiência, busca por @, link /u/<arroba> e Perfil de visitante só de leitura.
import { screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import type { Esquemas } from '../../api/tipos';
import { abrirApp, abrirLogado, navPrincipal, preencherLogin, usuarioAna } from '../../testes/app';
import { erro, type Rotas } from '../../testes/fetchSimulado';

const perfil = (social_ativo: boolean): Esquemas['Perfil'] => ({
  id_usuario: usuarioAna.id,
  nome_completo: usuarioAna.nome,
  email: usuarioAna.email,
  nivel_acesso: 'usuario',
  data_cadastro: '2025-03-02T12:00:00',
  biografia: null,
  foto_perfil: null,
  nota_media_usuario: null,
  total_midias: 0,
  total_animes: 0,
  total_mangas: 0,
  total_jogos: 0,
  total_favoritos: 0,
  social_ativo,
});

function rotasDoPerfil(social_ativo: boolean, extra: Rotas = {}): Rotas {
  return {
    'GET /usuario/perfil': { status: 200, corpo: { perfil: perfil(social_ativo) } },
    'GET /usuario/estatisticas': {
      status: 200,
      corpo: { resumo: { total_midias: 0, concluidos: 0, em_andamento: 0, favoritos: 0 }, estatisticas: [] },
    },
    'GET /lista': { status: 200, corpo: { lista: [] } },
    'GET /integracoes': { status: 200, corpo: { integracoes: [] } },
    'GET /usuario/conquistas/destaques': {
      status: 200,
      corpo: { destaques: [], automaticos: true, total: { conquistas: 0, jogos: 0 } },
    },
    ...extra,
  };
}

const identidadeAna: Esquemas['Identidade'] = { arroba: 'ana_souza', nome_exibicao: 'Ana', visibilidade: 'publico' };

function visitado(dados: Partial<Esquemas['RespostaPerfilVisitado']> = {}): Esquemas['RespostaPerfilVisitado'] {
  return {
    perfil: { arroba: 'bruno', nome_exibicao: 'Bruno Lima', visibilidade: 'publico', proprio: false, relacao: 'nenhuma' },
    lista: [
      {
        id_midia: 'MID-1', titulo: 'Frieren', tipo: 'anime', capa: null, total: 28,
        status_consumo: 'assistindo', progresso_atual: 3, favorito: true,
      },
      {
        id_midia: 'MID-2', titulo: 'Hades', tipo: 'jogo', capa: null, total: null,
        status_consumo: 'jogando', progresso_atual: 40, favorito: false,
      },
    ],
    ...dados,
  };
}

const perfilPrivado = { arroba: 'bruno', nome_exibicao: 'Bruno Lima', visibilidade: 'privado', proprio: false } as const;

const secaoSocial = () => screen.findByRole('region', { name: 'Perfil social' });

describe('Perfil social no Perfil próprio', () => {
  it('com o social desligado não há seção nem chamada social', async () => {
    const { api } = await abrirLogado('/perfil', { rotas: rotasDoPerfil(false) });

    await screen.findByRole('region', { name: 'Resumo' });
    expect(screen.queryByRole('region', { name: 'Perfil social' })).not.toBeInTheDocument();
    expect(api.chamadas.some((c) => c.caminho.startsWith('/social'))).toBe(false);
  });

  it('conta sem identidade confirma nome, @ e audiência, com Privado pré-selecionado', async () => {
    const { user, api } = await abrirLogado('/perfil', {
      rotas: rotasDoPerfil(true, {
        'GET /social/identidade': { status: 200, corpo: { identidade: null } },
        'POST /social/identidade': ({ corpo }) => ({ status: 201, corpo: { identidade: { ...corpo } } }),
      }),
    });

    const secao = await secaoSocial();
    expect(await within(secao).findByRole('radio', { name: /Privado/ })).toBeChecked();
    expect(within(secao).getByRole('radio', { name: /Público/ })).toHaveAccessibleDescription(/vê sua Lista atual/);
    await user.type(within(secao).getByLabelText('Nome de exibição'), 'Ana');
    await user.type(within(secao).getByLabelText('@ (não muda depois)'), '@Ana_Souza');
    await user.click(within(secao).getByRole('radio', { name: /Público/ }));
    await user.click(within(secao).getByRole('button', { name: 'Confirmar identidade' }));

    expect(await within(secao).findByText('@ana_souza')).toBeInTheDocument();
    expect(within(secao).getByRole('link', { name: /\/u\/ana_souza$/ })).toHaveAttribute('href', '/u/ana_souza');
    expect(api.para('POST /social/identidade')[0]?.corpo).toEqual({
      arroba: 'ana_souza', nome_exibicao: 'Ana', visibilidade: 'publico',
    });
  });

  it('@ em uso mostra a mensagem do servidor', async () => {
    const { user } = await abrirLogado('/perfil', {
      rotas: rotasDoPerfil(true, {
        'GET /social/identidade': { status: 200, corpo: { identidade: null } },
        'POST /social/identidade': erro(409, 'conflito', 'Esse @ já está em uso. Escolha outro.'),
      }),
    });

    const secao = await secaoSocial();
    await user.type(await within(secao).findByLabelText('Nome de exibição'), 'Ana');
    await user.type(within(secao).getByLabelText('@ (não muda depois)'), 'ana_souza');
    await user.click(within(secao).getByRole('button', { name: 'Confirmar identidade' }));

    expect(await within(secao).findByRole('alert')).toHaveTextContent('Esse @ já está em uso. Escolha outro.');
  });

  it('@ inválido não chega ao servidor', async () => {
    const { user, api } = await abrirLogado('/perfil', {
      rotas: rotasDoPerfil(true, { 'GET /social/identidade': { status: 200, corpo: { identidade: null } } }),
    });

    const secao = await secaoSocial();
    await user.type(await within(secao).findByLabelText('Nome de exibição'), 'Ana');
    await user.type(within(secao).getByLabelText('@ (não muda depois)'), 'a-b');
    await user.click(within(secao).getByRole('button', { name: 'Confirmar identidade' }));

    expect(await within(secao).findByRole('alert')).toHaveTextContent('Use de 3 a 20 letras minúsculas, números ou _.');
    expect(api.para('POST /social/identidade')).toHaveLength(0);
  });

  it('muda o nome de exibição sem mudar o @', async () => {
    const { user, api } = await abrirLogado('/perfil', {
      rotas: rotasDoPerfil(true, {
        'GET /social/identidade': { status: 200, corpo: { identidade: identidadeAna } },
        'PATCH /social/identidade': ({ corpo }) => ({ status: 200, corpo: { identidade: { ...identidadeAna, ...corpo } } }),
      }),
    });

    const secao = await secaoSocial();
    const nome = await within(secao).findByLabelText('Nome de exibição');
    await user.clear(nome);
    await user.type(nome, 'Ana S.');
    await user.click(within(secao).getByRole('button', { name: 'Salvar nome' }));

    await waitFor(() => expect(api.para('PATCH /social/identidade')[0]?.corpo).toEqual({ nome_exibicao: 'Ana S.' }));
    expect(within(secao).getByText('@ana_souza')).toBeInTheDocument();
  });

  it('busca pessoas pelo @ e abre o perfil', async () => {
    const { user, api, historico } = await abrirLogado('/perfil', {
      rotas: rotasDoPerfil(true, {
        'GET /social/identidade': { status: 200, corpo: { identidade: identidadeAna } },
        'GET /social/usuarios': {
          status: 200,
          corpo: { usuarios: [{ arroba: 'bruno', nome_exibicao: 'Bruno Lima', visibilidade: 'privado' }] },
        },
        'GET /social/perfis/bruno': { status: 200, corpo: visitado() },
      }),
    });

    const secao = await secaoSocial();
    await user.type(await within(secao).findByLabelText('Buscar pelo @'), '@Br');
    await user.click(await within(secao).findByRole('link', { name: /Bruno Lima/ }));

    expect(api.para('GET /social/usuarios').at(-1)?.query.get('busca')).toBe('br');
    await screen.findByRole('heading', { name: 'Bruno Lima', level: 1 });
    expect(historico.location.pathname).toBe('/u/bruno');
  });
});

describe('Perfil de visitante', () => {
  it('público mostra a Lista visível com estado, progresso e favorito', async () => {
    await abrirLogado('/u/bruno', { rotas: { 'GET /social/perfis/bruno': { status: 200, corpo: visitado() } } });

    expect(await screen.findByRole('heading', { name: 'Bruno Lima', level: 1 })).toBeInTheDocument();
    expect(screen.getByText('@bruno')).toBeInTheDocument();
    const lista = screen.getByRole('region', { name: 'Lista' });
    const [frieren, hades] = within(lista).getAllByRole('listitem');
    expect(frieren).toHaveTextContent('Frieren');
    expect(frieren).toHaveTextContent('Anime · Em progresso · 3 de 28 · Favorito');
    expect(within(frieren!).getByRole('link', { name: 'Frieren' })).toHaveAttribute('href', '/midia/MID-1');
    expect(hades).toHaveTextContent('Jogo · Em progresso · 40 h');
    expect(hades).not.toHaveTextContent('Favorito');
  });

  it('privado mostra só a identidade mínima', async () => {
    await abrirLogado('/u/bruno', {
      rotas: {
        'GET /social/perfis/bruno': {
          status: 200,
          corpo: visitado({ perfil: { ...perfilPrivado, relacao: 'nenhuma' }, lista: null }),
        },
      },
    });

    expect(await screen.findByRole('heading', { name: 'Perfil privado' })).toBeInTheDocument();
    expect(screen.getByText('Só a pessoa vê a Lista deste perfil.')).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'Lista' })).not.toBeInTheDocument();
    expect(screen.queryAllByRole('listitem')).toHaveLength(0);
  });

  it('@ inexistente diz que o perfil não foi encontrado', async () => {
    await abrirLogado('/u/ninguem', {
      rotas: { 'GET /social/perfis/ninguem': erro(404, 'nao_encontrado', 'Perfil não encontrado') },
    });

    expect(await screen.findByRole('heading', { name: 'Perfil não encontrado' })).toBeInTheDocument();
  });

  it('o próprio @ abre o Perfil próprio', async () => {
    const { historico } = await abrirLogado('/u/ana_souza', {
      rotas: rotasDoPerfil(false, {
        'GET /social/perfis/ana_souza': {
          status: 200,
          corpo: visitado({ perfil: { ...identidadeAna, proprio: true, relacao: 'nenhuma' } }),
        },
      }),
    });

    await waitFor(() => expect(historico.location.pathname).toBe('/perfil'));
    expect(await screen.findByRole('region', { name: 'Resumo' })).toBeInTheDocument();
  });

  it('sem login, o link pede para entrar e volta ao perfil', async () => {
    const { user, historico } = abrirApp('/u/bruno', {
      rotas: { 'GET /social/perfis/bruno': { status: 200, corpo: visitado() } },
    });

    expect(await screen.findByRole('heading', { name: 'Entrar' })).toBeInTheDocument();
    await preencherLogin(user, usuarioAna.email, 'segredo1');
    await navPrincipal();

    expect(await screen.findByRole('heading', { name: 'Bruno Lima', level: 1 })).toBeInTheDocument();
    expect(historico.location.pathname).toBe('/u/bruno');
  });
});

describe('Seguir e solicitar no Perfil de visitante', () => {
  type Relacao = Esquemas['PerfilVisitado']['relacao'];

  /** GET do perfil que reflete o estado atual da relação, como o servidor. */
  function rotasDaRelacao(visibilidade: 'publico' | 'privado', inicial: Relacao, extra: (r: { relacao: Relacao }) => Rotas) {
    const estado = { relacao: inicial };
    return {
      'GET /social/perfis/bruno': () => ({
        status: 200,
        corpo: visitado({
          perfil: { ...perfilPrivado, visibilidade, relacao: estado.relacao },
          lista: visibilidade === 'publico' || estado.relacao === 'seguindo' ? visitado().lista : null,
        }),
      }),
      ...extra(estado),
    };
  }

  it('segue o público na hora e passa a mostrar Seguindo, sem ação de deixar de seguir', async () => {
    const { user, api } = await abrirLogado('/u/bruno', {
      rotas: rotasDaRelacao('publico', 'nenhuma', (estado) => ({
        'POST /social/perfis/bruno/seguir': () => {
          estado.relacao = 'seguindo';
          return { status: 200, corpo: { relacao: 'seguindo' } };
        },
      })),
    });

    await user.click(await screen.findByRole('button', { name: 'Seguir' }));

    expect(await screen.findByText('Seguindo')).toBeInTheDocument();
    expect(api.para('POST /social/perfis/bruno/seguir')).toHaveLength(1);
    expect(screen.queryByRole('button', { name: /Seguir|Deixar/ })).not.toBeInTheDocument();
  });

  it('solicita o privado, mostra Solicitado e cancela', async () => {
    const { user, api } = await abrirLogado('/u/bruno', {
      rotas: rotasDaRelacao('privado', 'nenhuma', (estado) => ({
        'POST /social/perfis/bruno/seguir': () => {
          estado.relacao = 'solicitado';
          return { status: 200, corpo: { relacao: 'solicitado' } };
        },
        'DELETE /social/perfis/bruno/pedido': () => {
          estado.relacao = 'nenhuma';
          return { status: 200, corpo: { relacao: 'nenhuma' } };
        },
      })),
    });

    await user.click(await screen.findByRole('button', { name: 'Solicitar' }));
    expect(await screen.findByText('Solicitado')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Perfil privado' })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Cancelar pedido' }));

    expect(await screen.findByRole('button', { name: 'Solicitar' })).toBeInTheDocument();
    expect(api.para('DELETE /social/perfis/bruno/pedido')).toHaveLength(1);
  });

  it('nova tentativa negada mostra o texto neutro do servidor e continua em Solicitar', async () => {
    const { user } = await abrirLogado('/u/bruno', {
      rotas: rotasDaRelacao('privado', 'nenhuma', () => ({
        'POST /social/perfis/bruno/seguir': erro(409, 'conflito', 'Não é possível solicitar acesso agora.'),
      })),
    });

    await user.click(await screen.findByRole('button', { name: 'Solicitar' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Não é possível solicitar acesso agora.');
    expect(screen.getByRole('button', { name: 'Solicitar' })).toBeEnabled();
  });

  it('cancelar um pedido já aceito avisa e mostra o estado real', async () => {
    const { user } = await abrirLogado('/u/bruno', {
      rotas: rotasDaRelacao('privado', 'solicitado', (estado) => ({
        'DELETE /social/perfis/bruno/pedido': () => {
          estado.relacao = 'seguindo';
          return erro(404, 'nao_encontrado', 'Este pedido não está mais pendente.');
        },
      })),
    });

    await user.click(await screen.findByRole('button', { name: 'Cancelar pedido' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Este pedido não está mais pendente.');
    expect(await screen.findByText('Seguindo')).toBeInTheDocument();
    expect(screen.getByRole('region', { name: 'Lista' })).toBeInTheDocument();
  });
});

describe('Cadastro', () => {
  const registro = { 'POST /auth/registro': { status: 201, corpo: { mensagem: 'ok', id_usuario: 'USR-ana' } } };

  async function preencher(user: ReturnType<typeof abrirApp>['user']) {
    await user.type(await screen.findByLabelText('Nome'), 'Ana Souza');
    await user.type(screen.getByLabelText('Email'), 'ana@exemplo.com');
    await user.type(screen.getByLabelText('Senha'), 'segredo1');
  }

  it('com o social ligado, Público vem pré-selecionado e Privado fica ao lado, com a audiência', async () => {
    const { user, api } = abrirApp('/registro', {
      rotas: { ...registro, 'GET /ping': { status: 200, corpo: { status: 'ok', social_ativo: true } } },
    });

    await preencher(user);
    const publico = await screen.findByRole('radio', { name: /Público/ });
    expect(publico).toBeChecked();
    expect(publico).toHaveAccessibleDescription(/vê sua Lista atual/);
    expect(screen.getByRole('radio', { name: /Privado/ })).toHaveAccessibleDescription(/só seu nome e seu @/);
    await user.type(screen.getByLabelText('Nome de exibição'), 'Ana');
    await user.type(screen.getByLabelText('@ (não muda depois)'), 'ana_souza');
    await user.click(screen.getByRole('button', { name: 'Criar conta' }));
    await navPrincipal();

    expect(api.para('POST /auth/registro')[0]?.corpo).toMatchObject({
      nome_completo: 'Ana Souza', arroba: 'ana_souza', nome_exibicao: 'Ana', visibilidade: 'publico',
    });
  });

  it('com o social desligado, cadastra sem identidade', async () => {
    const { user, api } = abrirApp('/registro', { rotas: registro });

    await preencher(user);
    await user.click(screen.getByRole('button', { name: 'Criar conta' }));
    await navPrincipal();

    expect(screen.queryByRole('radio', { name: /Público/ })).not.toBeInTheDocument();
    expect(api.para('POST /auth/registro')[0]?.corpo).not.toHaveProperty('arroba');
  });
});
