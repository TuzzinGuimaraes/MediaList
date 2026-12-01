// Privacidade no Perfil próprio (spec perfil-social, ticket 04): a audiência do perfil (fechar e publicar,
// cada um com a confirmação que explica quem passa a ver) e os contatos do dono: Seguidores, Seguindo e
// Bloqueados, só dele. Toda ação relê do servidor; nada é presumido no cliente.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from '@tanstack/react-router';
import { useState } from 'react';

import { rotuloDaVisibilidade, TEXTOS_SOCIAIS, textoDaPublicacao } from '@dominio/social';

import { chaves } from '../../api/chaves';
import { exigir } from '../../api/cliente';
import { ErroApi, mensagemDeErro } from '../../api/erros';
import type { Esquemas } from '../../api/tipos';
import { Botao } from '../../componentes/Botao';
import { Modal } from '../../componentes/Camada';
import { Carregando, ErroTela } from '../../componentes/Estados';
import { useApi } from '../../sessao/SessaoContext';

type Identidade = Esquemas['Identidade'];
type Contatos = 'seguidores' | 'seguindo' | 'bloqueios';

export function Privacidade({ identidade }: { identidade: Identidade }) {
  return (
    <section aria-labelledby="privacidade-social" className="flex flex-col gap-4 border-t border-borda pt-4">
      <h3 id="privacidade-social" className="text-[16px] font-bold text-texto-forte">
        {TEXTOS_SOCIAIS.privacidade}
      </h3>
      <p className="text-[14px] text-texto-suave">{TEXTOS_SOCIAIS.privacidadeTexto}</p>
      <Audiencia identidade={identidade} />
      <ListaDeContatos qual="seguidores" />
      <ListaDeContatos qual="seguindo" />
      <ListaDeContatos qual="bloqueios" />
    </section>
  );
}

function usePessoas(qual: Contatos) {
  const api = useApi();
  return useQuery({
    queryKey: chaves.social.contatos(qual),
    queryFn: () => exigir(api.GET(`/api/social/${qual}`)),
    select: (r) => r.pessoas,
  });
}

/** Grava a audiência; a resposta é a identidade nova, e as listas e os pedidos mudaram no servidor. */
function useMudarAudiencia(aoTerminar: () => void) {
  const api = useApi();
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: Esquemas['EdicaoIdentidade']) => exigir(api.PATCH('/api/social/identidade', { body })),
    onSuccess: (r) => {
      queryClient.setQueryData(chaves.social.identidade, r);
      void queryClient.invalidateQueries({ queryKey: chaves.social.contatos('seguidores') });
      void queryClient.invalidateQueries({ queryKey: chaves.social.pedidos });
      aoTerminar();
    },
  });
}

function Audiencia({ identidade }: { identidade: Identidade }) {
  const [aberto, setAberto] = useState(false);
  const publico = identidade.visibilidade === 'publico';
  return (
    <div className="flex flex-wrap items-center gap-3">
      <p className="text-texto-forte">
        {TEXTOS_SOCIAIS.audiencia}: <strong>{rotuloDaVisibilidade(identidade.visibilidade)}</strong>
      </p>
      <Botao variante="secundario" onClick={() => setAberto(true)}>
        {publico ? TEXTOS_SOCIAIS.tornarPrivado : TEXTOS_SOCIAIS.tornarPublico}
      </Botao>
      {aberto ? (
        publico ? (
          <DialogoFechar fechar={() => setAberto(false)} />
        ) : (
          <DialogoPublicar fechar={() => setAberto(false)} />
        )
      ) : null}
    </div>
  );
}

