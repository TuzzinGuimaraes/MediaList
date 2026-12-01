// As rotas de detalhe que o app abre de mais de um lugar (Notificações, push).
import type { Href } from 'expo-router';

export function rotaDaMidia(id: string): Href {
  return { pathname: '/midia/[id]', params: { id } };
}

/** Para onde voltar depois de entrar (`?voltar=` do login): só o link de um perfil, senão o Início. */
export function destinoDepoisDeEntrar(voltar: string | undefined): Href {
  const arroba = voltar?.match(/^\/u\/([a-z0-9_]{1,20})$/)?.[1];
  return arroba ? { pathname: '/u/[arroba]', params: { arroba } } : '/';
}

export function rotaDaNoticia(id: string): Href {
  return { pathname: '/noticia/[id]', params: { id } };
}
