import { useQuery } from '@tanstack/react-query';
import { Link, useRouter, useSearch } from '@tanstack/react-router';
import { type FormEvent, useState } from 'react';

import { corpoDaIdentidade, TEXTOS_SOCIAIS, validarIdentidade, type Visibilidade } from '@dominio/social';

import { chaves } from '../api/chaves';
import { exigir } from '../api/cliente';
import { Botao } from '../componentes/Botao';
import { Campo, CampoSenha } from '../componentes/Campo';
import { useApi, useSessao } from '../sessao/SessaoContext';
import { destinoSeguro, useErroDeFormulario } from './acesso';
import { EscolhaDeAudiencia } from './social/EscolhaDeAudiencia';
import { TelaDeAcesso } from './TelaDeAcesso';

/** O social ligado no servidor (GET /ping): só então o cadastro pede a identidade. */
function useSocialAtivo() {
  const api = useApi();
  return useQuery({ queryKey: chaves.ping, queryFn: () => exigir(api.GET('/api/ping')), select: (r) => r.social_ativo }).data === true;
}

export function Registro() {
  const { registrar } = useSessao();
  const router = useRouter();
  const { redirecionar } = useSearch({ from: '/registro' });
  const [nome, setNome] = useState('');
  const [email, setEmail] = useState('');
  const [senha, setSenha] = useState('');
  const [enviando, setEnviando] = useState(false);
  const { setErro, mensagem, detalhes } = useErroDeFormulario();
  const social = useSocialAtivo();
  const [nomeExibicao, setNomeExibicao] = useState('');
  const [arroba, setArroba] = useState('');
  // Público pré-selecionado no cadastro novo (Q248); Privado ao lado, com a mesma explicação.
  const [visibilidade, setVisibilidade] = useState<Visibilidade>('publico');
  const [erroSocial, setErroSocial] = useState<string | null>(null);

  async function enviar(e: FormEvent) {
    e.preventDefault();
    const identidade = { nome: nomeExibicao, arroba, visibilidade };
    const invalida = social ? validarIdentidade(identidade) : null;
    setErroSocial(invalida);
    if (invalida) return;
    setEnviando(true);
    setErro(null);
    try {
      await registrar({
        nome_completo: nome.trim(),
        email: email.trim(),
        senha,
        ...(social ? corpoDaIdentidade(identidade) : {}),
      });
      router.history.push(destinoSeguro(redirecionar));
    } catch (falha) {
      setErro(falha);
      setEnviando(false);
    }
  }

  return (
    <TelaDeAcesso
      titulo="Criar conta"
      rodape={
        <>
          Já tem conta?{' '}
          <Link to="/entrar" search={{ redirecionar }} className="font-semibold text-marca-texto hover:underline">
            Entrar
          </Link>
        </>
      }
    >
      <form onSubmit={enviar} className="flex flex-col gap-4" noValidate>
        <Campo
          rotulo="Nome"
          autoComplete="name"
          required
          value={nome}
          onChange={(e) => setNome(e.target.value)}
          erro={detalhes.nome_completo}
        />
        <Campo
          rotulo="Email"
          type="email"
          autoComplete="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          erro={detalhes.email}
        />
        <CampoSenha
          rotulo="Senha"
          autoComplete="new-password"
          required
          value={senha}
          onChange={(e) => setSenha(e.target.value)}
          erro={detalhes.senha}
        />
        {social ? (
          <fieldset className="flex flex-col gap-4 border-t border-borda pt-4">
            <legend className="sr-only">{TEXTOS_SOCIAIS.secao}</legend>
            <Campo rotulo={TEXTOS_SOCIAIS.nome} maxLength={50} value={nomeExibicao} onChange={(e) => setNomeExibicao(e.target.value)} erro={detalhes.nome_exibicao} />
            <Campo
              rotulo={TEXTOS_SOCIAIS.arroba}
              maxLength={21}
              autoCapitalize="none"
              spellCheck={false}
              value={arroba}
              onChange={(e) => setArroba(e.target.value)}
              erro={detalhes.arroba}
            />
            <EscolhaDeAudiencia valor={visibilidade} aoEscolher={setVisibilidade} />
          </fieldset>
        ) : null}
        {erroSocial ? (
          <p role="alert" className="text-[14px] text-erro">
            {erroSocial}
          </p>
        ) : null}
        {mensagem ? (
          <p role="alert" className="text-[14px] text-erro">
            {mensagem}
          </p>
        ) : null}
        <Botao type="submit" tamanho="grande" carregando={enviando}>
          Criar conta
        </Botao>
      </form>
    </TelaDeAcesso>
  );
}
