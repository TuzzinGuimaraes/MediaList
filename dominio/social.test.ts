import {
  acaoDoPerfil,
  textoDaPublicacao,
  normalizarArroba,
  prefixoDaBusca,
  resumoDoIndicador,
  resumoDoItemVisivel,
  validarArroba,
  validarIdentidade,
} from './social';

describe('identidade social', () => {
  it('normaliza o @ como o servidor', () => {
    expect(normalizarArroba('  @Ana_Souza ')).toBe('ana_souza');
  });

  it.each([['ab'], ['ana-souza'], ['a'.repeat(21)], ['ana souza']])('recusa o @ %s', (arroba) => {
    expect(validarArroba(arroba)).toBe('Use de 3 a 20 letras minúsculas, números ou _.');
  });

  it('a busca aceita o começo do @, normalizado, e recusa o que está fora do alfabeto', () => {
    expect(prefixoDaBusca(' @Br ')).toBe('br');
    expect(prefixoDaBusca('_')).toBe('_');
    for (const invalido of ['', '@', 'pg-', '%', 'a b', 'x'.repeat(21)]) expect(prefixoDaBusca(invalido)).toBeNull();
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


describe('indicador das Notificações', () => {
  it('separa não lidas de pedidos, sem somar os conceitos no texto', () => {
    expect(resumoDoIndicador(0, 0)).toBe('');
    expect(resumoDoIndicador(1, 0)).toBe('1 não lida');
    expect(resumoDoIndicador(0, 1)).toBe('1 pedido');
    expect(resumoDoIndicador(2, 3)).toBe('2 não lidas, 3 pedidos');
  });
});

describe('ação do Perfil de visitante', () => {
  it('segue o público, solicita o privado e mostra o estado real', () => {
    expect(acaoDoPerfil('nenhuma', 'publico')).toBe('Seguir');
    expect(acaoDoPerfil('nenhuma', 'privado')).toBe('Solicitar');
    expect(acaoDoPerfil('solicitado', 'privado')).toBe('Solicitado');
    expect(acaoDoPerfil('seguindo', 'privado')).toBe('Seguindo');
  });
});

describe('publicar o perfil', () => {
  it('diz quantos pedidos viram seguidores a partir de agora', () => {
    expect(textoDaPublicacao(0)).toContain('Não há pedidos pendentes.');
    expect(textoDaPublicacao(1)).toContain('1 pedido pendente vira seguidor a partir de agora.');
    expect(textoDaPublicacao(3)).toContain('3 pedidos pendentes viram seguidores a partir de agora.');
    expect(textoDaPublicacao(3)).toContain('Nada do que você registrou enquanto o perfil era privado fica público.');
  });
});
