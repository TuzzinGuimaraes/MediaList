import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useSessao } from '../auth/SessaoContext';
import type { EntradaHistorico, RespostaHistorico, RespostaPerfil } from './tipos';

const CHAVE_HISTORICO = ['atividade', 'eu'] as const;

/** Se o servidor liga os recursos sociais (`social_ativo` de GET /usuario/perfil); falha conta como desligado. */
export function useSocialAtivo() {
  const { cliente } = useSessao();
  const perfil = useQuery({
    queryKey: ['usuario', 'perfil'],
    queryFn: () => cliente.requisitar<RespostaPerfil>('/usuario/perfil'),
    select: (r) => r.perfil.social_ativo,
  });
  return perfil.data === true;
}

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
