// Atividade: o histórico próprio das mudanças confirmadas na Lista (spec perfil-social, ticket 02),
// 20 por página, aberto pelo Perfil. Só eu; Todos chega com o Início social. Entrada oculta fica
// marcada "Só você".
import { Redirect, useRouter } from 'expo-router';
import { ActivityIndicator, FlatList, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { useAlternarOculta, useHistorico } from '@/api/atividade';
import { mensagemDeErro } from '@/api/erros';
import type { EntradaHistorico } from '@/api/tipos';
import { useSessao } from '@/auth/SessaoContext';
import { Botao } from '@/components/Botao';
import { Carregando, Falha, FalhaParcial, Vazio } from '@/components/EstadoTela';
import { Toque } from '@/components/Toque';
import { Voltar } from '@/components/TopoDetalhe';
import { rotaDaMidia } from '@/rotas';
import { useCores } from '@/tema/TemaContext';
import { fraseDaAtividade, quandoRegistrou } from '@dominio/historico';

/** Fora das abas, a tela precisa do próprio guard: um deep link pode abrir sem sessão. */
export default function TelaAtividade() {
  const { sessao } = useSessao();
  if (sessao.estado === 'carregando') return <Carregando />;
  if (sessao.estado === 'anonima') return <Redirect href="/login" />;
  if (sessao.estado === 'troca_de_senha') return <Redirect href="/definir-senha" />;
  return <Atividade />;
}

function Entrada({ entrada }: { entrada: EntradaHistorico }) {
  const router = useRouter();
  const alternar = useAlternarOculta(entrada);
  const frase = fraseDaAtividade(entrada);
  const acao = entrada.oculta ? 'Mostrar' : 'Ocultar';
  return (
    <View className="flex-row items-start gap-3 py-3">
      <View className="flex-1 gap-1">
        <Toque
          accessibilityRole="link"
          accessibilityLabel={entrada.titulo}
          onPress={() => router.push(rotaDaMidia(entrada.id_midia))}
        >
          <Text className="text-corpo font-bold text-texto-forte" numberOfLines={1}>
            {entrada.titulo}
          </Text>
        </Toque>
        <Text className="text-corpo text-texto">{frase}</Text>
        <View className="flex-row flex-wrap gap-x-3">
          <Text className="text-legenda text-texto-suave">{quandoRegistrou(entrada.registrado_em)}</Text>
          {entrada.oculta ? <Text className="text-legenda font-bold text-texto-suave">Só você</Text> : null}
        </View>
        {alternar.isError ? (
          <Text accessibilityRole="alert" className="text-legenda text-erro">
            {mensagemDeErro(alternar.error)}
          </Text>
        ) : null}
      </View>
      <Toque
        accessibilityRole="button"
        accessibilityLabel={`${acao}: ${entrada.titulo}, ${frase}`}
        accessibilityState={{ busy: alternar.isPending, disabled: alternar.isPending }}
        disabled={alternar.isPending}
        onPress={() => alternar.mutate()}
        className="min-h-[44px] justify-center rounded-md px-3"
      >
        <Text className="text-corpo font-semibold text-texto-suave">{acao}</Text>
      </Toque>
    </View>
  );
}

function Atividade() {
  const router = useRouter();
  const cores = useCores();
  const historico = useHistorico();
  const voltar = () => (router.canGoBack() ? router.back() : router.replace('/perfil'));

  const corpo = () => {
    if (!historico.data) {
      return historico.isError ? (
        <Falha erro={historico.error} tentarDeNovo={() => historico.refetch()} />
      ) : (
        <Carregando rotulo="Carregando atividade" />
      );
    }
    if (!historico.data.length) {
      return <Vazio mensagem="Nenhuma atividade ainda. Suas próximas mudanças na Lista aparecem aqui." />;
    }
    return (
      <FlatList
        accessibilityLabel="Atividade"
        data={historico.data}
        keyExtractor={(e) => e.id_atividade}
        renderItem={({ item }) => <Entrada entrada={item} />}
        ItemSeparatorComponent={() => <View className="h-px bg-borda" />}
        contentContainerClassName="px-4 pb-10"
        ListFooterComponent={
          historico.isFetchingNextPage ? (
            <ActivityIndicator color={cores['marca-texto']} />
          ) : historico.isFetchNextPageError ? (
            <FalhaParcial erro={historico.error} tentarDeNovo={() => historico.fetchNextPage()} />
          ) : historico.hasNextPage ? (
            <Botao titulo="Carregar mais" variante="secundario" onPress={() => historico.fetchNextPage()} />
          ) : undefined
        }
      />
    );
  };

  return (
    <SafeAreaView edges={['top']} className="flex-1 bg-fundo">
      <Voltar aoVoltar={voltar} />
      <View className="gap-2 border-b border-borda px-4 pb-3">
        <Text accessibilityRole="header" className="text-titulo-secao font-bold text-texto-forte">
          Atividade
        </Text>
        <Text className="self-start rounded-full bg-marca px-3 py-1 text-legenda font-bold text-sobre-marca">Só eu</Text>
        <Text className="text-legenda text-texto-suave">
          Mudanças que você confirmou na Lista, pela hora em que foram registradas.
        </Text>
      </View>
      {corpo()}
    </SafeAreaView>
  );
}
