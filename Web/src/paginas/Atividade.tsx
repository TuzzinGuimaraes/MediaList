// Atividade: o histórico próprio das mudanças confirmadas na Lista (spec perfil-social, ticket 02),
// 20 por página, aberto pelo Perfil. Só eu, com ocultar; Todos (ticket 05) junta a de quem a pessoa
// segue, aberto pelo "Ver toda a atividade" do Início. Entrada que só o dono vê fica marcada "Só você".
import { useInfiniteQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Link, useSearch } from '@tanstack/react-router';

import { fraseDaAtividade, quandoRegistrou, TEXTOS_DA_ATIVIDADE } from '@dominio/historico';
import type { EntradaHistorico } from '@dominio/tipos';

import { chaves } from '../api/chaves';
import { exigir } from '../api/cliente';
import { mensagemDeErro } from '../api/erros';
import { Botao } from '../componentes/Botao';
import { useApi } from '../sessao/SessaoContext';
import { useAtividadeAutorizada } from './social/atividade';
import { LinhaDaAtividade, PaginasDeAtividade } from './social/ListaDeAtividade';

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

function SoEu() {
  const historico = useHistorico();
  return (
    <PaginasDeAtividade
      consulta={historico}
      vazio="Nenhuma atividade ainda. Suas próximas mudanças na Lista aparecem aqui."
      linhas={historico.data?.map((e) => <Entrada key={e.id_atividade} entrada={e} />)}
    />
  );
}

function Todos() {
  const todos = useAtividadeAutorizada();
  return (
    <PaginasDeAtividade
      consulta={todos}
      vazio={TEXTOS_DA_ATIVIDADE.vazioTodos}
      linhas={todos.data?.map((e) => <LinhaDaAtividade key={e.id_atividade} entrada={e} />)}
    />
  );
}

const aba = 'rounded-full px-4 py-1.5 text-[14px] font-bold';

export function Atividade() {
  const { escopo } = useSearch({ from: '/autenticado/perfil/atividade' });
  const todos = escopo === 'todos';

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-6 py-10">
      <header className="flex flex-col gap-3">
        <h1 className="text-[28px] font-bold text-texto-forte">{TEXTOS_DA_ATIVIDADE.titulo}</h1>
        <nav aria-label="Escopo da atividade" className="flex gap-2">
          {([[true, TEXTOS_DA_ATIVIDADE.todos], [false, TEXTOS_DA_ATIVIDADE.soEu]] as const).map(([deTodos, rotulo]) => (
            <Link
              key={rotulo}
              to="/perfil/atividade"
              search={deTodos ? { escopo: 'todos' } : {}}
              aria-current={deTodos === todos ? 'page' : undefined}
              className={`${aba} ${deTodos === todos ? 'bg-marca text-sobre-marca' : 'bg-superficie-alta text-texto-forte'}`}
            >
              {rotulo}
            </Link>
          ))}
        </nav>
        <p className="text-[14px] text-texto-suave">
          {todos
            ? 'Suas mudanças e as de quem você segue, pela hora em que foram registradas.'
            : 'Mudanças que você confirmou na Lista, pela hora em que foram registradas.'}
        </p>
      </header>
      {todos ? <Todos /> : <SoEu />}
    </main>
  );
}
