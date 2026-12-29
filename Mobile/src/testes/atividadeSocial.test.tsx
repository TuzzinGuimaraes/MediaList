// Atividade autorizada no app (spec perfil-social, ticket 05): o bloco do Início, Todos/Só eu e a atividade do
// Perfil de visitante, nas telas reais e com o fetch simulado.
import { act, fireEvent, screen, waitFor, within } from 'expo-router/testing-library';
import * as SecureStore from 'expo-secure-store';

import type { EntradaAtividade, RespostaPerfilVisitado } from '../api/tipos';
import { erro } from './contrato';
import { loginOk, type Resposta, simularFetch, usuarioAna } from './fetchSimulado';
import { rotasDoInicio } from './inicio';
import { anime, itemDaLista } from './midias';
import { abrirLogado, aba, preencherLogin } from './sessao';

const bruno = { arroba: 'bruno', nome_exibicao: 'Bruno Lima' };

function entrada(id: string, extra: Partial<EntradaAtividade> = {}): EntradaAtividade {
  return {
    id_atividade: id,
    autor: bruno,
    proprio: false,
    so_voce: false,
    tipo: 'avanco',
    status_consumo: 'lendo',
    progresso_de: 3,
    progresso_para: 6,
    registrado_em: '2026-12-01T14:05:00',
    atualizado_em: '2026-12-01T14:05:00',
    id_midia: `M-${id}`,
    tipo_midia: 'manga',
    titulo: `Obra ${id}`,
    ...extra,
  };
}

const pagina = (itens: EntradaAtividade[], proximo: string | null = null): Resposta => ({
  status: 200,
  corpo: { itens, proximo },
});

const ligado = { 'GET /ping': { status: 200, corpo: { status: 'ok', social_ativo: true } } };
const quase = anime({
  id_midia: 'MID-ANM-9',
  titulo_romaji: 'Quase',
  status_anime: 'em_exibicao',
  numero_episodios: 12,
  episodios_lancados: 5,
});

/** O Início com um anime em exibição na Continuar (e na faixa do +1). */
function inicio(extra: Record<string, unknown> = {}) {
  return {
    ...rotasDoInicio(),
    'GET /lista': {
      status: 200,
      corpo: { lista: [itemDaLista(quase, { status_consumo: 'assistindo', progresso_atual: 3, progresso_total: 12 })] },
    },
    ...ligado,
    ...extra,
  };
}

const bloco = async () => within(await screen.findByLabelText('Atividade'));

