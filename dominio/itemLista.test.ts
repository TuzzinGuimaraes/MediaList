import {
  ajustarFormulario,
  aplicarProgresso,
  estadosDaLista,
  formularioDoItem,
  iniciarEdicao,
  itensDoEstado,
  modoDoProgresso,
  mudancaDeStatus,
  mudarEdicao,
  passoDeProgresso,
  proporcaoDoFio,
  rotuloInicial,
  temCampoDeProgresso,
  temHoras,
  temProgresso,
  totalDoItem,
  validarItem,
} from './itemLista';

const anime = { tipo: 'anime' as const, numero_episodios: 28, numero_capitulos: null };
const manga = { tipo: 'manga' as const, numero_episodios: null, numero_capitulos: 95 };
const jogo = { tipo: 'jogo' as const, numero_episodios: null, numero_capitulos: null };

describe('Progresso', () => {
  it('modos de progresso distinguem unidades, horas e ausência de campo', () => {
    expect(modoDoProgresso('anime')).toBe('unidades');
    expect(modoDoProgresso('manga')).toBe('unidades');
    expect(modoDoProgresso('jogo')).toBe('horas');
    expect(modoDoProgresso('filme')).toBe('nenhum');
    expect(temProgresso('anime')).toBe(true);
    expect(temProgresso('manga')).toBe(true);
    expect(temProgresso('jogo')).toBe(false);
    expect(temProgresso('filme')).toBe(false);
    expect(temHoras('jogo')).toBe(true);
    expect(temHoras('anime')).toBe(false);
    expect(temHoras('filme')).toBe(false);
    expect(temCampoDeProgresso('anime')).toBe(true);
    expect(temCampoDeProgresso('jogo')).toBe(true);
    expect(temCampoDeProgresso('filme')).toBe(false);
  });

  it('validarItem aceita filme em assistido sem validar progresso numérico', () => {
    const edicao = iniciarEdicao(null, { tipo: 'filme', numero_episodios: null, numero_capitulos: null });
    const atualizada = mudarEdicao(edicao, { status_consumo: 'assistido', nota: '8,5', progresso: 'invalido' });
    const res = validarItem(atualizada, '2026-12-15');
    expect(res.ok).toBe(true);
    if (res.ok) {
      expect(res.dados.status_consumo).toBe('assistido');
      expect(res.dados.progresso_atual).toBe(0);
      expect(res.dados.nota_usuario).toBe(8.5);
    }
  });

  it('o total é o do Item, ou o da Mídia pelo Tipo; jogo não tem total', () => {
    expect(totalDoItem({ ...anime, progresso_total: 24 })).toBe(24);
    expect(totalDoItem({ ...anime, progresso_total: null })).toBe(28);
    expect(totalDoItem({ ...manga, progresso_total: null })).toBe(95);
    expect(totalDoItem({ ...manga, numero_capitulos: null, progresso_total: null })).toBeNull();
    expect(totalDoItem({ ...jogo, progresso_total: 40 })).toBeNull();
  });

  it('o passo não passa de 0 nem do total', () => {
    const item = { ...anime, progresso_total: 28 };
    expect(passoDeProgresso({ ...item, progresso_atual: 12 }, 1)).toBe(13);
    expect(passoDeProgresso({ ...item, progresso_atual: 12 }, -1)).toBe(11);
    expect(passoDeProgresso({ ...item, progresso_atual: 0 }, -1)).toBeNull();
    expect(passoDeProgresso({ ...item, progresso_atual: null }, -1)).toBeNull();
    expect(passoDeProgresso({ ...item, progresso_atual: null }, 1)).toBe(1);
    expect(passoDeProgresso({ ...item, progresso_atual: 28 }, 1)).toBeNull();
  });

  it('sem total conhecido, o + não tem teto', () => {
    const item = { ...manga, numero_capitulos: null, progresso_total: null, progresso_atual: 500 };
    expect(passoDeProgresso(item, 1)).toBe(501);
  });

  it('jogo não tem passo de Progresso', () => {
    expect(passoDeProgresso({ ...jogo, progresso_total: null, progresso_atual: 10 }, 1)).toBeNull();
  });
});

