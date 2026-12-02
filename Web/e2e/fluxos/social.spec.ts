// Perfil social (spec perfil-social, ticket 07): o roteiro Ana/Bruno nas telas reais, conferindo também
// as respostas HTTP, e o que anônimo, terceiro (Carla) e bloqueado (Edu) recebem. Contas novas a cada
// execução; o seed-dev entra com o Catálogo (Cowboy Bebop) e o admin (que publica a Notícia não lida).
import { type APIRequestContext, type Browser, expect, type Page, test } from '@playwright/test';

import { entrar, esperarLogado, novaConta } from './apoio';

const MIDIA = 'Cowboy Bebop';
const ADMIN = { email: 'admin@medialist.dev', senha: 'admin123' };

type Pessoa = { arroba: string; email: string; senha: string; token: string; nome: string };

function arrobaNovo(prefixo: string): string {
  return `${prefixo}_${Date.now().toString(36)}${Math.random().toString(36).slice(2, 5)}`.slice(0, 20);
}

async function login(request: APIRequestContext, email: string, senha: string): Promise<string> {
  const resposta = await request.post('/api/auth/login', { data: { email, senha } });
  expect(resposta.status(), await resposta.text()).toBe(200);
  return (await resposta.json()).access_token;
}

/** Cadastro com identidade social, pela API (como o cadastro novo do app). */
async function pessoa(request: APIRequestContext, prefixo: string, visibilidade: 'publico' | 'privado'): Promise<Pessoa> {
  const conta = novaConta(prefixo);
  const arroba = arrobaNovo(prefixo);
  const nome = `${prefixo[0]!.toUpperCase()}${prefixo.slice(1)} E2E`;
  const resposta = await request.post('/api/auth/registro', {
    data: { nome_completo: conta.nome, email: conta.email, senha: conta.senha, arroba, nome_exibicao: nome, visibilidade },
  });
  expect(resposta.status(), await resposta.text()).toBe(201);
  return { arroba, nome, email: conta.email, senha: conta.senha, token: await login(request, conta.email, conta.senha) };
}

const com = (p: Pessoa) => ({ headers: { Authorization: `Bearer ${p.token}` } });

async function json(request: APIRequestContext, url: string, p: Pessoa | null, status = 200) {
  const resposta = await request.get(url, p ? com(p) : undefined);
  expect(resposta.status(), `${url}: ${await resposta.text()}`).toBe(status);
  return resposta.json();
}

/** A atividade que `leitor` recebe da `autora`: Início (Todos) e Perfil dela, só os títulos e verbos. */
async function atividadeVista(request: APIRequestContext, leitor: Pessoa, autora: Pessoa) {
  const daAutora = (e: { autor: { arroba: string } | null }) => e.autor?.arroba === autora.arroba;
  const inicio = (await json(request, '/api/atividade/todos', leitor)).itens.filter(daAutora);
  const perfil = (await json(request, `/api/social/perfis/${autora.arroba}/atividade`, leitor)).itens;
  const resumo = (e: { tipo: string; titulo: string; progresso_de: number | null; progresso_para: number | null }) =>
    `${e.tipo} ${e.titulo} ${e.progresso_de ?? ''}→${e.progresso_para ?? ''}`;
  return { inicio: inicio.map(resumo), perfil: perfil.map(resumo) };
}

async function abrirComo(browser: Browser, p: Pessoa): Promise<Page> {
  const page = await (await browser.newContext()).newPage();
  await entrar(page, p.email, p.senha);
  await esperarLogado(page);
  return page;
}

async function abrirDetalhe(page: Page, idMidia: string): Promise<void> {
  await page.goto(`/midia/${idMidia}`);
  await expect(page.getByRole('heading', { level: 1, name: MIDIA })).toBeVisible();
}

/** Liga ou desliga o "Privado" do Item no editor do Detalhe e confere o PUT. */
async function alternarPrivado(page: Page, idMidia: string, privado: boolean): Promise<void> {
  await abrirDetalhe(page, idMidia);
  await page.getByRole('button', { name: 'Editar na Lista' }).click();
  const editor = page.getByRole('dialog', { name: MIDIA });
  const chave = editor.getByRole('switch', { name: /Privado/ });
  await expect(chave).toHaveAttribute('aria-checked', String(!privado));
  await chave.click();
  const gravou = page.waitForResponse((r) => r.request().method() === 'PUT' && /\/api\/lista\/[^/]+$/.test(r.url()));
  await editor.getByRole('button', { name: 'Salvar' }).click();
  expect((await gravou).status()).toBe(200);
  await expect(editor).toBeHidden();
}

