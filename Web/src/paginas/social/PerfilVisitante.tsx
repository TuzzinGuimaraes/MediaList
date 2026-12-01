// Perfil de visitante (`/u/<arroba>`, spec perfil-social, tickets 01, 03 e 04). Identidade mínima e a ação
// contextual sempre; a Lista visível só quando o servidor a manda, e depois dela a atividade (ticket 05). O @ próprio abre o Perfil próprio.
// Bloquear (com confirmação) troca a tela pelo aviso: o perfil bloqueado responde como inexistente.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, Navigate, useParams } from '@tanstack/react-router';
import { useState } from 'react';

import { inicialDoNome } from '@dominio/conta';
import { nomeDoTipo } from '@dominio/estadoConsumo';
import { TEXTOS_DA_ATIVIDADE } from '@dominio/historico';
import {
  acaoDoPerfil,
  resumoDoItemVisivel,
  rotuloDaVisibilidade,
  TEXTOS_SOCIAIS,
  textoDoBloqueado,
  tituloDoBloqueio,
} from '@dominio/social';

import { chaves } from '../../api/chaves';
import { exigir } from '../../api/cliente';
import { ErroApi, mensagemDeErro } from '../../api/erros';
import type { Esquemas } from '../../api/tipos';
import { Botao } from '../../componentes/Botao';
import { Modal } from '../../componentes/Camada';
import { Carregando, ErroTela, Vazio } from '../../componentes/Estados';
import { useApi } from '../../sessao/SessaoContext';
import { useAtividadeAutorizada } from './atividade';
import { LinhaDaAtividade, PaginasDeAtividade } from './ListaDeAtividade';

type ItemVisivel = Esquemas['ItemVisivel'];

export function PerfilVisitante() {
  const api = useApi();
  const { arroba } = useParams({ from: '/autenticado/u/$arroba' });
  const [bloqueado, setBloqueado] = useState<string | null>(null);
  const consulta = useQuery({
    queryKey: chaves.social.perfil(arroba),
    queryFn: () => exigir(api.GET('/api/social/perfis/{arroba}', { params: { path: { arroba } } })),
    enabled: bloqueado !== arroba,
    // Terceiro: relido do servidor a cada visita, nada guardado depois de sair da tela (ticket 05).
    staleTime: 0,
    gcTime: 0,
  });

  if (bloqueado === arroba) {
    return (
      <main className="mx-auto w-full max-w-3xl px-6 py-10">
        <p role="status" className="text-texto-forte">
          {textoDoBloqueado(arroba)}
        </p>
      </main>
    );
  }

  if (consulta.isError) {
    if (consulta.error instanceof ErroApi && consulta.error.status === 404) {
      return (
        <main className="mx-auto w-full max-w-3xl px-6 py-10">
          <h1 className="text-[28px] font-bold text-texto-forte">{TEXTOS_SOCIAIS.naoEncontrado}</h1>
          <p className="mt-2 text-texto-suave">{TEXTOS_SOCIAIS.naoEncontradoTexto}</p>
        </main>
      );
    }
    return <ErroTela erro={consulta.error} tentarDeNovo={() => void consulta.refetch()} />;
  }
  if (!consulta.data) return <Carregando />;

  const { perfil, lista } = consulta.data;
  if (perfil.proprio) return <Navigate to="/perfil" replace />;

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-6 px-6 py-10">
      <header className="flex items-center gap-5">
        <span aria-hidden className="flex h-20 w-20 items-center justify-center rounded-xl bg-marca text-[32px] font-bold text-sobre-marca">
          {inicialDoNome(perfil.nome_exibicao)}
        </span>
        <div className="flex flex-col gap-1">
          <h1 className="text-[28px] font-bold text-texto-forte">{perfil.nome_exibicao}</h1>
          <p className="flex flex-wrap gap-x-3 text-texto-suave">
            <span>@{perfil.arroba}</span>
            <span>{rotuloDaVisibilidade(perfil.visibilidade)}</span>
          </p>
          <AcaoDoPerfil perfil={perfil} aoBloquear={() => setBloqueado(perfil.arroba)} />
        </div>
      </header>

      {lista === null ? (
        <section aria-labelledby="perfil-privado" className="rounded-xl bg-superficie p-6">
          <h2 id="perfil-privado" className="text-[18px] font-bold text-texto-forte">
            {TEXTOS_SOCIAIS.privado}
          </h2>
          <p className="mt-2 text-texto-suave">{TEXTOS_SOCIAIS.privadoTexto}</p>
        </section>
      ) : (
        <section aria-labelledby="lista-visitante" className="flex flex-col gap-3 rounded-xl bg-superficie p-6">
          <h2 id="lista-visitante" className="text-[18px] font-bold text-texto-forte">
            {TEXTOS_SOCIAIS.lista}
          </h2>
          {lista.length ? (
            <ul className="flex flex-col gap-2">
              {lista.map((item) => (
                <LinhaVisivel key={item.id_midia} item={item} />
              ))}
            </ul>
          ) : (
            <Vazio texto={TEXTOS_SOCIAIS.listaVazia} />
          )}
        </section>
      )}
      {lista === null ? null : <AtividadeDoPerfil arroba={perfil.arroba} />}
    </main>
  );
}

/**
 * A ação contextual: Seguir no público, Solicitar no privado; Solicitado com Cancelar pedido; Seguindo com
 * Deixar de seguir. Bloquear sempre, com confirmação. Toda resposta, inclusive erro, relê o perfil: o botão
 * mostra o estado do servidor, não o presumido.
 */