describe('fio de progresso', () => {
  it('é a fração do Progresso sobre o total', () => {
    expect(proporcaoDoFio({ ...anime, status_consumo: 'assistindo', progresso_atual: 7 })).toBe(0.25);
  });

  it('fica cheio em Concluído e em Platinado, mesmo sem total', () => {
    expect(proporcaoDoFio({ ...anime, status_consumo: 'completo', progresso_atual: 3 })).toBe(1);
    expect(proporcaoDoFio({ ...jogo, status_consumo: 'zerado', progresso_atual: 40 })).toBe(1);
    expect(proporcaoDoFio({ ...jogo, status_consumo: 'platinado', progresso_atual: 80 })).toBe(1);
  });

  it('sem total conhecido é um traço curto (null)', () => {
    expect(proporcaoDoFio({ ...manga, numero_capitulos: null, status_consumo: 'lendo', progresso_atual: 12 })).toBeNull();
    expect(proporcaoDoFio({ ...jogo, status_consumo: 'jogando', progresso_atual: 15 })).toBeNull();
  });

  it('nunca passa do total; sem Progresso fica vazio', () => {
    expect(proporcaoDoFio({ ...anime, progresso_total: 24, status_consumo: 'assistindo', progresso_atual: 30 })).toBe(1);
    expect(proporcaoDoFio({ ...anime, status_consumo: 'planejado', progresso_atual: null })).toBe(0);
  });
});

describe('aplicarProgresso (o que o backend fará, para o otimista)', () => {
  const base = {
    ...anime,
    progresso_total: 28,
    status_consumo: 'assistindo',
    data_conclusao: null as string | null,
  };
  const hoje = '2026-11-06';

  it('abaixo do total só muda o Progresso', () => {
    expect(aplicarProgresso({ ...base, progresso_atual: 12 }, 13, hoje)).toMatchObject({
      progresso_atual: 13,
      status_consumo: 'assistindo',
      data_conclusao: null,
    });
  });

  it('atingir o total leva a Concluído com o Rótulo do Tipo e a data de hoje', () => {
    expect(aplicarProgresso({ ...base, progresso_atual: 27 }, 28, hoje)).toMatchObject({
      progresso_atual: 28,
      status_consumo: 'completo',
      data_conclusao: hoje,
    });
    const mng = { ...manga, progresso_total: 95, status_consumo: 'lendo', data_conclusao: null, progresso_atual: 94 };
    expect(aplicarProgresso(mng, 95, hoje).status_consumo).toBe('lido');
  });

  it('reentrar em Concluído com data anterior renova a data e soma +1 na Recontagem', () => {
    const item = { ...base, progresso_atual: 27, status_consumo: 'pausado', data_conclusao: '2025-01-01', total_rewatches: 1 };
    expect(aplicarProgresso(item, 28, hoje)).toMatchObject({
      status_consumo: 'completo',
      data_conclusao: hoje,
      total_rewatches: 2,
    });
  });

  it('reentrar em Concluído no mesmo dia da conclusão anterior não soma Recontagem', () => {
    const item = { ...base, progresso_atual: 27, status_consumo: 'assistindo', data_conclusao: `${hoje}T00:00:00`, total_rewatches: 1 };
    const atualizado = aplicarProgresso(item, 28, hoje);
    expect(atualizado.status_consumo).toBe('completo');
    expect(atualizado.total_rewatches).toBe(1);
  });

  it('primeira conclusão não soma Recontagem', () => {
    const item = { ...base, progresso_atual: 27, total_rewatches: 0 };
    expect(aplicarProgresso(item, 28, hoje).total_rewatches).toBe(0);
  });

  it('baixar do total rebaixa ao Em progresso do Tipo e mantém a data de conclusão', () => {
    const item = { ...base, progresso_atual: 28, status_consumo: 'completo', data_conclusao: '2025-01-01' };
    expect(aplicarProgresso(item, 27, hoje)).toMatchObject({
      progresso_atual: 27,
      status_consumo: 'assistindo',
      data_conclusao: '2025-01-01',
    });
    const mng = { ...manga, progresso_total: 95, status_consumo: 'lido', data_conclusao: null, progresso_atual: 95 };
    expect(aplicarProgresso(mng, 61, hoje).status_consumo).toBe('lendo');
  });

  it('sem total conhecido, o Estado não segue o Progresso', () => {
    const mng = { ...manga, numero_capitulos: null, progresso_total: null, status_consumo: 'lido', data_conclusao: null, progresso_atual: 50 };
    expect(aplicarProgresso(mng, 49, hoje).status_consumo).toBe('lido');
  });
});

