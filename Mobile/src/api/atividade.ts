import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useSessao } from '../auth/SessaoContext';
import type { EntradaHistorico, PaginaDeAtividade, Ping, RespostaHistorico } from './tipos';

const CHAVE_HISTORICO = ['atividade', 'eu'] as const;

/** O histórico próprio (GET /atividade?escopo=eu), página a página (20), sempre relido ao abrir. */
export function useHistorico() {
  const { cliente } = useSessao();
  return useInfiniteQuery({
    queryKey: CHAVE_HISTORICO,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      cliente.requisitar<RespostaHistorico>(
        `/atividade?${new URLSearchParams(pageParam ? { escopo: 'eu', cursor: pageParam } : { escopo: 'eu' })}`,
      ),
    getNextPageParam: (pagina) => pagina.proximo,
    select: (dados) => dados.pages.flatMap((p) => p.itens),
    staleTime: 0,
  });
}

/** Oculta ou reexibe uma entrada e relê o histórico. */
export function useAlternarOculta(entrada: EntradaHistorico) {
  const { cliente } = useSessao();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () =>
      cliente.requisitar(`/atividade/${encodeURIComponent(entrada.id_atividade)}`, {
        metodo: 'PUT',
        corpo: { oculta: !entrada.oculta },
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: CHAVE_HISTORICO }),
  });
}

/** O social ligado no servidor (GET /ping, como os pedidos das abas). */
export function useSocialLigado(): boolean {
  const { cliente, sessao } = useSessao();
  return (
    useQuery({
      queryKey: ['ping'],
      queryFn: () => cliente.requisitar<Ping>('/ping'),
      enabled: sessao.estado === 'autenticada',
      select: (r) => r.social_ativo,
    }).data === true
  );
}

/** A resposta chegou depois de sair ou trocar de conta: não é desta sessão. */
export class SessaoTrocou extends Error {}

/**
 * A Atividade autorizada (spec perfil-social, ticket 05): Todos (sem `arroba`) ou a do Perfil de `arroba`,
 * 20 por página. O servidor filtra a audiência a cada página. A chave leva o id da sessão e nada fica em
 * cache depois de sair da tela (`gcTime: 0`): terceiros são relidos antes de exibir, nunca do aparelho.
 * A resposta que chega depois de sair ou trocar de conta é descartada (`SessaoTrocou`), como no Web, antes
 * mesmo de sair limpar o cache (`queryClient.clear`).
 */
export function useAtividadeAutorizada(arroba?: string, ligada = true) {
  const { cliente, sessao, idDaSessao } = useSessao();
  const id = sessao.estado === 'autenticada' ? sessao.usuario.id : null;
  const caminho = arroba ? `/social/perfis/${encodeURIComponent(arroba)}/atividade` : '/atividade/todos';
  return useInfiniteQuery({
    queryKey: arroba ? ['atividade', 'perfil', id, arroba] : ['atividade', 'todos', id],
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const pagina = await cliente.requisitar<PaginaDeAtividade>(
        pageParam ? `${caminho}?${new URLSearchParams({ cursor: pageParam })}` : caminho,
      );
      if (idDaSessao() !== id) throw new SessaoTrocou();
      return pagina;
    },
    getNextPageParam: (pagina) => pagina.proximo,
    select: (dados) => dados.pages.flatMap((p) => p.itens),
    enabled: ligada && id !== null,
    staleTime: 0,
    gcTime: 0,
  });
}