describe('Atividade no Início', () => {
  it('abaixo de Continuar, até 5 linhas com autor, verbo com a unidade, título, Tipo e hora', async () => {
    simularFetch(
      inicio({
        'GET /atividade/todos': pagina([
          entrada('A1'),
          entrada('A2', { autor: null, proprio: true, so_voce: true, tipo: 'estado', status_consumo: 'pausado' }),
          ...['A3', 'A4', 'A5', 'A6', 'A7'].map((id) => entrada(id)),
        ]),
      }),
    );

    await abrirLogado();

    const atividade = await bloco();
    expect(await atividade.findByRole('link', { name: 'Obra A1' })).toBeOnTheScreen();
    const secoes = screen.getAllByRole('header').map((h) => h.props.children);
    expect(secoes.indexOf('Atividade')).toBe(secoes.indexOf('Continuar') + 1);
    expect(atividade.getAllByRole('link', { name: /^Obra / })).toHaveLength(5);
    expect(atividade.getAllByRole('link', { name: 'Bruno Lima' })).toHaveLength(4);
    expect(atividade.getAllByText('· Avançou do capítulo 3 ao 6')).toHaveLength(4);
    expect(atividade.getAllByText('Mangá').length).toBe(5);
    expect(atividade.getByText('Você')).toBeOnTheScreen();
    expect(atividade.getByText('Só você')).toBeOnTheScreen();

    await fireEvent.press(atividade.getAllByRole('link', { name: 'Bruno Lima' })[0]);
    await waitFor(() => expect(screen).toHavePathname('/u/bruno'));
  });

  it('entrada da Steam diz o delta desde a última sincronização, com o título levando à Mídia', async () => {
    simularFetch(
      inicio({
        'GET /atividade/todos': pagina([
          entrada('S1', { tipo: 'horas', tipo_midia: 'jogo', status_consumo: 'jogando', progresso_de: 40, progresso_para: 43, titulo: 'Hades' }),
        ]),
      }),
    );

    await abrirLogado();

    const atividade = await bloco();
    expect(await atividade.findByText('· Steam registrou +3 h desde a última sincronização')).toBeOnTheScreen();
    expect(atividade.getAllByText(/Hades/)).toHaveLength(1);
    expect(atividade.getByRole('link', { name: 'Hades' })).toBeOnTheScreen();
  });

  it('"Ver toda a atividade" abre Todos, e Só eu troca para o histórico próprio', async () => {
    simularFetch(
      inicio({
        'GET /atividade/todos': pagina([entrada('A1')], 'C1'),
        'GET /atividade/todos?cursor=C1': pagina([entrada('A21')]),
        'GET /atividade?escopo=eu': { status: 200, corpo: { itens: [], proximo: null } },
      }),
    );

    await abrirLogado();
    await fireEvent.press((await bloco()).getByRole('link', { name: 'Ver toda a atividade' }));

    await waitFor(() => expect(screen).toHavePathname('/atividade'));
    expect(screen).toHaveSearchParams({ escopo: 'todos' });
    expect(await screen.findByRole('tab', { name: 'Todos', selected: true })).toBeOnTheScreen();
    await fireEvent.press(await screen.findByRole('button', { name: 'Carregar mais' }));
    expect(await screen.findByRole('link', { name: 'Obra A21' })).toBeOnTheScreen();

    await fireEvent.press(screen.getByRole('tab', { name: 'Só eu' }));
    expect(await screen.findByText(/Nenhuma atividade ainda. Suas próximas mudanças/)).toBeOnTheScreen();
  });

  it('falha fica no bloco, com Tentar de novo; Continuar e o +1 seguem', async () => {
    let falhar = true;
    const api = simularFetch(
      inicio({
        'GET /atividade/todos': () => (falhar ? erro(400, 'dados_invalidos', 'Falhou') : pagina([entrada('A1')])),
        'PUT /lista/LST-MID-ANM-9/progresso': { status: 200, corpo: { mensagem: 'ok' } },
      }),
    );

    await abrirLogado();

    const atividade = await bloco();
    expect(await atividade.findByText('Não foi possível carregar a atividade.')).toBeOnTheScreen();
    expect(screen.getByLabelText('Continuar')).toBeOnTheScreen();
    await fireEvent.press(within(screen.getByLabelText('Para assistir agora')).getByRole('button', { name: 'Mais um em Quase' }));
    await waitFor(() => expect(api.para('PUT /lista/LST-MID-ANM-9/progresso')).toHaveLength(1));

    falhar = false;
    await fireEvent.press(await (await bloco()).findByRole('button', { name: 'Tentar de novo' }));
    expect(await (await bloco()).findByRole('link', { name: 'Obra A1' })).toBeOnTheScreen();
  });

  it('com o social desligado não há bloco nem chamada', async () => {
    const api = simularFetch(inicio({ 'GET /ping': { status: 200, corpo: { status: 'ok', social_ativo: false } } }));

    await abrirLogado();

    await screen.findByLabelText('Continuar');
    expect(screen.queryByLabelText('Atividade')).toBeNull();
    expect(api.para('GET /atividade/todos')).toHaveLength(0);
  });
});

function visitado(dados: Partial<RespostaPerfilVisitado> = {}): Resposta {
  return {
    status: 200,
    corpo: { perfil: { ...bruno, visibilidade: 'privado', proprio: false, relacao: 'seguindo' }, lista: [], ...dados },
  };
}

describe('Atividade no Perfil de visitante', () => {
  it('depois da Lista, paginada', async () => {
    simularFetch({
      'GET /social/perfis/bruno': visitado(),
      'GET /social/perfis/bruno/atividade': pagina([entrada('A1')], 'C1'),
      'GET /social/perfis/bruno/atividade?cursor=C1': pagina([entrada('A21')]),
    });

    await abrirLogado('/u/bruno');

    expect(await screen.findByRole('link', { name: 'Obra A1' })).toBeOnTheScreen();
    const secoes = screen.getAllByRole('header').map((h) => h.props.children);
    expect(secoes.slice(-2)).toEqual(['Lista', 'Atividade']);
    await fireEvent.press(screen.getByRole('button', { name: 'Carregar mais' }));
    expect(await screen.findByRole('link', { name: 'Obra A21' })).toBeOnTheScreen();
  });

  it('privado sem acesso não pede nem mostra atividade', async () => {
    const api = simularFetch({
      'GET /social/perfis/bruno': visitado({
        perfil: { ...bruno, visibilidade: 'privado', proprio: false, relacao: 'nenhuma' },
        lista: null,
      }),
    });

    await abrirLogado('/u/bruno');

    expect(await screen.findByText('Perfil privado')).toBeOnTheScreen();
    expect(screen.queryByText('Atividade')).toBeNull();
    expect(api.para('GET /social/perfis/bruno/atividade')).toHaveLength(0);
  });
});