/** Fechar: o dono marca quem mantém o acesso; ninguém vem marcado (na dúvida, negar). */
function DialogoFechar({ fechar }: { fechar(): void }) {
  const seguidores = usePessoas('seguidores');
  const [manter, setManter] = useState<string[]>([]);
  const mudar = useMudarAudiencia(fechar);
  const alternar = (arroba: string) =>
    setManter((atual) => (atual.includes(arroba) ? atual.filter((a) => a !== arroba) : [...atual, arroba]));

  return (
    <Modal
      titulo={TEXTOS_SOCIAIS.fecharTitulo}
      aberto
      fechar={fechar}
      rodape={
        <>
          <Botao variante="secundario" onClick={fechar}>
            {TEXTOS_SOCIAIS.cancelar}
          </Botao>
          <Botao
            carregando={mudar.isPending}
            disabled={!seguidores.data}
            onClick={() => mudar.mutate({ visibilidade: 'privado', manter })}
          >
            {TEXTOS_SOCIAIS.tornarPrivado}
          </Botao>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <p className="text-texto-suave">{TEXTOS_SOCIAIS.fecharTexto}</p>
        {seguidores.isError ? (
          <ErroTela erro={seguidores.error} tentarDeNovo={() => void seguidores.refetch()} />
        ) : !seguidores.data ? (
          <Carregando />
        ) : seguidores.data.length ? (
          <fieldset className="flex flex-col gap-1">
            <legend className="mb-1 text-[14px] font-semibold text-texto-forte">{TEXTOS_SOCIAIS.manterAcesso}</legend>
            {seguidores.data.map((p) => (
              <label key={p.arroba} className="flex min-h-11 items-center gap-3 rounded-md px-2 hover:bg-superficie-alta">
                <input type="checkbox" checked={manter.includes(p.arroba)} onChange={() => alternar(p.arroba)} className="h-5 w-5" />
                <span className="font-semibold text-texto-forte">{p.nome_exibicao}</span>
                <span className="text-texto-suave">@{p.arroba}</span>
              </label>
            ))}
          </fieldset>
        ) : (
          <p className="text-texto-suave">{TEXTOS_SOCIAIS.fecharSemSeguidores}</p>
        )}
        {mudar.isError ? (
          <p role="alert" className="text-[14px] text-erro">
            {mensagemDeErro(mudar.error)}
          </p>
        ) : null}
      </div>
    </Modal>
  );
}

/** Publicar: confirma a quantidade da prévia. Se mudou no servidor (409), relê e pede nova confirmação. */
function DialogoPublicar({ fechar }: { fechar(): void }) {
  const api = useApi();
  const previa = useQuery({
    queryKey: chaves.social.publicacao,
    queryFn: () => exigir(api.GET('/api/social/identidade/publicacao')),
    select: (r) => r.pendentes,
    staleTime: 0,
  });
  const mudar = useMudarAudiencia(fechar);
  const mudou = mudar.error instanceof ErroApi && mudar.error.status === 409;

  return (
    <Modal
      titulo={TEXTOS_SOCIAIS.publicarTitulo}
      aberto
      fechar={fechar}
      rodape={
        <>
          <Botao variante="secundario" onClick={fechar}>
            {TEXTOS_SOCIAIS.cancelar}
          </Botao>
          <Botao
            carregando={mudar.isPending}
            disabled={previa.data === undefined || previa.isFetching}
            onClick={() =>
              mudar.mutate(
                { visibilidade: 'publico', pendentes_vistos: previa.data },
                { onError: (e) => void (e instanceof ErroApi && e.status === 409 && previa.refetch()) },
              )
            }
          >
            {TEXTOS_SOCIAIS.tornarPublico}
          </Botao>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        {previa.isError ? (
          <ErroTela erro={previa.error} tentarDeNovo={() => void previa.refetch()} />
        ) : previa.data === undefined ? (
          <Carregando />
        ) : (
          <p aria-live="polite" className="text-texto-forte">
            {textoDaPublicacao(previa.data)}
          </p>
        )}
        {mudar.isError ? (
          <p role="alert" className="text-[14px] text-erro">
            {mudou ? TEXTOS_SOCIAIS.pendentesMudaram : mensagemDeErro(mudar.error)}
          </p>
        ) : null}
      </div>
    </Modal>
  );
}

const CONTATOS = {
  seguidores: { titulo: TEXTOS_SOCIAIS.seguidores, vazio: TEXTOS_SOCIAIS.semSeguidores, acao: TEXTOS_SOCIAIS.remover },
  seguindo: { titulo: TEXTOS_SOCIAIS.seguindo, vazio: TEXTOS_SOCIAIS.semSeguindo, acao: TEXTOS_SOCIAIS.deixarDeSeguir },
  bloqueios: { titulo: TEXTOS_SOCIAIS.bloqueados, vazio: TEXTOS_SOCIAIS.semBloqueados, acao: TEXTOS_SOCIAIS.desbloquear },
} as const;

function ListaDeContatos({ qual }: { qual: Contatos }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const pessoas = usePessoas(qual);
  const { titulo, vazio, acao } = CONTATOS[qual];
  const desfazer = useMutation({
    mutationFn: async (arroba: string): Promise<unknown> => {
      const params = { path: { arroba } };
      if (qual === 'seguidores') return exigir(api.DELETE('/api/social/seguidores/{arroba}', { params }));
      if (qual === 'seguindo') return exigir(api.DELETE('/api/social/perfis/{arroba}/seguir', { params }));
      return exigir(api.DELETE('/api/social/bloqueios/{arroba}', { params }));
    },
    onSettled: (_r, _e, arroba) => {
      void queryClient.invalidateQueries({ queryKey: chaves.social.contatos(qual) });
      void queryClient.invalidateQueries({ queryKey: chaves.social.perfil(arroba) });
    },
  });

  return (
    <section aria-label={titulo} className="flex flex-col gap-2">
      <h4 className="text-[14px] font-semibold text-texto-forte">{titulo}</h4>
      {pessoas.isError ? (
        <ErroTela erro={pessoas.error} tentarDeNovo={() => void pessoas.refetch()} />
      ) : !pessoas.data ? (
        <Carregando />
      ) : pessoas.data.length ? (
        <ul className="flex flex-col gap-1">
          {pessoas.data.map((p) => (
            <li key={p.arroba} className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-md px-2 py-1">
              {qual === 'bloqueios' ? (
                <span className="font-semibold text-texto-forte">{p.nome_exibicao}</span>
              ) : (
                <Link to="/u/$arroba" params={{ arroba: p.arroba }} className="font-semibold text-texto-forte hover:underline">
                  {p.nome_exibicao}
                </Link>
              )}
              <span className="text-texto-suave">@{p.arroba}</span>
              <Botao
                variante="fantasma"
                className="ml-auto"
                aria-label={`${acao} @${p.arroba}`}
                carregando={desfazer.isPending && desfazer.variables === p.arroba}
                onClick={() => desfazer.mutate(p.arroba)}
              >
                {acao}
              </Botao>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-[14px] text-texto-suave">{vazio}</p>
      )}
      {desfazer.isError ? (
        <p role="alert" className="text-[14px] text-erro">
          {mensagemDeErro(desfazer.error)}
        </p>
      ) : null}
    </section>
  );
}
