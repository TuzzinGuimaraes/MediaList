import { normalizarArroba, resumoDoItemVisivel, validarArroba, validarIdentidade } from './social';

describe('identidade social', () => {
  it('normaliza o @ como o servidor', () => {
    expect(normalizarArroba('  @Ana_Souza ')).toBe('ana_souza');
  });

  it.each([['ab'], ['ana-souza'], ['a'.repeat(21)], ['ana souza']])('recusa o @ %s', (arroba) => {
    expect(validarArroba(arroba)).toBe('Use de 3 a 20 letras minúsculas, números ou _.');
  });

  it('aceita @ válido e exige nome', () => {
    expect(validarArroba('@Ana_1')).toBeNull();
    expect(validarIdentidade({ nome: '  ', arroba: 'ana_1', visibilidade: 'publico' })).toBe('Informe o nome de exibição.');
  });
});

describe('item do visitante', () => {
  it('mostra estado e progresso pelo Tipo', () => {
    expect(resumoDoItemVisivel({ tipo: 'anime', total: 12, status_consumo: 'assistindo', progresso_atual: 3 })).toBe(
      'Em progresso · 3 de 12',
    );
    expect(resumoDoItemVisivel({ tipo: 'jogo', total: null, status_consumo: 'jogando', progresso_atual: 40 })).toBe(
      'Em progresso · 40 h',
    );
    expect(resumoDoItemVisivel({ tipo: 'jogo', total: null, status_consumo: 'na_fila', progresso_atual: 0 })).toBe(
      'Planejado',
    );
  });
});
