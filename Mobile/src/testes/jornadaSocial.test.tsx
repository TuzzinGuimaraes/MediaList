// Roteiro Ana/Bruno no app (spec perfil-social, ticket 07), nas telas reais e contra o backend de verdade:
// o `fetch` dos testes vira um repasse para MOBILE_API_REAL (ex.: http://localhost:5461/api, um stack local
// com SOCIAL_ATIVO e o seed-dev), guardando cada resposta para conferir o JSON, não só a tela. Sem a
// variável (o CI do Mobile não sobe stack), pula. Contas novas a cada execução.
import http from 'node:http';

import { router } from 'expo-router';
import { act, fireEvent, renderRouter, screen, waitFor } from 'expo-router/testing-library';

import { APP, aba, preencherLogin } from './sessao';

const API_REAL = process.env.MOBILE_API_REAL?.replace(/\/+$/, '');
const fetchSimulado = global.fetch;

/** `fetch` mínimo sobre `node:http`: o ambiente do Jest não tem rede. */
function fetchReal(url: string, init: RequestInit = {}): Promise<Response> {
  return new Promise((resolve, reject) => {
    const cabecalhos = Object.fromEntries(new Headers(init.headers).entries());
    const req = http.request(url, { method: init.method ?? 'GET', headers: cabecalhos }, (res) => {
      const partes: Buffer[] = [];
      res.on('data', (p: Buffer) => partes.push(p));
      res.on('end', () =>
        resolve(new Response(partes.length ? Buffer.concat(partes).toString('utf8') : null, {
          status: res.statusCode ?? 0,
          headers: { 'Content-Type': String(res.headers['content-type'] ?? 'application/json') },
        })),
      );
    });
    req.on('error', reject);
    if (init.body) req.write(String(init.body));
    req.end();
  });
}
const MIDIA = 'Cowboy Bebop';
/** O backend local responde em centenas de ms, não no tique do fetch simulado. */
const ESPERA = { timeout: 10_000 };

type Registro = { metodo: string; caminho: string; status: number; corpo: any };
type Pessoa = { arroba: string; nome: string; email: string; senha: string; token: string };

let respostas: Registro[] = [];

async function api(metodo: string, caminho: string, token?: string, corpo?: unknown) {
  const resposta = await fetchReal(`${API_REAL}${caminho}`, {
    method: metodo,
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: corpo === undefined ? undefined : JSON.stringify(corpo),
  });
  const texto = await resposta.text();
  return { status: resposta.status, corpo: texto ? JSON.parse(texto) : null };
}

async function pessoa(prefixo: string, visibilidade: 'publico' | 'privado'): Promise<Pessoa> {
  const sufixo = `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`;
  const p = {
    arroba: `${prefixo}_${sufixo}`.slice(0, 20),
    nome: `${prefixo} app`,
    email: `mob-${prefixo}-${sufixo}@exemplo.com`,
    senha: 'senha-mob-123',
  };
  const registro = await api('POST', '/auth/registro', undefined, {
    nome_completo: p.nome, email: p.email, senha: p.senha, arroba: p.arroba, nome_exibicao: p.nome, visibilidade,
  });
  expect(registro.status).toBe(201);
  const login = await api('POST', '/auth/login', undefined, { email: p.email, senha: p.senha });
  expect(login.status).toBe(200);
  return { ...p, token: login.corpo.access_token };
}

/** As respostas que o app recebeu para `rota` ("GET /atividade/todos"), da mais recente à mais antiga. */
const recebidas = (rota: string) => respostas.filter((r) => `${r.metodo} ${r.caminho.split('?')[0]}` === rota).reverse();

const ir = (url: string) => act(() => router.push(url as never));

async function trocarDeConta(p: Pessoa) {
  await ir('/perfil');
  await fireEvent.press(await screen.findByRole('button', { name: 'Sair' }, ESPERA));
  await preencherLogin(p.email, p.senha);
  await aba('Início');
}


