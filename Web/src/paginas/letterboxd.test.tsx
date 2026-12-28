import { screen, within } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { abrirLogado } from '../testes/app';

const perfilBase = {
  id_usuario: 'USR-1',
  nome_completo: 'Ana',
  email: 'ana@teste.com',
  foto_perfil: null,
  biografia: null,
  data_cadastro: '2026-01-01T00:00:00Z',
  total_midias: 0,
  total_animes: 0,
  total_mangas: 0,
  total_jogos: 0,
  total_filmes: 0,
  nota_media_usuario: null,
  total_favoritos: 0,
  nivel_acesso: 'usuario',
};

describe('Integração Letterboxd no Web', () => {
  it('envia arquivo .zip, mostra prévia com pendentes e confirma importação', async () => {
    const { user, api } = await abrirLogado('/perfil', {
      rotas: {
        'GET /usuario/perfil': { status: 200, corpo: { perfil: perfilBase } },
        'GET /usuario/estatisticas': {
          status: 200,
          corpo: { estatisticas: [], resumo: { total_midias: 0, concluidos: 0, em_andamento: 0, favoritos: 0 } },
        },
        'GET /usuario/conquistas/destaques': {
          status: 200,
          corpo: { destaques: [], automaticos: true, total: { conquistas: 0, jogos: 0 } },
        },
        'GET /lista': { status: 200, corpo: { lista: [] } },
        'GET /integracoes': {
          status: 200,
          corpo: {
            integracoes: [
              {
                plataforma: 'letterboxd',
                rotulo: 'Letterboxd',
                disponivel: true,
                conectada: false,
                identificador: null,
                nome_exibicao: null,
                ultima_sincronizacao: null,
                ultimo_resultado: null,
              },
            ],
          },
        },
        'POST /integracoes/letterboxd/arquivo': {
          status: 200,
          corpo: {
            id_previa: 'PREV-LB-1',
            expira_em: '2026-12-15T20:00:00Z',
            novos: 4,
            atualizados: 1,
            pendentes: 2,
            nao_encontrados: [
              { titulo: 'Chernobyl (2019)', link: 'https://boxd.it/abc1', origem_id: 'boxd:abc1', tipo: 'filme' },
            ],
            total_nao_encontrados: 1,
          },
        },
        'POST /integracoes/previas/PREV-LB-1/confirmar': {
          status: 200,
          corpo: {
            novos: 4,
            atualizados: 1,
            nao_encontrados: [
              { titulo: 'Chernobyl (2019)', link: 'https://boxd.it/abc1', origem_id: 'boxd:abc1', tipo: 'filme' },
            ],
            total_nao_encontrados: 1,
          },
        },
      },
    });

    const card = await screen.findByRole('listitem', { name: 'Letterboxd' });
    expect(within(card).queryByRole('button', { name: 'Conectar' })).not.toBeInTheDocument();

    const input = within(card).getByLabelText('Arquivo .zip exportado do Letterboxd');
    const arquivo = new File(['zip-bytes'], 'letterboxd-export.zip', { type: 'application/zip' });
    await user.upload(input, arquivo);
    await user.click(within(card).getByRole('button', { name: 'Enviar arquivo .zip' }));

    const previa = await within(card).findByRole('group', { name: 'Prévia da importação' });
    expect(within(previa).getByText(/4 novos · 1 atualizado · 1 não encontrado/)).toBeInTheDocument();
    expect(within(previa).getByText(/2 filmes ficaram pendentes/)).toBeInTheDocument();

    await user.click(within(previa).getByRole('button', { name: 'Confirmar' }));

    expect(await within(card).findByText(/Importado: 4 novos · 1 atualizado · 1 não encontrado/)).toBeInTheDocument();
    expect(api.para('POST /integracoes/letterboxd/arquivo')).toHaveLength(1);
    expect(api.para('POST /integracoes/previas/PREV-LB-1/confirmar')).toHaveLength(1);
  });
});
