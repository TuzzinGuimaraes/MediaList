// Perfil social no Perfil próprio (spec perfil-social, ticket 01): sem identidade, a adesão (nome,
// @ e audiência); com ela, o @ e o link, o nome editável, a busca de pessoas pelo @ e a Privacidade (ticket 04).
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from '@tanstack/react-router';
import { type FormEvent, useState } from 'react';

import {
  caminhoDoPerfil,
  corpoDaIdentidade,
  type FormularioIdentidade,
  normalizarArroba,
  prefixoDaBusca,
  rotuloDaVisibilidade,
  TEXTOS_SOCIAIS,
  validarIdentidade,
} from '@dominio/social';

import { chaves } from '../../api/chaves';
import { exigir } from '../../api/cliente';
import { mensagemDeErro } from '../../api/erros';
import type { Esquemas } from '../../api/tipos';
import { Botao } from '../../componentes/Botao';
import { Campo } from '../../componentes/Campo';
import { Carregando, ErroTela } from '../../componentes/Estados';
import { useApi } from '../../sessao/SessaoContext';
import { EscolhaDeAudiencia } from './EscolhaDeAudiencia';
import { Privacidade } from './Privacidade';

type Identidade = Esquemas['Identidade'];

function useIdentidade() {
  const api = useApi();
  return useQuery({
    queryKey: chaves.social.identidade,
    queryFn: () => exigir(api.GET('/api/social/identidade')),
    select: (r) => r.identidade,
  });
}

export function IdentidadeSocial() {
  const identidade = useIdentidade();
  if (identidade.isError) return <ErroTela erro={identidade.error} tentarDeNovo={() => void identidade.refetch()} />;
  if (identidade.data === undefined) return <Carregando />;
  return identidade.data ? <ComIdentidade identidade={identidade.data} /> : <Adesao />;
}

function Adesao() {
  const api = useApi();
  const queryClient = useQueryClient();
  const [form, setForm] = useState<FormularioIdentidade>({ nome: '', arroba: '', visibilidade: 'privado' });
  const [erro, setErro] = useState<string | null>(null);
  const aderir = useMutation({
    mutationFn: () => exigir(api.POST('/api/social/identidade', { body: corpoDaIdentidade(form) })),
    onSuccess: (r) => queryClient.setQueryData(chaves.social.identidade, r),
    onError: (e) => setErro(mensagemDeErro(e)),
  });

  function enviar(e: FormEvent) {
    e.preventDefault();
    const invalido = validarIdentidade(form);
    setErro(invalido);
    if (!invalido) aderir.mutate();
  }

  return (
    <form onSubmit={enviar} className="flex flex-col gap-4" noValidate aria-label={TEXTOS_SOCIAIS.secao}>
      <p className="text-texto-suave">{TEXTOS_SOCIAIS.convite}</p>
      <Campo rotulo={TEXTOS_SOCIAIS.nome} value={form.nome} maxLength={50} onChange={(e) => setForm({ ...form, nome: e.target.value })} />
      <Campo
        rotulo={TEXTOS_SOCIAIS.arroba}
        value={form.arroba}
        maxLength={21}
        autoCapitalize="none"
        spellCheck={false}
        onChange={(e) => setForm({ ...form, arroba: e.target.value })}
      />
      <EscolhaDeAudiencia valor={form.visibilidade} aoEscolher={(visibilidade) => setForm({ ...form, visibilidade })} />
      {erro ? (
        <p role="alert" className="text-[14px] text-erro">
          {erro}
        </p>
      ) : null}
      <Botao type="submit" carregando={aderir.isPending}>
        {TEXTOS_SOCIAIS.confirmar}
      </Botao>
    </form>
  );
}

function ComIdentidade({ identidade }: { identidade: Identidade }) {
  const api = useApi();
  const queryClient = useQueryClient();
  const [nome, setNome] = useState(identidade.nome_exibicao);
  const renomear = useMutation({
    mutationFn: () => exigir(api.PATCH('/api/social/identidade', { body: { nome_exibicao: nome.trim() } })),
    onSuccess: (r) => queryClient.setQueryData(chaves.social.identidade, r),
  });
  const link = caminhoDoPerfil(identidade.arroba);

  return (
    <div className="flex flex-col gap-4">
      <p className="flex flex-wrap gap-x-3 text-texto-forte">
        <span className="font-semibold">@{identidade.arroba}</span>
        <span className="text-texto-suave">{rotuloDaVisibilidade(identidade.visibilidade)}</span>
      </p>
      <p className="text-[14px] text-texto-suave">
        {TEXTOS_SOCIAIS.link}:{' '}
        <Link to="/u/$arroba" params={{ arroba: identidade.arroba }} className="font-semibold text-marca-texto hover:underline">
          {`${location.origin}${link}`}
        </Link>
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (nome.trim()) renomear.mutate();
        }}
        className="flex flex-col gap-2"
      >
        <Campo rotulo={TEXTOS_SOCIAIS.nome} value={nome} maxLength={50} onChange={(e) => setNome(e.target.value)} />
        {renomear.isError ? (
          <p role="alert" className="text-[14px] text-erro">
            {mensagemDeErro(renomear.error)}
          </p>
        ) : null}
        <Botao type="submit" variante="secundario" carregando={renomear.isPending} disabled={!nome.trim() || nome.trim() === identidade.nome_exibicao}>
          {TEXTOS_SOCIAIS.salvarNome}
        </Botao>
      </form>
      <BuscaDePessoas />
      <Privacidade identidade={identidade} />
    </div>
  );
}

function BuscaDePessoas() {
  const api = useApi();
  const [texto, setTexto] = useState('');
  const prefixo = prefixoDaBusca(texto);
  // Fora do alfabeto do @ o servidor responde 400: nem pergunta, ninguém tem esse @.
  const invalido = prefixo === null && normalizarArroba(texto) !== '';
  const busca = useQuery({
    queryKey: chaves.social.busca(prefixo ?? ''),
    queryFn: () => exigir(api.GET('/api/social/usuarios', { params: { query: { busca: prefixo ?? '' } } })),
    enabled: prefixo !== null,
    select: (r) => r.usuarios,
  });

  return (
    <section aria-label={TEXTOS_SOCIAIS.buscar} className="flex flex-col gap-2">
      <Campo rotulo={TEXTOS_SOCIAIS.buscarRotulo} type="search" value={texto} autoCapitalize="none" spellCheck={false} onChange={(e) => setTexto(e.target.value)} />
      {busca.isError ? <ErroTela erro={busca.error} tentarDeNovo={() => void busca.refetch()} /> : null}
      {busca.data && !invalido ? (
        busca.data.length ? (
          <ul className="flex flex-col gap-1">
            {busca.data.map((u) => (
              <li key={u.arroba}>
                <Link to="/u/$arroba" params={{ arroba: u.arroba }} className="flex flex-wrap gap-x-2 rounded-md px-2 py-2 hover:bg-superficie-alta">
                  <span className="font-semibold text-texto-forte">{u.nome_exibicao}</span>
                  <span className="text-texto-suave">@{u.arroba}</span>
                  <span className="text-[13px] text-texto-suave">{rotuloDaVisibilidade(u.visibilidade)}</span>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p role="status" className="text-texto-suave">
            {TEXTOS_SOCIAIS.semResultado}
          </p>
        )
      ) : invalido ? (
        <p role="status" className="text-texto-suave">
          {TEXTOS_SOCIAIS.semResultado}
        </p>
      ) : null}
    </section>
  );
}
