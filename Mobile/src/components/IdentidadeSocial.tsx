// Perfil social no Perfil próprio (spec perfil-social, ticket 01): sem identidade, a adesão (nome, @ e
// audiência); com ela, o @ e o link, o nome editável, a busca de pessoas pelo @ e a Privacidade (ticket 04).
import { Link } from 'expo-router';
import { useState } from 'react';
import { Pressable, Text, View } from 'react-native';

import { mensagemDeErro } from '@/api/erros';
import { useBuscaDePessoas, useGravarIdentidade, useIdentidade } from '@/api/social';
import type { Identidade } from '@/api/tipos';
import {
  AUDIENCIAS,
  caminhoDoPerfil,
  corpoDaIdentidade,
  type FormularioIdentidade,
  normalizarArroba,
  prefixoDaBusca,
  rotuloDaVisibilidade,
  TEXTOS_SOCIAIS,
  validarIdentidade,
  type Visibilidade,
} from '@dominio/social';

import { Botao } from './Botao';
import { Campo } from './Campo';
import { Carregando, FalhaParcial } from './EstadoTela';
import { Privacidade } from './PrivacidadeSocial';
import { Secao } from './Secao';
import { useValorAtrasado } from './useValorAtrasado';

/** Quem vê a Lista: Público e Privado lado a lado, cada um com a explicação da audiência. */
export function EscolhaDeAudiencia({ valor, escolher }: { valor: Visibilidade; escolher(v: Visibilidade): void }) {
  return (
    <View accessibilityRole="radiogroup" accessibilityLabel={TEXTOS_SOCIAIS.audiencia} className="gap-2">
      <Text className="text-legenda text-texto-suave">{TEXTOS_SOCIAIS.audiencia}</Text>
      {AUDIENCIAS.map((a) => {
        const ativo = valor === a.valor;
        return (
          <Pressable
            key={a.valor}
            accessibilityRole="radio"
            accessibilityLabel={a.titulo}
            accessibilityHint={a.descricao}
            accessibilityState={{ checked: ativo }}
            onPress={() => escolher(a.valor)}
            className={`min-h-[44px] gap-1 rounded-md border p-3 ${ativo ? 'border-marca-texto bg-superficie-alta' : 'border-borda'}`}
          >
            <Text className={`text-corpo font-semibold ${ativo ? 'text-marca-texto' : 'text-texto-forte'}`}>{a.titulo}</Text>
            <Text className="text-legenda text-texto-suave">{a.descricao}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

/** A seção inteira; o Perfil só a mostra com o social ligado no servidor (`useSocialAtivo`). */
export function IdentidadeSocial() {
  return (
    <Secao titulo={TEXTOS_SOCIAIS.secao}>
      <Conteudo />
    </Secao>
  );
}

function Conteudo() {
  const identidade = useIdentidade();
  if (identidade.isError) return <FalhaParcial erro={identidade.error} tentarDeNovo={() => identidade.refetch()} />;
  if (identidade.data === undefined) return <Carregando />;
  return identidade.data ? <ComIdentidade identidade={identidade.data} /> : <Adesao />;
}

function Erro({ texto }: { texto: string | null }) {
  return texto ? (
    <Text accessibilityRole="alert" className="text-corpo text-erro">
      {texto}
    </Text>
  ) : null;
}

function Adesao() {
  const aderir = useGravarIdentidade('POST');
  // Conta existente: Privado pré-selecionado; Público é escolha expressa (Q248).
  const [form, setForm] = useState<FormularioIdentidade>({ nome: '', arroba: '', visibilidade: 'privado' });
  const [erro, setErro] = useState<string | null>(null);

  function enviar() {
    const invalido = validarIdentidade(form);
    setErro(invalido);
    if (!invalido) aderir.mutate(corpoDaIdentidade(form), { onError: (e) => setErro(mensagemDeErro(e)) });
  }

  return (
    <View className="gap-3">
      <Text className="text-corpo text-texto-suave">{TEXTOS_SOCIAIS.convite}</Text>
      <Campo rotulo={TEXTOS_SOCIAIS.nome} value={form.nome} maxLength={50} onChangeText={(nome) => setForm({ ...form, nome })} />
      <Campo
        rotulo={TEXTOS_SOCIAIS.arroba}
        value={form.arroba}
        maxLength={21}
        autoCapitalize="none"
        autoCorrect={false}
        onChangeText={(arroba) => setForm({ ...form, arroba })}
      />
      <EscolhaDeAudiencia valor={form.visibilidade} escolher={(visibilidade) => setForm({ ...form, visibilidade })} />
      <Erro texto={erro} />
      <Botao titulo={TEXTOS_SOCIAIS.confirmar} onPress={enviar} carregando={aderir.isPending} />
    </View>
  );
}

function ComIdentidade({ identidade }: { identidade: Identidade }) {
  const renomear = useGravarIdentidade('PATCH');
  const [nome, setNome] = useState(identidade.nome_exibicao);

  return (
    <View className="gap-3">
      <View className="flex-row flex-wrap gap-x-3">
        <Text className="text-corpo font-semibold text-texto-forte">@{identidade.arroba}</Text>
        <Text className="text-corpo text-texto-suave">{rotuloDaVisibilidade(identidade.visibilidade)}</Text>
      </View>
      <Link
        href={{ pathname: '/u/[arroba]', params: { arroba: identidade.arroba } }}
        accessibilityLabel={`${TEXTOS_SOCIAIS.link}: ${caminhoDoPerfil(identidade.arroba)}`}
        className="text-corpo text-marca-texto"
      >
        {`${TEXTOS_SOCIAIS.link}: ${caminhoDoPerfil(identidade.arroba)}`}
      </Link>
      <Campo rotulo={TEXTOS_SOCIAIS.nome} value={nome} maxLength={50} onChangeText={setNome} />
      <Erro texto={renomear.isError ? mensagemDeErro(renomear.error) : null} />
      <Botao
        titulo={TEXTOS_SOCIAIS.salvarNome}
        variante="secundario"
        carregando={renomear.isPending}
        onPress={() => {
          if (nome.trim() && nome.trim() !== identidade.nome_exibicao) renomear.mutate({ nome_exibicao: nome.trim() });
        }}
      />
      <BuscaDePessoas />
      <Privacidade identidade={identidade} />
    </View>
  );
}

function BuscaDePessoas() {
  const [texto, setTexto] = useState('');
  const digitado = useValorAtrasado(normalizarArroba(texto), 250);
  const prefixo = prefixoDaBusca(digitado);
  // Fora do alfabeto do @ o servidor responde 400: nem pergunta, ninguém tem esse @.
  const invalido = prefixo === null && digitado !== '';
  const busca = useBuscaDePessoas(prefixo);

  return (
    <View className="gap-2">
      <Campo rotulo={TEXTOS_SOCIAIS.buscarRotulo} value={texto} autoCapitalize="none" autoCorrect={false} onChangeText={setTexto} />
      {busca.isError ? <FalhaParcial erro={busca.error} tentarDeNovo={() => busca.refetch()} /> : null}
      {busca.data && !invalido ? (
        busca.data.length ? (
          busca.data.map((u) => (
            <Link
              key={u.arroba}
              href={{ pathname: '/u/[arroba]', params: { arroba: u.arroba } }}
              accessibilityLabel={`${u.nome_exibicao}, @${u.arroba}, ${rotuloDaVisibilidade(u.visibilidade)}`}
              className="min-h-[44px] py-2 text-corpo text-texto-forte"
            >
              {`${u.nome_exibicao}  @${u.arroba} · ${rotuloDaVisibilidade(u.visibilidade)}`}
            </Link>
          ))
        ) : (
          <Text className="text-corpo text-texto-suave">{TEXTOS_SOCIAIS.semResultado}</Text>
        )
      ) : invalido ? (
        <Text className="text-corpo text-texto-suave">{TEXTOS_SOCIAIS.semResultado}</Text>
      ) : null}
    </View>
  );
}