function AcaoDoPerfil({ perfil, aoBloquear }: { perfil: Esquemas['PerfilVisitado']; aoBloquear(): void }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const path = { arroba: perfil.arroba };
  const reler = () => queryClient.invalidateQueries({ queryKey: chaves.social.perfil(perfil.arroba) });
  const seguir = useMutation({
    mutationFn: () => exigir(api.POST('/api/social/perfis/{arroba}/seguir', { params: { path } })),
    onSettled: reler,
  });
  const cancelar = useMutation({
    mutationFn: () => exigir(api.DELETE('/api/social/perfis/{arroba}/pedido', { params: { path } })),
    onSettled: reler,
  });
  const deixar = useMutation({
    mutationFn: () => exigir(api.DELETE('/api/social/perfis/{arroba}/seguir', { params: { path } })),
    onSettled: reler,
  });
  const [confirmarBloqueio, setConfirmarBloqueio] = useState(false);
  const bloquear = useMutation({
    mutationFn: () => exigir(api.POST('/api/social/bloqueios/{arroba}', { params: { path } })),
    onSuccess: () => {
      queryClient.removeQueries({ queryKey: chaves.social.perfil(perfil.arroba) });
      void queryClient.invalidateQueries({ queryKey: ['social', 'contatos'] });
      void queryClient.invalidateQueries({ queryKey: chaves.social.pedidos });
      aoBloquear();
    },
  });
  const falha = seguir.error ?? cancelar.error ?? deixar.error;
  const texto = acaoDoPerfil(perfil.relacao, perfil.visibilidade);

  return (
    <div className="mt-2 flex flex-wrap items-center gap-3">
      {perfil.relacao === 'nenhuma' ? (
        <Botao
          carregando={seguir.isPending}
          onClick={() => {
            cancelar.reset();
            seguir.mutate();
          }}
        >
          {texto}
        </Botao>
      ) : (
        <p aria-live="polite" className="rounded-md bg-superficie-alta px-3 py-2 text-[14px] font-bold text-texto-forte">
          {texto}
        </p>
      )}
      {perfil.relacao === 'solicitado' ? (
        <Botao
          variante="secundario"
          carregando={cancelar.isPending}
          onClick={() => {
            seguir.reset();
            cancelar.mutate();
          }}
        >
          {TEXTOS_SOCIAIS.cancelarPedido}
        </Botao>
      ) : null}
      {perfil.relacao === 'seguindo' ? (
        <Botao variante="secundario" carregando={deixar.isPending} onClick={() => deixar.mutate()}>
          {TEXTOS_SOCIAIS.deixarDeSeguir}
        </Botao>
      ) : null}
      <Botao variante="fantasma" onClick={() => setConfirmarBloqueio(true)}>
        {TEXTOS_SOCIAIS.bloquear}
      </Botao>
      <Modal
        titulo={tituloDoBloqueio(perfil.arroba)}
        aberto={confirmarBloqueio}
        fechar={() => setConfirmarBloqueio(false)}
        rodape={
          <>
            <Botao variante="secundario" onClick={() => setConfirmarBloqueio(false)}>
              {TEXTOS_SOCIAIS.cancelar}
            </Botao>
            <Botao carregando={bloquear.isPending} onClick={() => bloquear.mutate()}>
              {TEXTOS_SOCIAIS.bloquear}
            </Botao>
          </>
        }
      >
        <p className="text-texto-suave">{TEXTOS_SOCIAIS.bloquearTexto}</p>
        {bloquear.isError ? (
          <p role="alert" className="mt-3 text-[14px] text-erro">
            {mensagemDeErro(bloquear.error)}
          </p>
        ) : null}
      </Modal>
      {falha ? (
        <p role="alert" className="w-full text-[14px] text-erro">
          {mensagemDeErro(falha)}
        </p>
      ) : null}
    </div>
  );
}

/** A atividade que o servidor deixa o visitante ver, depois da Lista, 20 por página. */
function AtividadeDoPerfil({ arroba }: { arroba: string }) {
  const atividade = useAtividadeAutorizada(arroba);
  return (
    <section aria-labelledby="atividade-visitante" className="flex flex-col gap-3 rounded-xl bg-superficie p-6">
      <h2 id="atividade-visitante" className="text-[18px] font-bold text-texto-forte">
        {TEXTOS_DA_ATIVIDADE.titulo}
      </h2>
      <PaginasDeAtividade
        consulta={atividade}
        vazio={TEXTOS_DA_ATIVIDADE.vazioPerfil}
        linhas={atividade.data?.map((e) => <LinhaDaAtividade key={e.id_atividade} entrada={e} />)}
      />
    </section>
  );
}

function LinhaVisivel({ item }: { item: ItemVisivel }) {
  return (
    <li className="flex items-center gap-3 rounded-lg bg-superficie-alta p-2">
      {item.capa ? (
        <img src={item.capa} alt="" className="h-16 w-11 shrink-0 rounded object-cover" loading="lazy" />
      ) : (
        <span aria-hidden className="h-16 w-11 shrink-0 rounded bg-borda" />
      )}
      <div className="flex min-w-0 flex-col">
        <Link to="/midia/$id" params={{ id: item.id_midia }} className="truncate font-semibold text-texto-forte hover:underline">
          {item.titulo}
        </Link>
        <span className="text-[13px] text-texto-suave">
          {nomeDoTipo(item.tipo)} · {resumoDoItemVisivel(item)}
          {item.favorito ? ` · ${TEXTOS_SOCIAIS.favorito}` : ''}
        </span>
      </div>
    </li>
  );
}
