import { fireEvent, screen, waitFor } from 'expo-router/testing-library';

import type { EntradaHistorico, RespostaMe, RespostaPerfil, RespostaPermissoes } from '../api/tipos';
import { erro } from './contrato';
import { loginOk, type Requisicao, type Resposta, simularFetch } from './fetchSimulado';
import { aba, abrirLogado, entrarPeloLogin } from './sessao';

function entrada(id: string, extra: Partial<EntradaHistorico> = {}): EntradaHistorico {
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

const pagina = (itens: EntradaHistorico[], proximo: string | null = null): Resposta => ({
  status: 200,
  corpo: { itens, proximo },
});

const PRIMEIRA = 'GET /atividade?escopo=eu';

describe('Atividade', () => {
  it('lista o histórico próprio com a frase, a hora do registro e "Só você" na oculta', async () => {
    simularFetch({
      [PRIMEIRA]: pagina([
        entrada('A1'),
        entrada('A2', { tipo: 'conclusao', status_consumo: 'completo', progresso_de: 11, progresso_para: 12, oculta: true }),
      ]),
    });

    await abrirLogado('/atividade');

    expect(await screen.findByRole('header', { name: 'Atividade' })).toBeOnTheScreen();
    expect(screen.getByText('Só eu')).toBeOnTheScreen();
    expect(await screen.findByRole('link', { name: 'Obra A1' })).toBeOnTheScreen();
    expect(screen.getByText('Avançou do episódio 3 ao 6')).toBeOnTheScreen();
    expect(screen.getAllByText('01/12/2026 às 14:05')).toHaveLength(2);
    expect(screen.getByText('Concluiu')).toBeOnTheScreen();
    expect(screen.getAllByText('Só você')).toHaveLength(1);
    expect(screen.getByRole('button', { name: 'Mostrar: Obra A2, Concluiu' })).toBeOnTheScreen();
  });

  it('"Carregar mais" pede a página seguinte pelo cursor', async () => {
    const api = simularFetch({
      [PRIMEIRA]: pagina([entrada('A1')], 'C1'),
      'GET /atividade?escopo=eu&cursor=C1': pagina([entrada('A21')]),
    });

    await abrirLogado('/atividade');
    await fireEvent.press(await screen.findByRole('button', { name: 'Carregar mais' }));

    expect(await screen.findByRole('link', { name: 'Obra A21' })).toBeOnTheScreen();
    expect(screen.getByRole('link', { name: 'Obra A1' })).toBeOnTheScreen();
    expect(screen.queryByRole('button', { name: 'Carregar mais' })).toBeNull();
    expect(api.para('GET /atividade?escopo=eu&cursor=C1')).toHaveLength(1);
  });

  it('sem nada, diz que as próximas mudanças aparecem ali', async () => {
    simularFetch({ [PRIMEIRA]: pagina([]) });

    await abrirLogado('/atividade');

    expect(await screen.findByText(/Nenhuma atividade ainda/)).toBeOnTheScreen();
  });

  it('falha mostra o erro e "Tentar de novo" recupera', async () => {
    let falhar = true;
    simularFetch({ [PRIMEIRA]: () => (falhar ? erro(500, 'erro_interno', 'Erro interno') : pagina([entrada('A1')])) });

    await abrirLogado('/atividade');
    // 5xx tenta de novo uma vez sozinho (api/consulta.ts) antes de mostrar o erro.
    expect(await screen.findByRole('alert', {}, { timeout: 3000 })).toHaveTextContent('Erro interno');
    falhar = false;
    await fireEvent.press(screen.getByRole('button', { name: 'Tentar de novo' }));

    expect(await screen.findByRole('link', { name: 'Obra A1' })).toBeOnTheScreen();
  });

  it('ocultar grava e relê; a entrada volta marcada "Só você"', async () => {
    let oculta = false;
    const api = simularFetch({
      [PRIMEIRA]: () => pagina([entrada('A1', { oculta })]),
      'PUT /atividade/A1': (req: Requisicao) => {
        oculta = req.corpo.oculta;
        return { status: 200, corpo: { mensagem: 'ok' } };
      },
    });

    await abrirLogado('/atividade');
    await fireEvent.press(await screen.findByRole('button', { name: 'Ocultar: Obra A1, Avançou do episódio 3 ao 6' }));

    expect(await screen.findByText('Só você')).toBeOnTheScreen();
    expect(api.para('PUT /atividade/A1')[0]!.corpo).toEqual({ oculta: true });
  });
});

describe('Perfil leva à Atividade', () => {
  const me: Resposta = {
    status: 200,
    corpo: {
      usuario: { id_usuario: 'USR-20261106-00007', nome_completo: 'Ana Souza', email: 'ana@exemplo.com', foto_perfil: null },
      deve_trocar_senha: false,
    } satisfies RespostaMe,
  };
  const permissoes: Resposta = { status: 200, corpo: { permissoes: { nivel_acesso: 'usuario' } } satisfies RespostaPermissoes };

  function perfil(social_ativo: boolean): Resposta {
    const corpo: RespostaPerfil = {
      perfil: {
        id_usuario: 'USR-20261106-00007', nome_completo: 'Ana Souza', email: 'ana@exemplo.com', foto_perfil: null,
        biografia: null, data_cadastro: '2025-03-02T12:00:00Z', total_midias: 0, total_animes: 0, total_mangas: 0,
        total_jogos: 0, nota_media_usuario: null, total_favoritos: 0, nivel_acesso: 'usuario', social_ativo,
      },
    };
    return { status: 200, corpo };
  }

  function rotas(social: boolean) {
    return simularFetch({
      'POST /auth/login': loginOk({ access: 'A1', refresh: 'R1' }),
      'GET /auth/me': me,
      'GET /usuario/permissoes': permissoes,
      'GET /usuario/perfil': perfil(social),
      // As outras seções do Perfil, vazias.
      'GET /usuario/estatisticas': {
        status: 200,
        corpo: { estatisticas: [], resumo: { total_midias: 0, concluidos: 0, em_andamento: 0, favoritos: 0 } },
      },
      'GET /lista': { status: 200, corpo: { lista: [] } },
      'GET /integracoes': { status: 200, corpo: { integracoes: [] } },
      'GET /usuario/conquistas/destaques': {
        status: 200,
        corpo: { destaques: [], automaticos: true, total: { conquistas: 0, jogos: 0 } },
      },
      [PRIMEIRA]: pagina([entrada('A1')]),
    });
  }

  it('com o social ligado no servidor, "Ver minha atividade" abre a tela', async () => {
    rotas(true);
    await entrarPeloLogin();
    await fireEvent.press(await aba('Perfil'));

    await fireEvent.press(await screen.findByRole('button', { name: 'Ver minha atividade' }));

    expect(await screen.findByRole('header', { name: 'Atividade' })).toBeOnTheScreen();
  });

  it('desligado, o Perfil não oferece a Atividade', async () => {
    const api = rotas(false);
    await entrarPeloLogin();
    await fireEvent.press(await aba('Perfil'));

    await waitFor(() => expect(api.para('GET /usuario/perfil')).toHaveLength(1));
    expect(await screen.findByText('Ana Souza')).toBeOnTheScreen();
    expect(screen.queryByRole('button', { name: 'Ver minha atividade' })).toBeNull();
  });
});
