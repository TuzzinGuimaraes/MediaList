// Perfil social (spec perfil-social, ticket 01): a flag, a identidade da conta, a busca por @ e o
// Perfil de visitante. A leitura do visitante é a rota própria do servidor, nunca a Lista do dono.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { useSessao } from '../auth/SessaoContext';
import type { Ping, RespostaBusca, RespostaIdentidade, RespostaPerfil, RespostaPerfilVisitado } from './tipos';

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
