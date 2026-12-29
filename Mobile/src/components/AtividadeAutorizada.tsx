// Atividade autorizada (spec perfil-social, ticket 05): a linha de uma entrada, o bloco do Início e a lista
// paginada do Perfil de visitante. O servidor já filtrou a audiência; aqui só o texto e a navegação.
import { useRouter } from 'expo-router';
import { Text, View } from 'react-native';

import { useAtividadeAutorizada, useSocialLigado } from '@/api/atividade';
import type { EntradaAtividade } from '@/api/tipos';
import { Botao } from '@/components/Botao';
import { FalhaParcial } from '@/components/EstadoTela';
import { TituloSecao } from '@/components/Secao';
import { Toque } from '@/components/Toque';
import { rotaDaMidia } from '@/rotas';
import { nomeDoTipo } from '@dominio/estadoConsumo';
import {
  autorDaEntrada,
  ENTRADAS_NO_INICIO,
  fraseDaAtividade,
  quandoRegistrou,
  TEXTOS_DA_ATIVIDADE,
} from '@dominio/historico';

/** Autor (abre o Perfil), o que fez, o título (abre o Detalhe), o Tipo e quando registrou. */
export function LinhaDaAtividade({ entrada }: { entrada: EntradaAtividade }) {
  const router = useRouter();
  const autor = autorDaEntrada(entrada);
  const arroba = !entrada.proprio && entrada.autor ? entrada.autor.arroba : null;
  return (
    <View className="gap-1 py-2">
      <View className="flex-row flex-wrap items-center gap-x-1">
        {arroba ? (
          <Toque accessibilityRole="link" accessibilityLabel={autor} onPress={() => router.push({ pathname: '/u/[arroba]', params: { arroba } })}>
            <Text className="text-corpo font-bold text-texto-forte">{autor}</Text>
          </Toque>
        ) : (
          <Text className="text-corpo font-bold text-texto-forte">{autor}</Text>
        )}
        <Text className="text-corpo text-texto">· {fraseDaAtividade(entrada)}</Text>
      </View>
      <Toque accessibilityRole="link" accessibilityLabel={entrada.titulo} onPress={() => router.push(rotaDaMidia(entrada.id_midia))}>
        <Text numberOfLines={1} className="text-corpo font-semibold text-texto-forte">
          {entrada.titulo}
        </Text>
      </Toque>
      <View className="flex-row flex-wrap gap-x-3">
        <Text className="text-legenda text-texto-suave">{nomeDoTipo(entrada.tipo_midia)}</Text>
        <Text className="text-legenda text-texto-suave">{quandoRegistrou(entrada.registrado_em)}</Text>
        {entrada.so_voce ? <Text className="text-legenda font-bold text-texto-suave">{TEXTOS_DA_ATIVIDADE.soVoce}</Text> : null}
      </View>
    </View>
  );
}

/** No Início, abaixo de Continuar: as 5 mais recentes de Todos. Falha e vazio ficam aqui dentro. */
export function AtividadeDoInicio() {
  const router = useRouter();
  const ligado = useSocialLigado();
  const atividade = useAtividadeAutorizada(undefined, ligado);
  if (!ligado) return null;

  let conteudo;
  if (atividade.isError) {
    conteudo = (
      <View className="gap-2">
        <Text accessibilityRole="alert" className="text-corpo text-erro">
          {TEXTOS_DA_ATIVIDADE.falhaNoInicio}
        </Text>
        <Botao titulo="Tentar de novo" variante="secundario" onPress={() => atividade.refetch()} />
      </View>
    );
  } else if (!atividade.data) {
    conteudo = <Text className="text-legenda text-texto-suave">Carregando atividade</Text>;
  } else if (!atividade.data.length) {
    conteudo = <Text className="text-corpo text-texto-suave">{TEXTOS_DA_ATIVIDADE.vazioTodos}</Text>;
  } else {
    conteudo = atividade.data
      .slice(0, ENTRADAS_NO_INICIO)
      .map((e) => <LinhaDaAtividade key={e.id_atividade} entrada={e} />);
  }

  return (
    <View accessibilityLabel={TEXTOS_DA_ATIVIDADE.titulo} className="gap-2 px-4">
      <View className="flex-row items-center justify-between gap-3">
        <TituloSecao>{TEXTOS_DA_ATIVIDADE.titulo}</TituloSecao>
        <Toque
          accessibilityRole="link"
          accessibilityLabel={TEXTOS_DA_ATIVIDADE.verTudo}
          onPress={() => router.push({ pathname: '/atividade', params: { escopo: 'todos' } })}
          className="min-h-[44px] justify-center"
        >
          <Text className="text-corpo font-semibold text-marca-texto">{TEXTOS_DA_ATIVIDADE.verTudo}</Text>
        </Toque>
      </View>
      {conteudo}
    </View>
  );
}

/** Depois da Lista no Perfil de visitante: a atividade que o servidor deixa ver, 20 por vez. */
export function AtividadeDoPerfil({ arroba }: { arroba: string }) {
  const atividade = useAtividadeAutorizada(arroba);
  let conteudo;
  if (!atividade.data) {
    conteudo = atividade.isError ? (
      <FalhaParcial erro={atividade.error} tentarDeNovo={() => atividade.refetch()} />
    ) : (
      <Text className="text-legenda text-texto-suave">Carregando atividade</Text>
    );
  } else if (!atividade.data.length) {
    conteudo = <Text className="text-corpo text-texto-suave">{TEXTOS_DA_ATIVIDADE.vazioPerfil}</Text>;
  } else {
    conteudo = (
      <>
        {atividade.data.map((e) => (
          <LinhaDaAtividade key={e.id_atividade} entrada={e} />
        ))}
        {atividade.isFetchNextPageError ? (
          <FalhaParcial erro={atividade.error} tentarDeNovo={() => atividade.fetchNextPage()} />
        ) : atividade.hasNextPage ? (
          <Botao
            titulo="Carregar mais"
            variante="secundario"
            carregando={atividade.isFetchingNextPage}
            onPress={() => atividade.fetchNextPage()}
          />
        ) : null}
      </>
    );
  }
  return (
    <View className="gap-3 rounded-md bg-superficie p-4">
      <TituloSecao>{TEXTOS_DA_ATIVIDADE.titulo}</TituloSecao>
      {conteudo}
    </View>
  );
}