describe('edição: sair de Concluído com o Progresso no total (ticket 33)', () => {
  const emProgresso = { ...anime, status_consumo: 'assistindo', progresso_atual: 12, nota_usuario: null };

  it('guarda o Tipo e o total da Mídia; o do Item vale mais', () => {
    expect(iniciarEdicao(null, anime).midia).toEqual({ tipo: 'anime', total: 28 });
    expect(iniciarEdicao({ ...emProgresso, progresso_total: 24 }, anime).midia).toEqual({ tipo: 'anime', total: 24 });
    expect(iniciarEdicao(null, jogo).midia).toEqual({ tipo: 'jogo', total: null });
  });

  it('escolher Concluído nesta edição e depois outro Estado devolve o Progresso de antes', () => {
    let e = iniciarEdicao(emProgresso, anime);
    e = mudarEdicao(e, { status_consumo: 'completo' });
    expect(e.form).toMatchObject({ status_consumo: 'completo', progresso: '28' });
    e = mudarEdicao(e, { status_consumo: 'pausado' });
    expect(e.form).toMatchObject({ status_consumo: 'pausado', progresso: '12' });
  });

  it.each(['assistindo', 'pausado', 'planejado', 'abandonado'])('Item que abriu concluído e recebe %s zera o Progresso', (rotulo) => {
    const concluido = { ...emProgresso, status_consumo: 'completo', progresso_atual: 28 };
    const e = mudarEdicao(iniciarEdicao(concluido, anime), { status_consumo: rotulo });
    expect(e.form).toMatchObject({ status_consumo: rotulo, progresso: '0' });
  });

  it('reabrir e reconcluir na mesma edição: sair de novo volta a 0', () => {
    const concluido = { ...emProgresso, status_consumo: 'completo', progresso_atual: 28 };
    let e = mudarEdicao(iniciarEdicao(concluido, anime), { status_consumo: 'pausado' });
    e = mudarEdicao(e, { status_consumo: 'completo' });
    expect(e.form.progresso).toBe('28');
    e = mudarEdicao(e, { status_consumo: 'abandonado' });
    expect(e.form).toMatchObject({ status_consumo: 'abandonado', progresso: '0' });
  });

  it('mudar outros campos não mexe no Estado nem no Progresso', () => {
    let e = mudarEdicao(iniciarEdicao(emProgresso, anime), { status_consumo: 'completo' });
    e = mudarEdicao(e, { nota: '9' });
    expect(e.form).toMatchObject({ status_consumo: 'completo', progresso: '28', nota: '9' });
  });

  it('jogo e Tipo sem total não mudam', () => {
    const zerado = { ...jogo, status_consumo: 'zerado', progresso_atual: 40, nota_usuario: null };
    expect(mudarEdicao(iniciarEdicao(zerado, jogo), { status_consumo: 'jogando' }).form)
      .toMatchObject({ status_consumo: 'jogando', progresso: '40' });
    const semTotal = { ...manga, numero_capitulos: null };
    const lido = { ...semTotal, status_consumo: 'lido', progresso_atual: 50, nota_usuario: null };
    expect(mudarEdicao(iniciarEdicao(lido, semTotal), { status_consumo: 'pausado' }).form)
      .toMatchObject({ status_consumo: 'pausado', progresso: '50' });
  });
});

