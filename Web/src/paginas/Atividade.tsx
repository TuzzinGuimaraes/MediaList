// Atividade: o histórico próprio das mudanças confirmadas na Lista (spec perfil-social, ticket 02),
// 20 por página, aberto pelo Perfil. Só eu; Todos chega com o Início social. Entrada oculta fica
// marcada "Só você".
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Link } from '@tanstack/react-router';

import { fraseDaAtividade, quandoRegistrou } from '@dominio/historico';
import type { EntradaHistorico } from '@dominio/tipos';

import { chaves } from '../api/chaves';
import { exigir } from '../api/cliente';
import { mensagemDeErro } from '../api/erros';
import { Botao } from '../componentes/Botao';
import { Carregando, ErroTela, FalhaParcial, Vazio } from '../componentes/Estados';
import { useApi } from '../sessao/SessaoContext';

function useHistorico() {
  const api = useApi();
  return useInfiniteQuery({
    queryKey: chaves.atividade.minha,
    initialPageParam: null as string | null,
    queryFn: ({ pageParam }) =>
      exigir(api.GET('/api/atividade', { params: { query: { escopo: 'eu', cursor: pageParam ?? undefined } } })),
    getNextPageParam: (pagina) => pagina.proximo,
    select: (dados) => dados.pages.flatMap((p) => p.itens),
    staleTime: 0,
  });
}

function Entrada({ entrada }: { entrada: EntradaHistorico }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const alternar = useMutation({
    mutationFn: () =>
      exigir(
        api.PUT('/api/atividade/{id_atividade}', {
          params: { path: { id_atividade: entrada.id_atividade } },
          body: { oculta: !entrada.oculta },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: chaves.atividade.minha }),
  });

  return (
    <li className="flex items-start gap-4 rounded-lg bg-superficie-alta px-4 py-3">
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <Link
          to="/midia/$id"
          params={{ id: entrada.id_midia }}
          className="truncate font-bold text-texto-forte hover:underline"
        >
          {entrada.titulo}
        </Link>
        <p className="text-texto">{fraseDaAtividade(entrada)}</p>
        <p className="flex flex-wrap gap-x-3 text-[13px] text-texto-suave">
          <span>{quandoRegistrou(entrada.registrado_em)}</span>
          {entrada.oculta ? <span className="font-bold">Só você</span> : null}
        </p>
        {alternar.isError ? (
          <p role="alert" className="text-[13px] text-erro">
            {mensagemDeErro(alternar.error)}
          </p>
        ) : null}
      </div>
      <Botao
        variante="fantasma"
        carregando={alternar.isPending}
        onClick={() => alternar.mutate()}
        aria-label={`${entrada.oculta ? 'Mostrar' : 'Ocultar'}: ${entrada.titulo}, ${fraseDaAtividade(entrada)}`}
      >
        {entrada.oculta ? 'Mostrar' : 'Ocultar'}
      </Botao>
    </li>
  );
}

export function Atividade() {
  const historico = useHistorico();

  let conteudo;
  if (!historico.data) {
    conteudo = historico.isError ? (
      <ErroTela erro={historico.error} tentarDeNovo={() => void historico.refetch()} />
    ) : (
      <Carregando rotulo="Carregando atividade" />
    );
  } else if (!historico.data.length) {
    conteudo = <Vazio texto="Nenhuma atividade ainda. Suas próximas mudanças na Lista aparecem aqui." />;
  } else {
    conteudo = (
      <>
        <ul className="flex flex-col gap-2">
          {historico.data.map((e) => (
            <Entrada key={e.id_atividade} entrada={e} />
          ))}
        </ul>
        {historico.isFetchNextPageError ? (
          <FalhaParcial erro={historico.error} tentarDeNovo={() => void historico.fetchNextPage()} />
        ) : historico.hasNextPage ? (
          <Botao variante="secundario" carregando={historico.isFetchingNextPage} onClick={() => void historico.fetchNextPage()}>
            Carregar mais
          </Botao>
        ) : null}
      </>
    );
  }

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-6 py-10">
      <header className="flex flex-col gap-3">
        <h1 className="text-[28px] font-bold text-texto-forte">Atividade</h1>
        <p className="w-fit rounded-full bg-marca px-4 py-1.5 text-[14px] font-bold text-sobre-marca">Só eu</p>
        <p className="text-[14px] text-texto-suave">
          Mudanças que você confirmou na Lista, pela hora em que foram registradas.
        </p>
      </header>
      {conteudo}
    </main>
  );
}
