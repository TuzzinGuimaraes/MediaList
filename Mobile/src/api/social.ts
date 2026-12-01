// Perfil social (spec perfil-social, tickets 01 e 03): a flag, a identidade da conta, a busca por @, o
// Perfil de visitante, seguir/solicitar e os pedidos recebidos. A leitura do visitante é a rota própria
// do servidor, nunca a Lista do dono.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useSessao } from '../auth/SessaoContext';
import type {
  Ping,
  RespostaBusca,
  RespostaIdentidade,
  RespostaPedidos,
  RespostaPerfil,
  RespostaPerfilVisitado,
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

export function useBuscaDePessoas(prefixo: string) {
  const { cliente } = useSessao();
  return useQuery({
    queryKey: ['social', 'busca', prefixo],
    queryFn: () => cliente.requisitar<RespostaBusca>(`/social/usuarios?busca=${encodeURIComponent(prefixo)}`),
    enabled: prefixo.length > 0,
    select: (r) => r.usuarios,
  });
}

export function usePerfilVisitado(arroba: string) {
  const { cliente } = useSessao();
  return useQuery({
    queryKey: ['social', 'perfil', arroba],
    queryFn: () => cliente.requisitar<RespostaPerfilVisitado>(`/social/perfis/${encodeURIComponent(arroba)}`),
  });
}


/** Seguir/solicitar (POST) e cancelar o pedido (DELETE). Toda resposta, inclusive erro, relê o perfil: o botão
 *  mostra o estado do servidor. */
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
  return { seguir, cancelar };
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
