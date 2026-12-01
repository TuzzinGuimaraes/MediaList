// A lista paginada de Atividade e uma entrada autorizada (Início, Todos e Perfil de visitante; spec perfil-social, ticket 05).
import type { UseInfiniteQueryResult } from '@tanstack/react-query';
import { Link } from '@tanstack/react-router';
import type { ReactNode } from 'react';

import { nomeDoTipo } from '@dominio/estadoConsumo';
import { autorDaEntrada, fraseDaAtividade, quandoRegistrou, TEXTOS_DA_ATIVIDADE } from '@dominio/historico';
import type { EntradaAtividade } from '@dominio/tipos';

import { Botao } from '../../componentes/Botao';
import { Carregando, ErroTela, FalhaParcial, Vazio } from '../../componentes/Estados';

/** Uma linha: autor (link ao Perfil), o que fez, o título (link ao Detalhe), o Tipo e quando registrou. */
export function LinhaDaAtividade({ entrada }: { entrada: EntradaAtividade }) {
  const autor = autorDaEntrada(entrada);
  return (
    <li className="flex flex-col gap-1 rounded-lg bg-superficie-alta px-4 py-3">
      <p className="text-texto">
        {entrada.autor && !entrada.proprio ? (
          <Link to="/u/$arroba" params={{ arroba: entrada.autor.arroba }} className="font-bold text-texto-forte hover:underline">
            {autor}
          </Link>
        ) : (
          <span className="font-bold text-texto-forte">{autor}</span>
        )}{' '}
        · {fraseDaAtividade(entrada)}
      </p>
      <p className="flex flex-wrap gap-x-3 text-[13px] text-texto-suave">
        <Link to="/midia/$id" params={{ id: entrada.id_midia }} className="font-semibold text-texto-forte hover:underline">
          {entrada.titulo}
        </Link>
        <span>{nomeDoTipo(entrada.tipo_midia)}</span>
        <span>{quandoRegistrou(entrada.registrado_em)}</span>
        {entrada.so_voce ? <span className="font-bold">{TEXTOS_DA_ATIVIDADE.soVoce}</span> : null}
      </p>
    </li>
  );
}

/** O que a lista precisa de uma consulta infinita de Atividade (a do histórico próprio ou a autorizada). */
type Pagina = Pick<
  UseInfiniteQueryResult<unknown[]>,
  'data' | 'isError' | 'error' | 'refetch' | 'isFetchNextPageError' | 'hasNextPage' | 'isFetchingNextPage' | 'fetchNextPage'
>;

/** Carregando, erro, vazio ou as linhas com "Carregar mais". */
export function PaginasDeAtividade({ consulta, vazio, linhas }: { consulta: Pagina; vazio: string; linhas: ReactNode }) {
  if (!consulta.data) {
    return consulta.isError ? (
      <ErroTela erro={consulta.error} tentarDeNovo={() => void consulta.refetch()} />
    ) : (
      <Carregando rotulo="Carregando atividade" />
    );
  }
  if (!consulta.data.length) return <Vazio texto={vazio} />;
  return (
    <>
      <ul className="flex flex-col gap-2">{linhas}</ul>
      {consulta.isFetchNextPageError ? (
        <FalhaParcial erro={consulta.error} tentarDeNovo={() => void consulta.fetchNextPage()} />
      ) : consulta.hasNextPage ? (
        <Botao variante="secundario" carregando={consulta.isFetchingNextPage} onClick={() => void consulta.fetchNextPage()}>
          Carregar mais
        </Botao>
      ) : null}
    </>
  );
}
