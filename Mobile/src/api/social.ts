// Perfil social (spec perfil-social, tickets 01, 03 e 04): a flag, a identidade da conta, a busca por @, o
// Perfil de visitante, seguir/solicitar, os pedidos recebidos, a audiência, os contatos do dono e o bloqueio. A leitura do visitante é a rota própria
// do servidor, nunca a Lista do dono.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import type { Contatos } from '@dominio/social';

import { useSessao } from '../auth/SessaoContext';
import type {
  EdicaoIdentidade,
  Ping,
  RespostaBusca,
  RespostaIdentidade,
  RespostaPedidos,
  RespostaPerfil,
  RespostaPerfilVisitado,
  RespostaPessoas,
  RespostaPublicacao,
  RespostaRelacao,
} from './tipos';

const CHAVE_IDENTIDADE = ['social', 'identidade'] as const;

/** O social ligado no servidor (GET /usuario/perfil); falhou ou desligado, o app esconde o social. */
export function useSocialAtivo(): boolean {
  const { cliente } = useSessao();
  return (
    useQuery({
      queryKey: ['usuario', 'perfil'],
      queryFn: () => cliente.requisitar<RespostaPerfil>('/usuario/perfil'),
      select: (r) => r.perfil.social_ativo,
    }).data === true
  );
}

/** O mesmo antes do login (GET /ping), para o cadastro. */
export function useSocialNoCadastro(): boolean {
  const { cliente } = useSessao();
  return (
    useQuery({ queryKey: ['ping'], queryFn: () => cliente.requisitar<Ping>('/ping'), select: (r) => r.social_ativo })
      .data === true
  );
}

export function useIdentidade() {
  const { cliente } = useSessao();
  return useQuery({
    queryKey: CHAVE_IDENTIDADE,
    queryFn: () => cliente.requisitar<RespostaIdentidade>('/social/identidade'),
    select: (r) => r.identidade,
  });
}

/** POST (adesão) ou PATCH (nome) da identidade; a resposta já é a identidade nova. */
export function useGravarIdentidade(metodo: 'POST' | 'PATCH') {
  const { cliente } = useSessao();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (corpo: Record<string, unknown>) => cliente.requisitar<RespostaIdentidade>('/social/identidade', { metodo, corpo }),
    onSuccess: (r) => queryClient.setQueryData(CHAVE_IDENTIDADE, r),
  });
}

/** A busca pelo começo do @; `prefixo` vem de `prefixoDaBusca` (null: não pergunta ao servidor). */
export function useBuscaDePessoas(prefixo: string | null) {
  const { cliente } = useSessao();
  return useQuery({
    queryKey: ['social', 'busca', prefixo],
    queryFn: () => cliente.requisitar<RespostaBusca>(`/social/usuarios?busca=${encodeURIComponent(prefixo ?? '')}`),
    enabled: prefixo !== null,
    select: (r) => r.usuarios,
  });
}

export function usePerfilVisitado(arroba: string, enabled = true) {
  const { cliente } = useSessao();
  return useQuery({
    queryKey: ['social', 'perfil', arroba],
    queryFn: () => cliente.requisitar<RespostaPerfilVisitado>(`/social/perfis/${encodeURIComponent(arroba)}`),
    enabled,
    // Terceiro: relido do servidor a cada visita, nada guardado depois de sair da tela (ticket 05).
    staleTime: 0,
    gcTime: 0,
  });
}


/** Seguir/solicitar (POST), cancelar o pedido e deixar de seguir (DELETE). Toda resposta, inclusive erro, relê o
 *  perfil: o botão mostra o estado do servidor. */
export function useRelacao(arroba: string) {
  const { cliente } = useSessao();
  const queryClient = useQueryClient();
  const caminho = `/social/perfis/${encodeURIComponent(arroba)}`;
  const reler = () => queryClient.invalidateQueries({ queryKey: ['social', 'perfil', arroba] });
  const seguir = useMutation({
    mutationFn: () => cliente.requisitar<RespostaRelacao>(`${caminho}/seguir`, { metodo: 'POST' }),
    onSettled: reler,
  });
  const cancelar = useMutation({
    mutationFn: () => cliente.requisitar<RespostaRelacao>(`${caminho}/pedido`, { metodo: 'DELETE' }),
    onSettled: reler,
  });
  const deixar = useMutation({
    mutationFn: () => cliente.requisitar<RespostaRelacao>(`${caminho}/seguir`, { metodo: 'DELETE' }),
    onSettled: reler,
  });
  return { seguir, cancelar, deixar };
}