describe('formulário segue a regra de Concluído (ADR 0009)', () => {
  const midia = { tipo: 'anime' as const, total: 64 };
  const form = { ...formularioDoItem(null, 'anime'), status_consumo: 'assistindo', progresso: '61' };

  it('escolher Concluído leva o Progresso ao total', () => {
    expect(ajustarFormulario(form, { ...form, status_consumo: 'completo' }, midia)).toMatchObject({
      status_consumo: 'completo',
      progresso: '64',
    });
  });

  it('Progresso abaixo do total com Concluído volta a Em progresso; no total, volta a Concluído', () => {
    const concluido = { ...form, status_consumo: 'completo', progresso: '64' };
    const rebaixado = ajustarFormulario(concluido, { ...concluido, progresso: '6' }, midia);
    expect(rebaixado.status_consumo).toBe('assistindo');
    expect(ajustarFormulario(rebaixado, { ...rebaixado, progresso: '64' }, midia).status_consumo).toBe('completo');
  });

  it('sem total e jogo ficam como o Usuário escolheu (Platinado intacto)', () => {
    expect(ajustarFormulario(form, { ...form, status_consumo: 'completo' }, { tipo: 'manga', total: null }).progresso).toBe('61');
    const jogo = { ...formularioDoItem(null, 'jogo'), status_consumo: 'platinado', progresso: '40' };
    expect(ajustarFormulario(jogo, { ...jogo, progresso: '3' }, { tipo: 'jogo', total: null }).status_consumo).toBe('platinado');
  });
});

describe('Rótulos e abas', () => {
  it('Rótulo inicial ao adicionar é o Planejado do Tipo', () => {
    expect(rotuloInicial('anime')).toBe('planejado');
    expect(rotuloInicial('jogo')).toBe('na_fila');
  });

  it('as abas do Recorte só têm os estados que se aplicam aos Tipos dele', () => {
    expect(estadosDaLista(['anime', 'manga'])).toEqual([
      'em_progresso',
      'planejado',
      'pausado',
      'abandonado',
      'concluido',
    ]);
    expect(estadosDaLista(['jogo'])).toContain('platinado');
  });

  it('a aba Concluído inclui os platinados (Platinado ⊂ Concluído)', () => {
    const itens = [
      { tipo: 'jogo' as const, status_consumo: 'zerado' },
      { tipo: 'jogo' as const, status_consumo: 'platinado' },
      { tipo: 'jogo' as const, status_consumo: 'jogando' },
    ];
    expect(itensDoEstado(itens, 'concluido').map((i) => i.status_consumo)).toEqual(['zerado', 'platinado']);
    expect(itensDoEstado(itens, 'platinado').map((i) => i.status_consumo)).toEqual(['platinado']);
  });
});

