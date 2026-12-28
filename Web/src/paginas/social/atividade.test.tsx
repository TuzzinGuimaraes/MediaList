// Atividade autorizada no web (spec perfil-social, ticket 05): o bloco do Início, Todos/Só eu e a atividade
// do Perfil de visitante, nos componentes reais e com o fetch simulado.
import { screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import type { Esquemas, UsuarioDaSessao } from '../../api/tipos';
import { abrirLogado, navPrincipal, preencherLogin } from '../../testes/app';
import { erro, type Requisicao, type Resposta, type Rotas } from '../../testes/fetchSimulado';
import { item, midia, rotasDoInicio } from '../inicio/dadosDeTeste';

type Entrada = Esquemas['EntradaAtividade'];

const bruno = { arroba: 'bruno', nome_exibicao: 'Bruno Lima' };

function entrada(id: string, extra: Partial<Entrada> = {}): Entrada {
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

const pagina = (itens: Entrada[], proximo: string | null = null): Resposta => ({ status: 200, corpo: { itens, proximo } });
const ligado: Rotas = { 'GET /ping': { status: 200, corpo: { status: 'ok', social_ativo: true } } };
const frieren = midia('ANI-1', 'Sousou no Frieren');

const blocoDoInicio = () => screen.findByRole('region', { name: 'Atividade' });

describe('Atividade no Início', () => {
  it('abaixo de Continuar, até 5 linhas com autor, verbo com a unidade, título, Tipo e hora', async () => {
    await abrirLogado('/', {
      rotas: {
        ...rotasDoInicio({ emAlta: [frieren], lista: [item(frieren, { progresso_atual: 2 })] }),
        ...ligado,
        'GET /atividade/todos': pagina([
          entrada('A1'),
          entrada('A2', { autor: null, proprio: true, so_voce: true, tipo: 'estado', status_consumo: 'pausado' }),
          ...['A3', 'A4', 'A5', 'A6', 'A7'].map((id) => entrada(id)),
        ]),
      },
    });

    const bloco = await blocoDoInicio();
    const regioes = screen.getAllByRole('region').map((r) => r.getAttribute('aria-label'));
    expect(regioes.indexOf('Atividade')).toBe(regioes.indexOf('Continuar') + 1);
    const linhas = await within(bloco).findAllByRole('listitem');
    expect(linhas).toHaveLength(5);
    expect(within(linhas[0]!).getByRole('link', { name: 'Bruno Lima' })).toHaveAttribute('href', '/u/bruno');
    expect(within(linhas[0]!).getByText(/Avançou do capítulo 3 ao 6/)).toBeInTheDocument();
    expect(within(linhas[0]!).getByRole('link', { name: 'Obra A1' })).toHaveAttribute('href', '/midia/M-A1');
    expect(within(linhas[0]!).getByText('Mangá')).toBeInTheDocument();
    expect(within(linhas[0]!).getByText('01/12/2026 às 14:05')).toBeInTheDocument();
    expect(within(linhas[1]!).getByText('Você')).toBeInTheDocument();
    expect(within(linhas[1]!).queryByRole('link', { name: 'Você' })).not.toBeInTheDocument();
    expect(within(linhas[1]!).getByText('Só você')).toBeInTheDocument();
    expect(within(bloco).getByRole('link', { name: 'Ver toda a atividade' })).toHaveAttribute(
      'href',
      '/perfil/atividade?escopo=todos',
    );
  });

  it('entrada da Steam diz o delta desde a última sincronização, sem sessão nem conta Steam', async () => {
    await abrirLogado('/', {
      rotas: {
        ...rotasDoInicio({ emAlta: [frieren] }),
        ...ligado,
        'GET /atividade/todos': pagina([
          entrada('S1', { tipo: 'horas', tipo_midia: 'jogo', status_consumo: 'jogando', progresso_de: 40, progresso_para: 43, titulo: 'Hades' }),
        ]),
      },
    });

    const [linha] = await within(await blocoDoInicio()).findAllByRole('listitem');
    expect(linha).toHaveTextContent('Bruno Lima · Steam registrou +3 h desde a última sincronização');
    expect(linha!.textContent!.match(/Hades/g)).toHaveLength(1);
    expect(within(linha!).getByRole('link', { name: 'Hades' })).toHaveAttribute('href', '/midia/M-S1');
    expect(linha).not.toHaveTextContent(/sessão/i);
  });

  it('vazio diz que a própria atividade e a dos seguidos aparecem ali', async () => {
    await abrirLogado('/', {
      rotas: { ...rotasDoInicio({ emAlta: [frieren] }), ...ligado, 'GET /atividade/todos': pagina([]) },
    });

    expect(await within(await blocoDoInicio()).findByText(/Suas mudanças na Lista e as de quem você segue/)).toBeInTheDocument();
  });

  it('falha fica no bloco, com Tentar de novo; Continuar e o +1 seguem', async () => {
    const quase = midia('ANI-14', 'Quase', { status_anime: 'em_exibicao', numero_episodios: 12, episodios_lancados: 5 });
    let falhar = true;
    const { user, api } = await abrirLogado('/', {
      rotas: {
        ...rotasDoInicio({ emAlta: [frieren], lista: [item(quase, { progresso_atual: 3 })] }),
        ...ligado,
        'GET /atividade/todos': () => (falhar ? erro(500, 'erro_interno', 'Erro interno') : pagina([entrada('A1')])),
        'PUT /lista/L-ANI-14/progresso': { status: 200, corpo: { mensagem: 'ok' } },
      },
    });

    const bloco = await blocoDoInicio();
    expect(await within(bloco).findByRole('alert', {}, { timeout: 3000 })).toHaveTextContent('Não foi possível carregar a atividade.');
    expect(screen.getByRole('region', { name: 'Continuar' })).toBeInTheDocument();
    const faixa = screen.getByRole('region', { name: 'Para assistir agora' });
    await user.click(within(faixa).getByRole('button', { name: '+1 episódio: Quase' }));
    await waitFor(() => expect(api.para('PUT /lista/L-ANI-14/progresso')).toHaveLength(1));

    // O +1 relê a atividade, que falha de novo (com a nova tentativa sozinha dos 5xx).
    const tentar = await within(bloco).findByRole('button', { name: 'Tentar de novo' }, { timeout: 3000 });
    falhar = false;
    await user.click(tentar);
    expect(await within(bloco).findByRole('link', { name: 'Obra A1' })).toBeInTheDocument();
  });

  it('com o social desligado não há bloco nem chamada', async () => {
    const { api } = await abrirLogado('/', { rotas: rotasDoInicio({ emAlta: [frieren], lista: [item(frieren)] }) });

    await screen.findByRole('region', { name: 'Continuar' });
    expect(screen.queryByRole('region', { name: 'Atividade' })).not.toBeInTheDocument();
    expect(api.para('GET /atividade/todos')).toHaveLength(0);
  });
});

describe('Ver toda a atividade', () => {
  it('Todos lista a de todos com Carregar mais; Só eu volta ao histórico próprio', async () => {
    const { user, api } = await abrirLogado('/perfil/atividade?escopo=todos', {
      rotas: {
        'GET /atividade/todos': (req: Requisicao) =>
          req.query.get('cursor') === 'C1' ? pagina([entrada('A21')]) : pagina([entrada('A1')], 'C1'),
        'GET /atividade': { status: 200, corpo: { itens: [], proximo: null } },
      },
    });

    expect(await screen.findByRole('link', { name: 'Todos' })).toHaveAttribute('aria-current', 'page');
    await user.click(await screen.findByRole('button', { name: 'Carregar mais' }));
    expect(await screen.findByRole('link', { name: 'Obra A21' })).toBeInTheDocument();
    expect(api.para('GET /atividade/todos').map((c) => c.query.get('cursor'))).toEqual([null, 'C1']);

    await user.click(screen.getByRole('link', { name: 'Só eu' }));
    expect(await screen.findByText(/Nenhuma atividade ainda. Suas próximas mudanças/)).toBeInTheDocument();
    expect(api.para('GET /atividade')[0]!.query.get('escopo')).toBe('eu');
  });
});

const perfilVisitado = (extra: Partial<Esquemas['RespostaPerfilVisitado']> = {}): Resposta => ({
  status: 200,
  corpo: {
    perfil: { ...bruno, visibilidade: 'privado', proprio: false, relacao: 'seguindo' },
    lista: [],
    ...extra,
  },
});

describe('Atividade no Perfil de visitante', () => {
  it('depois da Lista, paginada', async () => {
    const { user } = await abrirLogado('/u/bruno', {
      rotas: {
        'GET /social/perfis/bruno': perfilVisitado(),
        'GET /social/perfis/bruno/atividade': (req: Requisicao) =>
          req.query.get('cursor') === 'C1' ? pagina([entrada('A21')]) : pagina([entrada('A1')], 'C1'),
      },
    });

    await screen.findByRole('link', { name: 'Obra A1' });
    expect(
      within(document.getElementById('conteudo')!).getAllByRole('heading', { level: 2 }).map((h) => h.textContent),
    ).toEqual(['Lista', 'Atividade']);
    await user.click(screen.getByRole('button', { name: 'Carregar mais' }));
    expect(await screen.findByRole('link', { name: 'Obra A21' })).toBeInTheDocument();
  });

  it('privado sem acesso não pede nem mostra atividade', async () => {
    const { api } = await abrirLogado('/u/bruno', {
      rotas: {
        'GET /social/perfis/bruno': perfilVisitado({
          perfil: { ...bruno, visibilidade: 'privado', proprio: false, relacao: 'nenhuma' },
          lista: null,
        }),
      },
    });

    await screen.findByRole('heading', { name: 'Perfil privado' });
    expect(screen.queryByRole('heading', { name: 'Atividade' })).not.toBeInTheDocument();
    expect(api.para('GET /social/perfis/bruno/atividade')).toHaveLength(0);
  });

  it('cada visita relê o perfil e a atividade, sem mostrar o que estava guardado', async () => {
    let itens = [entrada('A1')];
    const { historico } = await abrirLogado('/u/bruno', {
      rotas: {
        'GET /social/perfis/bruno': perfilVisitado(),
        'GET /social/perfis/bruno/atividade': () => pagina(itens),
      },
    });
    await screen.findByRole('link', { name: 'Obra A1' });

    itens = [];
    historico.push('/perfil/atividade?escopo=todos');
    await screen.findByRole('link', { name: 'Todos' });
    historico.push('/u/bruno');

    expect(await screen.findByText('Nenhuma atividade para mostrar.')).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Obra A1' })).not.toBeInTheDocument();
  });
});

describe('Atividade e a sessão', () => {
  it('resposta que chega depois de sair é descartada; a próxima conta não vê nada da anterior', async () => {
    const carla: UsuarioDaSessao = {
      id: 'USR-carla',
      nome: 'Carla',
      email: 'carla@exemplo.com',
      permissoes: { nivel_acesso: 'usuario' },
    };
    let soltar: (r: Resposta) => void = () => {};
    let primeira = true;
    const { user, api } = await abrirLogado('/', {
      rotas: {
        ...rotasDoInicio({ emAlta: [frieren] }),
        ...ligado,
        'GET /atividade/todos': () => {
          if (!primeira) return pagina([]);
          primeira = false;
          return new Promise<Resposta>((r) => {
            soltar = r;
          });
        },
      },
    });
    await blocoDoInicio();

    await user.click(screen.getByRole('button', { name: 'Conta' }));
    await user.click(screen.getByRole('menuitem', { name: 'Sair' }));
    await screen.findByRole('heading', { name: 'Entrar' });
    api.rotas['POST /auth/login'] = {
      status: 200,
      corpo: { access_token: 'C1', refresh_token: null, usuario: carla, deve_trocar_senha: false },
    };
    await preencherLogin(user, carla.email, 'segredo1');
    await navPrincipal();
    soltar(pagina([entrada('DE-ANA')]));

    expect(await within(await blocoDoInicio()).findByText(/Suas mudanças na Lista/)).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Obra DE-ANA' })).not.toBeInTheDocument();
    expect(api.para('GET /atividade/todos').at(-1)!.autorizacao).toBe('Bearer C1');
  });
});
