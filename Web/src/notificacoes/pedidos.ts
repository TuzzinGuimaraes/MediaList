// Pedidos para seguir (spec perfil-social, ticket 03): rota e estado próprios, não são Notificações. Dividem
// o painel do sino com os avisos, mas marcar lidas não os toca e decidir não cria aviso.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { chaves } from '../api/chaves';
import { exigir } from '../api/cliente';
import { useApi } from '../sessao/SessaoContext';

/** Os pendentes de quem está logado; com o social desligado no servidor (GET /ping), nem pergunta. */
export function usePedidos() {
  const api = useApi();
  const ligado = useQuery({ queryKey: chaves.ping, queryFn: () => exigir(api.GET('/api/ping')), select: (r) => r.social_ativo });
  return useQuery({
    queryKey: chaves.social.pedidos,
    queryFn: () => exigir(api.GET('/api/social/pedidos')),
    enabled: ligado.data === true,
    select: (r) => r.pedidos,
  });
}

export function useDecidirPedido(arroba: string) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (decisao: 'aceitar' | 'recusar') =>
      exigir(api.POST('/api/social/pedidos/{arroba}', { params: { path: { arroba } }, body: { decisao } })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: chaves.social.pedidos }),
  });
}
