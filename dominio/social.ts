// Perfil social (spec perfil-social, ticket 01): identidade, audiência e o Perfil de visitante.
// Espelho de Backend/schemas/social.py: o backend continua autoritativo (ADR 0002).

import { nomeDoRotulo, type TipoMidia } from './estadoConsumo';
import { temProgresso, textoDoProgresso } from './itemLista';

export type Visibilidade = 'publico' | 'privado';

/** Sem espaços nas pontas, sem o `@` da frente e em minúsculas, como o servidor grava. */
export function normalizarArroba(texto: string): string {
  return texto.trim().replace(/^@/, '').toLowerCase();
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
} as const;

/** A relação do visitante com o perfil, como o servidor devolve (recusado aparece como `nenhuma`). */
export type Relacao = 'nenhuma' | 'solicitado' | 'seguindo';

/** O texto da ação contextual do Perfil de visitante: o botão em `nenhuma`, o estado nas outras. */
export function acaoDoPerfil(relacao: Relacao, visibilidade: Visibilidade): string {
  if (relacao === 'seguindo') return 'Seguindo';
  if (relacao === 'solicitado') return 'Solicitado';
  return visibilidade === 'publico' ? 'Seguir' : 'Solicitar';
}

const plural = (n: number, um: string, varios: string) => `${n} ${n === 1 ? um : varios}`;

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