(API_REAL ? describe : describe.skip)('roteiro Ana/Bruno contra o backend local', () => {
  jest.setTimeout(90_000);

  beforeEach(() => {
    respostas = [];
    global.fetch = (async (url: string, init: RequestInit = {}) => {
      const caminho = String(url).replace(/^https?:\/\/[^/]+\/api/, '');
      const resposta = await fetchReal(`${API_REAL}${caminho}`, init);
      const texto = await resposta.clone().text();
      respostas.push({
        metodo: (init.method ?? 'GET').toUpperCase(), caminho, status: resposta.status,
        corpo: texto ? JSON.parse(texto) : null,
      });
      return resposta;
    }) as typeof fetch;
  });

  afterEach(() => {
    global.fetch = fetchSimulado;
  });

  it('pedir, marcar lidas, aceitar, avanço para os dois, privar some só para o Bruno', async () => {
    const ana = await pessoa('ana', 'privado');
    const bruno = await pessoa('bruno', 'publico');
    const busca = await api('GET', `/midias?busca=${encodeURIComponent(MIDIA)}`, ana.token);
    const idMidia = busca.corpo.itens.find((m: { titulo_romaji: string }) => m.titulo_romaji === MIDIA).id_midia;
    const item = await api('POST', '/lista', ana.token, { id_midia: idMidia, status_consumo: 'assistindo', progresso_atual: 1 });
    expect(item.status).toBe(201);
    const admin = await api('POST', '/auth/login', undefined, { email: 'admin@medialist.dev', senha: 'admin123' });
    expect((await api('POST', '/noticias', admin.corpo.access_token, { titulo: `Aviso ${ana.arroba}` })).status).toBe(201);

    // 1. Bruno solicita pelo Perfil da Ana.
    await renderRouter(APP, { initialUrl: '/' });
    await preencherLogin(bruno.email, bruno.senha);
    await aba('Início');
    await ir(`/u/${ana.arroba}`);
    expect(await screen.findByText('Perfil privado', {}, ESPERA)).toBeOnTheScreen();
    await fireEvent.press(screen.getByRole('button', { name: 'Solicitar' }));
    expect(await screen.findByText('Solicitado', {}, ESPERA)).toBeOnTheScreen();
    expect(recebidas(`POST /social/perfis/${ana.arroba}/seguir`)[0]).toMatchObject({ status: 200, corpo: { relacao: 'solicitado' } });
    expect(recebidas(`GET /social/perfis/${ana.arroba}`)[0]!.corpo.lista).toBeNull();

    // 2. Ana marca todos os avisos como lidos em Notícias → Notificações: o pedido continua.
    await trocarDeConta(ana);
    await ir('/noticias?aba=notificacoes');
    const linhaDoPedido = `${bruno.nome}, @${bruno.arroba}`;
    expect(await screen.findByLabelText(linhaDoPedido, {}, ESPERA)).toBeOnTheScreen();
    await fireEvent.press(await screen.findByRole('button', { name: 'Marcar todas como lidas' }, ESPERA));
    await waitFor(() => expect(recebidas('PUT /notificacoes/marcar-todas-lidas')[0]?.status).toBe(200), ESPERA);
    expect(screen.getByLabelText(linhaDoPedido)).toBeOnTheScreen();
    expect((await api('GET', '/social/pedidos', ana.token)).corpo.pedidos).toHaveLength(1);

    // 3. Aceita.
    await fireEvent.press(screen.getByRole('button', { name: `Aceitar ${bruno.nome}` }));
    await waitFor(() => expect(screen.queryByLabelText(linhaDoPedido)).not.toBeOnTheScreen(), ESPERA);
    expect(recebidas(`POST /social/pedidos/${bruno.arroba}`)[0]!.status).toBe(200);

    // 4. Avanço novo (gravado pela API da Lista): aparece para os dois; a adição de antes da aprovação, não.
    expect((await api('PUT', `/lista/${item.corpo.id_lista}/progresso`, ana.token, { progresso_atual: 2 })).status).toBe(200);
    await ir('/atividade?escopo=todos');
    expect(await screen.findByText('· Avançou do episódio 1 ao 2', {}, ESPERA)).toBeOnTheScreen();
    await trocarDeConta(bruno);
    await ir('/atividade?escopo=todos');
    expect(await screen.findByText('· Avançou do episódio 1 ao 2', {}, ESPERA)).toBeOnTheScreen();
    const doBruno = recebidas('GET /atividade/todos')[0]!.corpo.itens.filter((e: any) => e.autor?.arroba === ana.arroba);
    expect(doBruno.map((e: any) => `${e.tipo} ${e.progresso_de}→${e.progresso_para}`)).toEqual(['avanco 1→2']);

    // 5. Ana priva a obra: some para o Bruno, no Perfil dela e no Todos.
    expect((await api('PUT', `/lista/${item.corpo.id_lista}`, ana.token, { privado: true })).status).toBe(200);
    await ir(`/u/${ana.arroba}`);
    expect(await screen.findByText('Nenhuma atividade para mostrar.', {}, ESPERA)).toBeOnTheScreen();
    expect(recebidas(`GET /social/perfis/${ana.arroba}/atividade`)[0]!.corpo.itens).toEqual([]);
    expect(recebidas(`GET /social/perfis/${ana.arroba}`)[0]!.corpo.lista.map((i: any) => i.id_midia)).not.toContain(idMidia);
    await ir('/atividade?escopo=todos');
    await waitFor(() =>
      expect(recebidas('GET /atividade/todos')[0]!.corpo.itens.some((e: any) => e.autor?.arroba === ana.arroba)).toBe(false),
    ESPERA);
    await waitFor(() => expect(screen.queryByText('· Avançou do episódio 1 ao 2')).not.toBeOnTheScreen(), ESPERA);
    // ... e continua para a Ana, como só dela.
    const propria = await api('GET', '/atividade/todos', ana.token);
    expect(propria.corpo.itens[0]).toMatchObject({ proprio: true, so_voce: true, tipo: 'avanco' });
  });
});