describe('formulário do editor', () => {
  const item = {
    ...anime,
    status_consumo: 'assistindo',
    progresso_atual: 12,
    progresso_total: 28,
    nota_usuario: 8.5,
    favorito: true,
    privado: false,
    data_inicio: '2026-10-01',
    data_conclusao: null,
    total_rewatches: 1,
    comentario: 'Reassistindo',
  };

  it('preenche a partir do Item como veio da API', () => {
    expect(formularioDoItem(item, 'anime')).toEqual({
      status_consumo: 'assistindo',
      progresso: '12',
      nota: '8.5',
      favorito: true,
      privado: false,
      inicio: '01/10/2026',
      conclusao: '',
      recontagem: '1',
      comentario: 'Reassistindo',
    });
  });

  it('sem Item, começa Planejado e zerado', () => {
    expect(formularioDoItem(null, 'jogo')).toMatchObject({
      status_consumo: 'na_fila',
      progresso: '0',
      nota: '',
      favorito: false,
      recontagem: '0',
    });
  });

  const valido = formularioDoItem(item, 'anime');
  const HOJE = '2026-11-14';
  /** Valida o formulário `valido` com `mudanca`, no editor do `item`. */
  const validar = (mudanca: Partial<typeof valido> = {}, hoje = HOJE) =>
    validarItem({ ...iniciarEdicao(item, anime), form: { ...valido, ...mudanca } }, hoje);

  it('converte para o corpo da API', () => {
    expect(validar({ nota: '9,5', comentario: '  ' })).toEqual({
      ok: true,
      dados: {
        status_consumo: 'assistindo',
        progresso_atual: 12,
        nota_usuario: 9.5,
        favorito: true,
        privado: false,
        data_inicio: '2026-10-01',
        data_conclusao: null,
        total_rewatches: 1,
        comentario: null,
      },
    });
    expect(validar({ nota: '' })).toMatchObject({
      ok: true,
      dados: { nota_usuario: null },
    });
  });

  it.each([['0', 0], ['10', 10], ['10,0', 10], ['7.5', 7.5]])('aceita a Nota pessoal %s', (nota, esperada) => {
    expect(validar({ nota })).toMatchObject({
      ok: true,
      dados: { nota_usuario: esperada },
    });
  });

  it.each([
    [{ status_consumo: 'platinado' }, 'Escolha um Status válido para o Tipo.'],
    [{ progresso: '29' }, 'O Progresso vai de 0 a 28.'],
    [{ progresso: '-1' }, 'O Progresso vai de 0 a 28.'],
    [{ progresso: '1.5' }, 'O Progresso vai de 0 a 28.'],
    [{ nota: '10.5' }, 'A Nota pessoal vai de 0 a 10, com no máximo uma casa decimal.'],
    [{ nota: '8,55' }, 'A Nota pessoal vai de 0 a 10, com no máximo uma casa decimal.'],
    [{ nota: '-1' }, 'A Nota pessoal vai de 0 a 10, com no máximo uma casa decimal.'],
    [{ nota: 'abc' }, 'A Nota pessoal vai de 0 a 10, com no máximo uma casa decimal.'],
    [{ recontagem: '-2' }, 'Reassistido: use um número inteiro a partir de 0.'],
    [{ inicio: '10/10/2026', conclusao: '09/10/2026' }, 'A conclusão não pode ser antes do início.'],
    [{ inicio: '15/11/2026' }, 'A data de início não pode ser no futuro.'],
    [{ conclusao: '20/11/2026' }, 'A data de conclusão não pode ser no futuro.'],
  ])('recusa %o', (mudanca, erro) => {
    expect(validar(mudanca)).toEqual({ ok: false, erro });
  });

  it('aceita as datas de hoje', () => {
    expect(validar({ inicio: '14/11/2026', conclusao: '14/11/2026' })).toMatchObject({
      ok: true,
      dados: { data_inicio: '2026-11-14', data_conclusao: '2026-11-14' },
    });
  });

  it('jogo aceita horas sem teto e Platinado', () => {
    const f = { ...formularioDoItem(null, 'jogo'), status_consumo: 'platinado', progresso: '320' };
    expect(validarItem({ ...iniciarEdicao(null, jogo), form: f }, HOJE)).toMatchObject({
      ok: true,
      dados: { status_consumo: 'platinado', progresso_atual: 320 },
    });
  });

  it('vazio no Progresso conta como 0', () => {
    expect(validar({ progresso: '' })).toMatchObject({
      ok: true,
      dados: { progresso_atual: 0 },
    });
  });
});


describe('mudancaDeStatus (o menu de Status da Lista do web)', () => {
  const item = { ...anime, progresso_total: 28, progresso_atual: 12, status_consumo: 'assistindo' };

  it('outro Status muda só o Status', () => {
    expect(mudancaDeStatus(item, 'pausado')).toEqual({ status_consumo: 'pausado' });
  });

  it('Concluído leva o Progresso ao total (ADR 0009)', () => {
    expect(mudancaDeStatus(item, 'completo')).toEqual({ status_consumo: 'completo', progresso_atual: 28 });
  });

  it('sair de Concluído com o Progresso no total zera o Progresso, como no editor (ticket 33)', () => {
    expect(mudancaDeStatus({ ...item, status_consumo: 'completo', progresso_atual: 28 }, 'assistindo')).toEqual({
      status_consumo: 'assistindo',
      progresso_atual: 0,
    });
  });

  it('jogo: as horas não mudam com o Status', () => {
    expect(mudancaDeStatus({ ...jogo, progresso_total: null, progresso_atual: 40, status_consumo: 'jogando' }, 'zerado')).toEqual({
      status_consumo: 'zerado',
    });
  });
});