const CHAVE_PEDIDOS = ['social', 'pedidos'] as const;

/** Os pedidos pendentes recebidos. Não são Notificações: só com sessão e o social ligado. A flag vem do
 *  GET /ping, como no cadastro: o badge vive nas abas e não refaz o GET /usuario/perfil do Perfil. */
export function usePedidos() {
  const { cliente, sessao } = useSessao();
  const autenticada = sessao.estado === 'autenticada';
  const ligado = useQuery({
    queryKey: ['ping'],
    queryFn: () => cliente.requisitar<Ping>('/ping'),
    enabled: autenticada,
    select: (r) => r.social_ativo,
  });
  return useQuery({
    queryKey: CHAVE_PEDIDOS,
    queryFn: () => cliente.requisitar<RespostaPedidos>('/social/pedidos'),
    enabled: autenticada && ligado.data === true,
    select: (r) => r.pedidos,
  });
}

export function useDecidirPedido(arroba: string) {
  const { cliente } = useSessao();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (decisao: 'aceitar' | 'recusar') =>
      cliente.requisitar(`/social/pedidos/${encodeURIComponent(arroba)}`, { metodo: 'POST', corpo: { decisao } }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: CHAVE_PEDIDOS }),
  });
}

// ============================================
// Ticket 04: audiência, contatos do dono e bloqueio
// ============================================


const chaveDosContatos = (qual: Contatos) => ['social', 'contatos', qual] as const;

/** Seguidores, Seguindo ou Bloqueados de quem está logado. Só do dono: não há lista alheia. */
export function usePessoas(qual: Contatos) {
  const { cliente } = useSessao();
  return useQuery({
    queryKey: chaveDosContatos(qual),
    queryFn: () => cliente.requisitar<RespostaPessoas>(`/social/${qual}`),
    select: (r) => r.pessoas,
  });
}

/** Remover seguidor, deixar de seguir ou desbloquear, conforme a lista. */
export function useDesfazerContato(qual: Contatos) {
  const { cliente } = useSessao();
  const queryClient = useQueryClient();
  const caminho = { seguidores: '/social/seguidores/', seguindo: '/social/perfis/', bloqueios: '/social/bloqueios/' }[qual];
  return useMutation({
    mutationFn: (arroba: string) =>
      cliente.requisitar(`${caminho}${encodeURIComponent(arroba)}${qual === 'seguindo' ? '/seguir' : ''}`, { metodo: 'DELETE' }),
    onSettled: (_r, _e, arroba) => {
      void queryClient.invalidateQueries({ queryKey: chaveDosContatos(qual) });
      void queryClient.invalidateQueries({ queryKey: ['social', 'perfil', arroba] });
    },
  });
}

/** A prévia de publicar, lida de novo a cada abertura da confirmação. */
export function usePreviaDaPublicacao() {
  const { cliente } = useSessao();
  return useQuery({
    queryKey: ['social', 'publicacao'],
    queryFn: () => cliente.requisitar<RespostaPublicacao>('/social/identidade/publicacao'),
    select: (r) => r.pendentes,
    staleTime: 0,
  });
}

/** Fechar ou publicar: a resposta é a identidade nova; seguidores e pedidos mudaram no servidor. */
export function useMudarAudiencia() {
  const { cliente } = useSessao();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (corpo: EdicaoIdentidade) =>
      cliente.requisitar<RespostaIdentidade>('/social/identidade', { metodo: 'PATCH', corpo }),
    onSuccess: (r) => {
      queryClient.setQueryData(CHAVE_IDENTIDADE, r);
      void queryClient.invalidateQueries({ queryKey: chaveDosContatos('seguidores') });
      void queryClient.invalidateQueries({ queryKey: CHAVE_PEDIDOS });
    },
  });
}

/** Bloquear: o perfil passa a responder como inexistente; sai do cache em vez de ser relido. */
export function useBloquear(arroba: string) {
  const { cliente } = useSessao();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => cliente.requisitar(`/social/bloqueios/${encodeURIComponent(arroba)}`, { metodo: 'POST' }),
    onSuccess: () => {
      queryClient.removeQueries({ queryKey: ['social', 'perfil', arroba] });
      void queryClient.invalidateQueries({ queryKey: ['social', 'contatos'] });
      void queryClient.invalidateQueries({ queryKey: CHAVE_PEDIDOS });
    },
  });
}