/** Avança o Progresso pelo editor do Detalhe (o +1 do Detalhe só aparece em anime em exibição). */
async function avancar(page: Page, idMidia: string, episodio: number): Promise<void> {
  await abrirDetalhe(page, idMidia);
  await page.getByRole('button', { name: 'Editar na Lista' }).click();
  const editor = page.getByRole('dialog', { name: MIDIA });
  await editor.getByLabel('Episódios (de 26)').fill(String(episodio));
  const gravou = page.waitForResponse((r) => r.request().method() === 'PUT' && /\/api\/lista\/[^/]+$/.test(r.url()));
  await editor.getByRole('button', { name: 'Salvar' }).click();
  expect((await gravou).status()).toBe(200);
  await expect(editor).toBeHidden();
}

const blocoDaAtividade = (page: Page) => page.getByRole('region', { name: 'Atividade' });

test('Ana/Bruno: pedir, marcar lidas, aceitar, avanço para os dois, privar some só para Bruno, reabrir não republica', async ({
  browser,
  request,
}) => {
  test.setTimeout(120_000);
  const ana = await pessoa(request, 'ana', 'privado');
  const bruno = await pessoa(request, 'bruno', 'publico');
  const carla = await pessoa(request, 'carla', 'publico');
  const edu = await pessoa(request, 'edu', 'publico');

  // A Lista da Ana e uma Notícia não lida para ela (publicada pelo admin do seed).
  const busca = await json(request, `/api/midias?busca=${encodeURIComponent(MIDIA)}`, ana);
  const idMidia: string = busca.itens.find((m: { titulo_romaji: string }) => m.titulo_romaji === MIDIA).id_midia;
  const adicionou = await request.post('/api/lista', {
    ...com(ana),
    data: { id_midia: idMidia, status_consumo: 'assistindo', progresso_atual: 1 },
  });
  expect(adicionou.status(), await adicionou.text()).toBe(201);
  const tokenAdmin = await login(request, ADMIN.email, ADMIN.senha);
  const noticia = await request.post('/api/noticias', {
    headers: { Authorization: `Bearer ${tokenAdmin}` },
    data: { titulo: `Notícia E2E ${ana.arroba}`, conteudo: 'Para a Ana ter um aviso não lido.', categoria: 'geral' },
  });
  expect(noticia.status(), await noticia.text()).toBe(201);
  expect((await request.post(`/api/social/bloqueios/${edu.arroba}`, com(ana))).status()).toBe(200);

  // 1. Bruno solicita pelo Perfil da Ana: sem acesso, só a identidade mínima.
  const pBruno = await abrirComo(browser, bruno);
  await pBruno.goto(`/u/${ana.arroba}`);
  await expect(pBruno.getByRole('heading', { name: 'Perfil privado' })).toBeVisible();
  const pediu = pBruno.waitForResponse((r) => r.url().endsWith(`/perfis/${ana.arroba}/seguir`));
  await pBruno.getByRole('button', { name: 'Solicitar' }).click();
  expect(await (await pediu).json()).toEqual({ relacao: 'solicitado' });
  await expect(pBruno.getByText('Solicitado')).toBeVisible();
  const semAcesso = await json(request, `/api/social/perfis/${ana.arroba}`, bruno);
  expect(semAcesso.lista).toBeNull();
  await json(request, `/api/social/perfis/${ana.arroba}/atividade`, bruno, 403);

  // 2. Ana marca todos os avisos como lidos: o pedido continua no topo do sino, inclusive depois de recarregar.
  const pAna = await abrirComo(browser, ana);
  await pAna.getByRole('button', { name: /^Notificações, 1 não lida, 1 pedido/ }).click();
  const sino = pAna.getByRole('dialog', { name: 'Notificações' });
  await expect(sino.getByRole('listitem', { name: `${bruno.nome}, @${bruno.arroba}` })).toBeVisible();
  const marcou = pAna.waitForResponse((r) => r.request().method() !== 'GET' && /notificac/.test(r.url()));
  await sino.getByRole('button', { name: 'Marcar todas como lidas' }).click();
  expect((await marcou).ok()).toBe(true);
  await pAna.reload();
  await pAna.getByRole('button', { name: 'Notificações, 1 pedido' }).click();
  await expect(sino.getByRole('listitem', { name: `${bruno.nome}, @${bruno.arroba}` })).toBeVisible();
  expect((await json(request, '/api/social/pedidos', ana)).pedidos.map((p: { arroba: string }) => p.arroba)).toEqual([bruno.arroba]);

  // 3. Ana aceita; a adição de antes da aprovação continua fora para o Bruno.
  const aceitou = pAna.waitForResponse((r) => r.url().endsWith(`/pedidos/${bruno.arroba}`));
  await sino.getByRole('button', { name: `Aceitar ${bruno.nome}` }).click();
  expect((await aceitou).status()).toBe(200);
  await expect(sino.getByRole('listitem', { name: `${bruno.nome}, @${bruno.arroba}` })).toBeHidden();
  expect(await atividadeVista(request, bruno, ana)).toEqual({ inicio: [], perfil: [] });

  // 4. Avanço novo: aparece para os dois.
  await avancar(pAna, idMidia, 2);
  const avanco = `avanco ${MIDIA} 1→2`;
  expect(await atividadeVista(request, bruno, ana)).toEqual({ inicio: [avanco], perfil: [avanco] });
  await pBruno.goto('/');
  await expect(blocoDaAtividade(pBruno).getByRole('listitem').filter({ hasText: ana.nome })).toContainText(
    'Avançou do episódio 1 ao 2',
  );
  await pAna.goto('/');
  await expect(blocoDaAtividade(pAna).getByRole('listitem').first()).toContainText('Você · Avançou do episódio 1 ao 2');

  // 5. Ana priva a obra: some para o Bruno (Início, Perfil e o link direto), continua para a Ana.
  await alternarPrivado(pAna, idMidia, true);
  expect(await atividadeVista(request, bruno, ana)).toEqual({ inicio: [], perfil: [] });
  const perfilDoBruno = await json(request, `/api/social/perfis/${ana.arroba}`, bruno);
  expect(perfilDoBruno.lista.map((i: { id_midia: string }) => i.id_midia)).not.toContain(idMidia);
  await pBruno.goto(`/u/${ana.arroba}`);
  await expect(pBruno.getByRole('heading', { name: 'Atividade' })).toBeVisible();
  await expect(pBruno.getByText('Nenhuma atividade para mostrar.')).toBeVisible();
  await expect(pBruno.getByRole('link', { name: new RegExp(MIDIA) })).toHaveCount(0);
  const propria = (await json(request, '/api/atividade?escopo=eu', ana)).itens;
  expect(propria.map((e: { tipo: string }) => e.tipo)).toEqual(['avanco', 'adicao']);
  await pAna.goto('/');
  await expect(blocoDaAtividade(pAna).getByRole('listitem').first()).toContainText('Só você');

  // 6. Reabrir não republica: o avanço antigo não volta; o próximo aparece.
  await alternarPrivado(pAna, idMidia, false);
  expect(await atividadeVista(request, bruno, ana)).toEqual({ inicio: [], perfil: [] });
  await avancar(pAna, idMidia, 3);
  const novo = `avanco ${MIDIA} 2→3`;
  expect(await atividadeVista(request, bruno, ana)).toEqual({ inicio: [novo], perfil: [novo] });

  // Anônimo: o link exige login, e a API não responde nada do perfil.
  const pAnonimo = await (await browser.newContext()).newPage();
  await pAnonimo.goto(`/u/${ana.arroba}`);
  await expect(pAnonimo).toHaveURL(/\/entrar/);
  const anonimo = await request.get(`/api/social/perfis/${ana.arroba}`);
  expect(anonimo.status()).toBe(401);
  expect(await anonimo.text()).not.toContain(MIDIA);
  expect((await request.get('/api/atividade/todos')).status()).toBe(401);

  // Terceiro sem vínculo: só a identidade mínima, sem Lista nem atividade.
  const daCarla = await json(request, `/api/social/perfis/${ana.arroba}`, carla);
  expect(daCarla.lista).toBeNull();
  expect(JSON.stringify(daCarla)).not.toContain(MIDIA);
  await json(request, `/api/social/perfis/${ana.arroba}/atividade`, carla, 403);
  expect(await atividadeVista(request, carla, bruno)).toEqual({ inicio: [], perfil: [] });
  const pCarla = await abrirComo(browser, carla);
  await pCarla.goto(`/u/${ana.arroba}`);
  await expect(pCarla.getByRole('heading', { name: 'Perfil privado' })).toBeVisible();
  await expect(pCarla.getByRole('link', { name: new RegExp(MIDIA) })).toHaveCount(0);

  // Bloqueado: como se o @ não existisse, na busca, no perfil e na atividade.
  await json(request, `/api/social/perfis/${ana.arroba}`, edu, 404);
  await json(request, `/api/social/perfis/${ana.arroba}/atividade`, edu, 404);
  expect((await json(request, `/api/social/usuarios?busca=${ana.arroba}`, edu)).usuarios).toEqual([]);
  const pEdu = await abrirComo(browser, edu);
  await pEdu.goto(`/u/${ana.arroba}`);
  await expect(pEdu.getByRole('heading', { name: 'Perfil não encontrado' })).toBeVisible();
});
