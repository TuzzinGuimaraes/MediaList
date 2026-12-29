import { autorDaEntrada, fraseDaAtividade, quandoRegistrou } from './historico';
import type { EntradaHistorico } from './tipos';

function entrada(extra: Partial<EntradaHistorico>): EntradaHistorico {
  return {
    id_atividade: 'A1',
    tipo: 'adicao',
    status_consumo: 'assistindo',
    progresso_de: null,
    progresso_para: 0,
    oculta: false,
    registrado_em: '2026-12-01T14:05:00',
    atualizado_em: '2026-12-01T14:05:00',
    id_lista: 'L1',
    id_midia: 'M1',
    tipo_midia: 'anime',
    titulo: 'Frieren',
    poster_url: null,
    ...extra,
  };
}

describe('fraseDaAtividade', () => {
  it.each<[Partial<EntradaHistorico>, string]>([
    [{}, 'Adicionou como Em progresso'],
    [{ progresso_para: 3 }, 'Adicionou como Em progresso, no episódio 3'],
    [{ tipo_midia: 'jogo', status_consumo: 'zerado', progresso_para: null }, 'Adicionou como Concluído'],
    [{ tipo: 'avanco', progresso_de: 3, progresso_para: 6 }, 'Avançou do episódio 3 ao 6'],
    [{ tipo: 'avanco', tipo_midia: 'manga', status_consumo: 'lendo', progresso_de: 0, progresso_para: 1 }, 'Avançou do capítulo 0 ao 1'],
    [{ tipo: 'avanco', tipo_midia: 'serie', status_consumo: 'assistindo', progresso_de: 2, progresso_para: 5 }, 'Avançou do episódio 2 ao 5'],
    [{ tipo_midia: 'livro', status_consumo: 'lendo', progresso_para: 42 }, 'Adicionou como Em progresso, na página 42'],
    [{ tipo: 'avanco', tipo_midia: 'livro', status_consumo: 'lendo', progresso_de: 10, progresso_para: 42 }, 'Avançou da página 10 à 42'],
    [{ tipo_midia: 'filme', status_consumo: 'assistido', progresso_para: null }, 'Adicionou como Concluído'],
    [{ tipo: 'conclusao', status_consumo: 'completo', progresso_de: 11, progresso_para: 12 }, 'Concluiu'],
    [{ tipo: 'estado', status_consumo: 'pausado', progresso_para: null }, 'Mudou para Pausado'],
    [
      { tipo: 'horas', tipo_midia: 'jogo', status_consumo: 'jogando', progresso_de: 40, progresso_para: 43, titulo: 'Hades' },
      'Steam registrou +3 h desde a última sincronização',
    ],
  ])('%j', (extra, frase) => {
    expect(fraseDaAtividade(entrada(extra))).toBe(frase);
  });
});

describe('quandoRegistrou', () => {
  it('dia e hora no relógio do aparelho', () => {
    expect(quandoRegistrou('2026-12-01T14:05:00')).toBe('01/12/2026 às 14:05');
  });
});


describe('autorDaEntrada', () => {
  it('"Você" na própria, mesmo sem identidade; o nome de exibição na de outra pessoa', () => {
    expect(autorDaEntrada({ proprio: true, autor: null })).toBe('Você');
    expect(autorDaEntrada({ proprio: false, autor: { arroba: 'ana', nome_exibicao: 'Ana' } })).toBe('Ana');
  });
});
