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
    ...extra,
  };
}

const identidadeAna: Identidade = { arroba: 'ana_souza', nome_exibicao: 'Ana', visibilidade: 'publico' };

function visitado(dados: Partial<RespostaPerfilVisitado> = {}): { status: 200; corpo: RespostaPerfilVisitado } {
  return {
    status: 200,
    corpo: {
      perfil: { arroba: 'bruno', nome_exibicao: 'Bruno Lima', visibilidade: 'publico', proprio: false },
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
});

describe('Perfil de visitante', () => {
  it('público mostra a Lista visível com estado, progresso e favorito, sem ações', async () => {
    simularFetch(rotasDoPerfil(false, { 'GET /social/perfis/bruno': visitado() }));

    await abrirLogado('/u/bruno');

    expect(await screen.findByRole('header', { name: 'Bruno Lima' })).toBeOnTheScreen();
    expect(screen.getByText('@bruno · Público')).toBeOnTheScreen();
    expect(screen.getByLabelText('Frieren, Anime · Em progresso · 3 de 28 · Favorito')).toBeOnTheScreen();
    expect(screen.getByLabelText('Hades, Jogo · Em progresso · 40 h')).toBeOnTheScreen();
    expect(screen.queryByRole('button', { name: /Seguir|Solicitar/ })).not.toBeOnTheScreen();
  });

  it('privado mostra só a identidade mínima', async () => {
    simularFetch(
      rotasDoPerfil(false, {
        'GET /social/perfis/bruno': visitado({
          perfil: { arroba: 'bruno', nome_exibicao: 'Bruno Lima', visibilidade: 'privado', proprio: false },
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
      rotasDoPerfil(false, { 'GET /social/perfis/ana_souza': visitado({ perfil: { ...identidadeAna, proprio: true } }) }),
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
