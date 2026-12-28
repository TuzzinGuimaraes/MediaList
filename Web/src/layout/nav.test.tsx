import { act, screen, waitFor, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { AUTORIA, FONTES_DE_DADOS, URL_PORTFOLIO } from '@dominio/autoria';

import { simularLargura } from '../testes/ambiente';
import { abrirApp, abrirLogado } from '../testes/app';

const rotasDaLista = { 'GET /lista': { status: 200, corpo: { lista: [] } }, 'GET /midias/trending': { status: 200, corpo: { midias: [] } } };

describe('nav no topo, do desktop ao tablet', () => {
  it('no desktop, os itens ficam à vista, sem o botão de menu', async () => {
    await abrirLogado('/lista', { rotas: rotasDaLista });

    const nav = screen.getByRole('navigation', { name: 'Principal' });
    expect(within(nav).getByRole('link', { name: 'Explorar' })).toBeInTheDocument();
    expect(within(nav).queryByRole('button', { name: 'Menu' })).not.toBeInTheDocument();
  });

  it('abaixo de 1024px, os itens vão para um menu, que fecha ao navegar', async () => {
    simularLargura(800);
    const { user, historico } = await abrirLogado('/lista', { rotas: rotasDaLista });

    const nav = screen.getByRole('navigation', { name: 'Principal' });
    expect(within(nav).queryByRole('link', { name: 'Explorar' })).not.toBeInTheDocument();

    const menu = within(nav).getByRole('button', { name: 'Menu' });
    await user.click(menu);
    expect(menu).toHaveAttribute('aria-expanded', 'true');
    expect(within(nav).getByRole('link', { name: 'Minha Lista' })).toHaveAttribute('aria-current', 'page');

    await user.click(within(nav).getByRole('link', { name: 'Notícias' }));

    await waitFor(() => expect(historico.location.pathname).toBe('/noticias'));
    expect(within(nav).queryByRole('link', { name: 'Explorar' })).not.toBeInTheDocument();
  });

  it('a nav acompanha a janela redimensionada', async () => {
    await abrirLogado('/lista', { rotas: rotasDaLista });

    act(() => simularLargura(900));

    expect(within(screen.getByRole('navigation', { name: 'Principal' })).getByRole('button', { name: 'Menu' })).toBeInTheDocument();
  });
});


describe('pílula do catálogo (Recorte) na nav', () => {
  it('some na Minha Lista, onde manda o Tipo da coluna, e volta nas outras rotas', async () => {
    const { user, historico } = await abrirLogado('/lista', {
      rotas: { ...rotasDaLista, 'GET /noticias': { status: 200, corpo: { itens: [], total: 0, pagina: 1, por_pagina: 10 } } },
    });

    await screen.findByRole('heading', { level: 1, name: 'Minha Lista' });
    expect(screen.queryByRole('group', { name: 'Catálogo' })).not.toBeInTheDocument();

    await user.click(within(screen.getByRole('navigation', { name: 'Principal' })).getByRole('link', { name: 'Notícias' }));

    await waitFor(() => expect(historico.location.pathname).toBe('/noticias'));
    expect(await screen.findByRole('group', { name: 'Catálogo' })).toBeInTheDocument();
  });
});


describe('busca da nav', () => {
  it('o X aparece só com texto, limpa o campo, devolve o foco e não navega', async () => {
    const { user, historico } = await abrirLogado('/lista', { rotas: rotasDaLista });

    await user.click(screen.getByRole('button', { name: 'Buscar' }));
    const campo = screen.getByRole('searchbox', { name: 'Buscar' });
    expect(screen.queryByRole('button', { name: 'Limpar busca' })).not.toBeInTheDocument();

    await user.type(campo, 'frieren');
    await user.click(screen.getByRole('button', { name: 'Limpar busca' }));

    expect(campo).toHaveValue('');
    expect(campo).toHaveFocus();
    expect(screen.queryByRole('button', { name: 'Limpar busca' })).not.toBeInTheDocument();
    expect(historico.location.pathname).toBe('/lista');
  });
});

describe('rodapé e link do portfólio', () => {
  it('na casca autenticada, exibe sobre, fontes dos dados, link do portfólio e atribuição TMDB', async () => {
    await abrirLogado('/lista', { rotas: rotasDaLista });

    const rodape = await screen.findByRole('contentinfo');
    expect(within(rodape).getByText(AUTORIA.sobreProjeto)).toBeInTheDocument();
    expect(within(rodape).getByText(AUTORIA.convite)).toBeInTheDocument();
    expect(within(rodape).getByText(AUTORIA.descricao)).toBeInTheDocument();
    for (const fonte of FONTES_DE_DADOS) {
      const linkFonte = within(rodape).getByRole('link', { name: fonte.nome });
      expect(linkFonte).toHaveAttribute('href', fonte.url);
      expect(linkFonte).toHaveAttribute('target', '_blank');
      expect(linkFonte).toHaveAttribute('rel', 'noopener noreferrer');
    }
    const link = within(rodape).getByRole('link', { name: AUTORIA.cta });
    expect(link).toHaveAttribute('href', URL_PORTFOLIO);
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
    expect(within(rodape).getByText(/This website uses TMDB/)).toBeInTheDocument();
  });

  it('na tela de acesso sem sessão, exibe o cartão compacto com link para o portfólio', async () => {
    abrirApp('/entrar');

    const sobre = await screen.findByRole('complementary', { name: 'Sobre o autor' });
    expect(within(sobre).getByText(AUTORIA.convite)).toBeInTheDocument();
    const link = within(sobre).getByRole('link', { name: AUTORIA.cta });
    expect(link).toHaveAttribute('href', URL_PORTFOLIO);
    expect(link).toHaveAttribute('target', '_blank');
    expect(link).toHaveAttribute('rel', 'noopener noreferrer');
  });
});
