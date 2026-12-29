// Perfil social (spec perfil-social, ticket 01): identidade, audiência e o Perfil de visitante.
// Espelho de Backend/schemas/social.py: o backend continua autoritativo (ADR 0002).

import { nomeDoRotulo, type TipoMidia } from './estadoConsumo';
import { temProgresso, textoDoProgresso } from './itemLista';

export type Visibilidade = 'publico' | 'privado';

/** Sem espaços nas pontas, sem o `@` da frente e em minúsculas, como o servidor grava. */
export function normalizarArroba(texto: string): string {
  return texto.trim().replace(/^@/, '').toLowerCase();
}

/** O começo de @ que a busca aceita (`PADRAO_PREFIXO_ARROBA` do servidor), já normalizado; null fora dele. */
export function prefixoDaBusca(texto: string): string | null {
  const prefixo = normalizarArroba(texto);
  return /^[a-z0-9_]{1,20}$/.test(prefixo) ? prefixo : null;
}

/** Mensagem do @ inválido, ou null. */
export function validarArroba(texto: string): string | null {
  return /^[a-z0-9_]{3,20}$/.test(normalizarArroba(texto))
    ? null
    : 'Use de 3 a 20 letras minúsculas, números ou _.';
}

export type FormularioIdentidade = { nome: string; arroba: string; visibilidade: Visibilidade };

/** A validação local da adesão; null quando pode enviar. */
export function validarIdentidade(f: FormularioIdentidade): string | null {
  if (!f.nome.trim()) return 'Informe o nome de exibição.';
  return validarArroba(f.arroba);
}

/** O corpo de POST /social/identidade (e dos campos sociais do cadastro). */
export function corpoDaIdentidade(f: FormularioIdentidade) {
  return { arroba: normalizarArroba(f.arroba), nome_exibicao: f.nome.trim(), visibilidade: f.visibilidade };
}

/** As duas audiências, na ordem da escolha: quem lê a Lista em cada uma. */
export const AUDIENCIAS: readonly { valor: Visibilidade; titulo: string; descricao: string }[] = [
  {
    valor: 'publico',
    titulo: 'Público',
    descricao:
      'Quem tem conta no MediaList e abrir seu perfil vê sua Lista atual: estado, progresso e favoritos. Itens marcados como privados, notas pessoais e comentários continuam só seus.',
  },
  {
    valor: 'privado',
    titulo: 'Privado',
    descricao:
      'Quem abrir seu perfil vê só seu nome e seu @. Sua Lista continua só sua.',
  },
];

const plural = (n: number, um: string, varios: string) => `${n} ${n === 1 ? um : varios}`;

export const TEXTOS_SOCIAIS = {
  secao: 'Perfil social',
  convite: 'Escolha um nome e um @ para que outras pessoas encontrem você. Até lá, sua conta fica privada e fora da busca.',
  nome: 'Nome de exibição',
  arroba: '@ (não muda depois)',
  audiencia: 'Quem vê sua Lista',
  confirmar: 'Confirmar identidade',
  salvarNome: 'Salvar nome',
  link: 'Link do perfil',
  buscar: 'Buscar pessoas pelo @',
  buscarRotulo: 'Buscar pelo @',
  semResultado: 'Ninguém com esse @.',
  naoEncontrado: 'Perfil não encontrado',
  naoEncontradoTexto: 'Esse @ não existe ou não está disponível.',
  privado: 'Perfil privado',
  privadoTexto: 'Só a pessoa vê a Lista deste perfil.',
  listaVazia: 'Nada na Lista para mostrar.',
  lista: 'Lista',
  favorito: 'Favorito',
  publicoCurto: 'Público',
  privadoCurto: 'Privado',
  cancelarPedido: 'Cancelar pedido',
  pedidos: 'Pedidos para seguir',
  aceitar: 'Aceitar',
  recusar: 'Recusar',
  naoPendente: 'Este pedido não está mais pendente.',
  // Ticket 04: audiência, contatos e bloqueio.
  privacidade: 'Privacidade',
  privacidadeTexto:
    'O perfil decide quem vê sua Lista. Um Item marcado como privado no editor fica só seu em qualquer audiência. Na sua atividade, ocultar uma entrada a deixa só para você.',
  tornarPrivado: 'Tornar privado',
  tornarPublico: 'Tornar público',
  fecharTitulo: 'Tornar o perfil privado',
  fecharTexto:
    'Só você e os seguidores marcados abaixo continuam vendo sua Lista e sua atividade. Os outros perdem o acesso agora e precisam pedir de novo, inclusive quem começar a seguir você com esta janela aberta.',
  fecharSemSeguidores: 'Ninguém segue você agora. Depois de fechar, quem quiser ver sua Lista precisa pedir.',
  manterAcesso: 'Quem mantém o acesso',
  publicarTitulo: 'Tornar o perfil público',
  pendentesMudaram: 'Os pedidos pendentes mudaram. Confira o número e confirme de novo.',
  seguidores: 'Seguidores',
  seguindo: 'Seguindo',
  bloqueados: 'Bloqueados',
  semSeguidores: 'Ninguém segue você.',
  semSeguindo: 'Você não segue ninguém.',
  semBloqueados: 'Ninguém bloqueado.',
  remover: 'Remover',
  deixarDeSeguir: 'Deixar de seguir',
  bloquear: 'Bloquear',
  desbloquear: 'Desbloquear',
  cancelar: 'Cancelar',
  bloquearTexto:
    'Vocês deixam de se seguir e os pedidos entre vocês são desfeitos. Nenhum dos dois encontra o outro na busca nem abre o perfil do outro. Desbloquear depois não refaz os vínculos.',
} as const;

