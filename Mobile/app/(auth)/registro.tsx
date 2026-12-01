import { Link, useLocalSearchParams } from 'expo-router';
import { useRef, useState } from 'react';
import { Text, type TextInputInstance } from 'react-native';

import { mensagemDeErro } from '@/api/erros';
import { useSessao } from '@/auth/SessaoContext';
import { Botao } from '@/components/Botao';
import { Campo, CampoSenha, type CampoSenhaRef } from '@/components/Campo';
import { EscolhaDeAudiencia } from '@/components/IdentidadeSocial';
import { useSocialNoCadastro } from '@/api/social';
import { TelaFormulario } from '@/components/Tela';
import { type FormularioRegistro, validarRegistro } from '@dominio/conta';
import { corpoDaIdentidade, TEXTOS_SOCIAIS, validarIdentidade, type Visibilidade } from '@dominio/social';

const textos = {
  titulo: 'Criar conta',
  nome: 'Nome',
  email: 'Email',
  senha: 'Senha',
  confirmacao: 'Confirmar senha',
  criar: 'Criar conta',
  temConta: 'Já tem conta? Entrar',
};

export default function Registro() {
  const { registrar } = useSessao();
  const { voltar } = useLocalSearchParams<{ voltar?: string }>();
  const social = useSocialNoCadastro();
  const [nomeExibicao, setNomeExibicao] = useState('');
  const [arroba, setArroba] = useState('');
  // Público pré-selecionado no cadastro novo (Q248); Privado ao lado, com a mesma explicação.
  const [visibilidade, setVisibilidade] = useState<Visibilidade>('publico');
  const [form, setForm] = useState<FormularioRegistro>({
    nome: '',
    email: '',
    senha: '',
    confirmacao: '',
  });
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const campoEmail = useRef<TextInputInstance>(null);
  const campoSenha = useRef<CampoSenhaRef>(null);
  const campoConfirmacao = useRef<CampoSenhaRef>(null);

  const campo = (chave: keyof FormularioRegistro) => (valor: string) =>
    setForm((atual) => ({ ...atual, [chave]: valor }));

  async function enviar() {
    campoSenha.current?.ocultar();
    campoConfirmacao.current?.ocultar();
    const identidade = { nome: nomeExibicao, arroba, visibilidade };
    const invalido = validarRegistro(form) ?? (social ? validarIdentidade(identidade) : null);
    if (invalido) return setErro(invalido);
    setErro(null);
    setEnviando(true);
    try {
      await registrar({
        nome_completo: form.nome.trim(),
        email: form.email.trim(),
        senha: form.senha,
        ...(social ? corpoDaIdentidade(identidade) : {}),
      });
    } catch (e) {
      setErro(mensagemDeErro(e));
      setEnviando(false);
    }
  }

  return (
    <TelaFormulario>
      <Text className="text-titulo-tela font-bold text-texto-forte">{textos.titulo}</Text>
      <Campo
        rotulo={textos.nome}
        value={form.nome}
        onChangeText={campo('nome')}
        autoComplete="name"
        returnKeyType="next"
        submitBehavior="submit"
        onSubmitEditing={() => campoEmail.current?.focus()}
      />
      <Campo
        ref={campoEmail}
        rotulo={textos.email}
        value={form.email}
        onChangeText={campo('email')}
        autoCapitalize="none"
        autoComplete="email"
        keyboardType="email-address"
        returnKeyType="next"
        submitBehavior="submit"
        onSubmitEditing={() => campoSenha.current?.focus()}
      />
      <CampoSenha
        ref={campoSenha}
        rotulo={textos.senha}
        value={form.senha}
        onChangeText={campo('senha')}
        autoComplete="new-password"
        returnKeyType="next"
        submitBehavior="submit"
        onSubmitEditing={() => campoConfirmacao.current?.focus()}
      />
      <CampoSenha
        ref={campoConfirmacao}
        rotulo={textos.confirmacao}
        value={form.confirmacao}
        onChangeText={campo('confirmacao')}
        autoComplete="new-password"
        returnKeyType="go"
        onSubmitEditing={enviar}
      />
      {social ? (
        <>
          <Campo rotulo={TEXTOS_SOCIAIS.nome} value={nomeExibicao} maxLength={50} onChangeText={setNomeExibicao} />
          <Campo
            rotulo={TEXTOS_SOCIAIS.arroba}
            value={arroba}
            maxLength={21}
            autoCapitalize="none"
            autoCorrect={false}
            onChangeText={setArroba}
          />
          <EscolhaDeAudiencia valor={visibilidade} escolher={setVisibilidade} />
        </>
      ) : null}
      {erro ? (
        <Text accessibilityRole="alert" className="text-corpo text-erro">
          {erro}
        </Text>
      ) : null}
      <Botao titulo={textos.criar} onPress={enviar} carregando={enviando} />
      <Link href={{ pathname: '/login', params: voltar ? { voltar } : {} }} replace className="text-center text-corpo text-marca-texto">
        {textos.temConta}
      </Link>
    </TelaFormulario>
  );
}
