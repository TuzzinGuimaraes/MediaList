import { Redirect, Stack, useGlobalSearchParams } from 'expo-router';
import { useState } from 'react';

import { useSessao } from '@/auth/SessaoContext';
import { Carregando } from '@/components/EstadoTela';
import { destinoDepoisDeEntrar } from '@/rotas';

export default function AuthLayout() {
  const { sessao } = useSessao();
  // O link de um perfil aberto sem sessão chega com `?voltar=/u/<arroba>`: entrou, volta para ele.
  // Guardado na montagem: depois do Redirect os parâmetros globais já são os do destino.
  const { voltar: pedido } = useGlobalSearchParams<{ voltar?: string }>();
  const [voltar] = useState(pedido);
  if (sessao.estado === 'carregando') return <Carregando />;
  if (sessao.estado === 'autenticada') return <Redirect href={destinoDepoisDeEntrar(voltar)} />;
  if (sessao.estado === 'troca_de_senha') return <Redirect href="/definir-senha" />;
  return <Stack screenOptions={{ headerShown: false }} />;
}