/** As listas de contatos do dono na Privacidade: título, texto do vazio e a ação em cada pessoa. */
export const CONTATOS = {
  seguidores: { titulo: TEXTOS_SOCIAIS.seguidores, vazio: TEXTOS_SOCIAIS.semSeguidores, acao: TEXTOS_SOCIAIS.remover },
  seguindo: { titulo: TEXTOS_SOCIAIS.seguindo, vazio: TEXTOS_SOCIAIS.semSeguindo, acao: TEXTOS_SOCIAIS.deixarDeSeguir },
  bloqueios: { titulo: TEXTOS_SOCIAIS.bloqueados, vazio: TEXTOS_SOCIAIS.semBloqueados, acao: TEXTOS_SOCIAIS.desbloquear },
} as const;

export type Contatos = keyof typeof CONTATOS;

export const tituloDoBloqueio = (arroba: string) => `Bloquear @${arroba}?`;

export const textoDoBloqueado = (arroba: string) =>
  `Você bloqueou @${arroba}. Para desbloquear, abra Perfil social → Bloqueados no seu Perfil.`;

/** A confirmação de publicar: a audiência e quantos pedidos pendentes viram seguidores (a prévia do servidor). */
export function textoDaPublicacao(pendentes: number): string {
  const pedidos = pendentes
    ? `${plural(pendentes, 'pedido pendente vira seguidor', 'pedidos pendentes viram seguidores')} a partir de agora.`
    : 'Não há pedidos pendentes.';
  return `Quem tem conta no MediaList passa a ver sua Lista atual (sem os Itens privados) e sua atividade daqui em diante. Nada do que você registrou enquanto o perfil era privado fica público. ${pedidos} Bloqueios continuam valendo.`;
}

/** A relação do visitante com o perfil, como o servidor devolve (recusado aparece como `nenhuma`). */
export type Relacao = 'nenhuma' | 'solicitado' | 'seguindo';

/** O texto da ação contextual do Perfil de visitante: o botão em `nenhuma`, o estado nas outras. */
export function acaoDoPerfil(relacao: Relacao, visibilidade: Visibilidade): string {
  if (relacao === 'seguindo') return 'Seguindo';
  if (relacao === 'solicitado') return 'Solicitado';
  return visibilidade === 'publico' ? 'Seguir' : 'Solicitar';
}

/** O que o indicador das Notificações sinaliza, com não lidas e pedidos separados ("2 não lidas, 1 pedido"). */
export function resumoDoIndicador(naoLidas: number, pedidos: number): string {
  return [
    naoLidas ? plural(naoLidas, 'não lida', 'não lidas') : '',
    pedidos ? plural(pedidos, 'pedido', 'pedidos') : '',
  ]
    .filter(Boolean)
    .join(', ');
}

export function rotuloDaVisibilidade(v: Visibilidade): string {
  return v === 'publico' ? TEXTOS_SOCIAIS.publicoCurto : TEXTOS_SOCIAIS.privadoCurto;
}

/** O caminho do perfil (web `/u/<arroba>`, app `/u/[arroba]`). */
export function caminhoDoPerfil(arroba: string): string {
  return `/u/${arroba}`;
}

type ItemVisivel = { tipo: TipoMidia; total: number | null; status_consumo: string; progresso_atual: number };

/** "Assistindo · 3 de 12", "Jogando · 40 h", ou só o estado sem progresso. */
export function resumoDoItemVisivel(item: ItemVisivel): string {
  const estado = nomeDoRotulo(item.status_consumo, item.tipo);
  if (temProgresso(item.tipo)) {
    return `${estado} · ${textoDoProgresso({ tipo: item.tipo, progresso_total: item.total, progresso_atual: item.progresso_atual })}`;
  }
  return item.progresso_atual > 0 ? `${estado} · ${item.progresso_atual} h` : estado;
}
