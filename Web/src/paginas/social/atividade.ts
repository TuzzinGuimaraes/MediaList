// Atividade autorizada (spec perfil-social, ticket 05): Início (Todos) e Perfil de visitante. O servidor
// filtra a audiência a cada página; aqui a chave leva o id da sessão, nada fica em cache depois de sair da
// tela (`gcTime: 0`: terceiros são relidos antes de exibir) e a resposta que chega depois de trocar de
// sessão é descartada.
import { useInfiniteQuery } from '@tanstack/react-query';

import { chaves } from '../../api/chaves';
import { exigir } from '../../api/cliente';
import { useApi, useSessao, useUsuario } from '../../sessao/SessaoContext';

/** A resposta chegou depois de sair ou trocar de conta: não é desta sessão. */
export class SessaoTrocou extends Error {}

/** Todos (sem `arroba`) ou a atividade do Perfil de `arroba`, 20 por página. */
export function useAtividadeAutorizada(arroba?: string, ligada = true) {
  const api = useApi();
  const { sessaoAtual } = useSessao();
  const { id } = useUsuario();
  return useInfiniteQuery({
    queryKey: arroba ? chaves.atividade.doPerfil(id, arroba) : chaves.atividade.todos(id),
    initialPageParam: null as string | null,
    queryFn: async ({ pageParam }) => {
      const query = { cursor: pageParam ?? undefined };
      const pagina = await exigir(
        arroba
          ? api.GET('/api/social/perfis/{arroba}/atividade', { params: { path: { arroba }, query } })
          : api.GET('/api/atividade/todos', { params: { query } }),
      );
      const agora = sessaoAtual();
      if (agora.estado !== 'autenticada' || agora.usuario.id !== id) throw new SessaoTrocou();
      return pagina;
    },
    getNextPageParam: (pagina) => pagina.proximo,
    select: (dados) => dados.pages.flatMap((p) => p.itens),
    enabled: ligada,
    staleTime: 0,
    gcTime: 0,
  });
}