/** O que o Perfil próprio pede para mostrar o Sair (o social dele desligado, para não pedir mais). */
const perfilProprio = {
  'GET /auth/me': {
    status: 200,
    corpo: {
      usuario: { id_usuario: usuarioAna.id, nome_completo: usuarioAna.nome, email: usuarioAna.email, foto_perfil: null },
      deve_trocar_senha: false,
    },
  },
  'GET /usuario/permissoes': { status: 200, corpo: { permissoes: { nivel_acesso: 'usuario' } } },
  'GET /usuario/perfil': {
    status: 200,
    corpo: {
      perfil: {
        id_usuario: usuarioAna.id, nome_completo: usuarioAna.nome, email: usuarioAna.email, nivel_acesso: 'usuario',
        data_cadastro: '2025-03-02T12:00:00Z', biografia: null, foto_perfil: null, nota_media_usuario: null,
        total_midias: 0, total_animes: 0, total_mangas: 0, total_jogos: 0, total_favoritos: 0, social_ativo: false,
      },
    },
  },
  'GET /usuario/estatisticas': {
    status: 200,
    corpo: { estatisticas: [], resumo: { total_midias: 0, concluidos: 0, em_andamento: 0, favoritos: 0 } },
  },
  'GET /integracoes': { status: 200, corpo: { integracoes: [] } },
  'GET /preferencias': {
    status: 200,
    corpo: { preferencias: { tema: 'light', idioma: 'pt-BR', notificacoes_ativas: true, avisar_noticias: true, avisar_episodios: true } },
  },
  'GET /usuario/conquistas/destaques': {
    status: 200,
    corpo: { destaques: [], automaticos: true, total: { conquistas: 0, jogos: 0 } },
  },
};

describe('Atividade e a sessão', () => {
  it('resposta que chega depois de sair é descartada; a próxima conta não vê nada da anterior', async () => {
    const carla = { ...usuarioAna, id: 'USR-carla', nome: 'Carla', email: 'carla@exemplo.com' };
    let soltar: (r: Resposta) => void = () => {};
    let primeira = true;
    const api = simularFetch(
      inicio({
        'GET /atividade/todos': () => {
          if (!primeira) return pagina([]);
          primeira = false;
          return new Promise<Resposta>((r) => {
            soltar = r;
          });
        },
        'POST /auth/logout': { status: 200, corpo: { mensagem: 'ok' } },
        ...perfilProprio,
        'POST /auth/login': {
          status: 200,
          corpo: { ...(loginOk({ access: 'C1', refresh: 'RC' }).corpo as object), usuario: carla },
        },
      }),
    );

    await abrirLogado();
    await bloco();
    await fireEvent.press(await aba('Perfil'));
    await fireEvent.press(await screen.findByRole('button', { name: 'Sair' }));
    await preencherLogin(carla.email, 'segredo1');
    await aba('Início');
    soltar(pagina([entrada('DE-ANA')]));

    await fireEvent.press(await aba('Início'));
    expect(await (await bloco()).findByText(/Suas mudanças na Lista/)).toBeOnTheScreen();
    expect(screen.queryByRole('link', { name: 'Obra DE-ANA' })).toBeNull();
    expect(api.para('GET /atividade/todos').at(-1)!.autorizacao).toBe('Bearer C1');
  });

  it('resposta atrasada que chega enquanto a saída ainda limpa o aparelho é descartada, não exibida', async () => {
    let soltar: (r: Resposta) => void = () => {};
    let primeira = true;
    simularFetch(
      inicio({
        'GET /atividade/todos': () => {
          if (!primeira) return pagina([]);
          primeira = false;
          return new Promise<Resposta>((r) => {
            soltar = r;
          });
        },
        'POST /auth/logout': { status: 200, corpo: { mensagem: 'ok' } },
        ...perfilProprio,
      }),
    );
    await abrirLogado();
    await bloco();
    await fireEvent.press(await aba('Perfil'));

    // A limpeza do cofre demora: a sessão já acabou, mas o cache ainda não foi limpo.
    const cofre = jest.mocked(SecureStore.deleteItemAsync);
    const apagar = cofre.getMockImplementation()!;
    const pendentes: (() => void)[] = [];
    cofre.mockImplementation((chave) => new Promise<void>((r) => pendentes.push(() => r(apagar(chave)))));
    try {
      await fireEvent.press(await screen.findByRole('button', { name: 'Sair' }));
      await waitFor(() => expect(pendentes.length).toBeGreaterThan(0));
      const oculto = { includeHiddenElements: true };
      expect(screen.getByText('Carregando atividade', oculto)).toBeTruthy();
      soltar(pagina([entrada('DE-ANA')]));

      // Sem o descarte, a linha da Ana aparece no Início (ainda montado) em poucos milissegundos.
      await expect(
        waitFor(() => expect(screen.getByRole('link', { name: 'Obra DE-ANA', ...oculto })).toBeTruthy(), { timeout: 500 }),
      ).rejects.toThrow();
    } finally {
      cofre.mockImplementation(apagar);
      await act(async () => pendentes.forEach((liberar) => liberar()));
    }
    expect(await screen.findByRole('button', { name: 'Entrar' })).toBeOnTheScreen();
  });
});
