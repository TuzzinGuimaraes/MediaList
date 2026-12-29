// Atividade: o histórico próprio das mudanças confirmadas na Lista (spec perfil-social, ticket 02),
// 20 por página, aberto pelo Perfil. Só eu, com ocultar; Todos (ticket 05, `?escopo=todos`, o "Ver toda a
// atividade" do Início) junta a de quem a pessoa segue. Entrada que só o dono vê fica marcada "Só você".
import { Redirect, useLocalSearchParams, useRouter } from 'expo-router';
import { ActivityIndicator, FlatList, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { useAlternarOculta, useAtividadeAutorizada, useHistorico } from '@/api/atividade';
import { mensagemDeErro } from '@/api/erros';
import type { EntradaHistorico } from '@/api/tipos';
import { useSessao } from '@/auth/SessaoContext';
import { LinhaDaAtividade } from '@/components/AtividadeAutorizada';
import { Botao } from '@/components/Botao';
import { Carregando, Falha, FalhaParcial, Vazio } from '@/components/EstadoTela';
import { Toque } from '@/components/Toque';
import { Voltar } from '@/components/TopoDetalhe';
import { rotaDaMidia } from '@/rotas';
import { useCores } from '@/tema/TemaContext';
import { fraseDaAtividade, quandoRegistrou, TEXTOS_DA_ATIVIDADE } from '@dominio/historico';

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

type Consulta = ReturnType<typeof useHistorico> | ReturnType<typeof useAtividadeAutorizada>;

/** Carregando, erro, vazio ou a lista com "Carregar mais". */
function Paginas<T extends { id_atividade: string }>({
  consulta,
  itens,
  vazio,
  renderizar,
}: {
  consulta: Consulta;
  itens: T[] | undefined;
  vazio: string;
  renderizar(item: T): React.ReactElement;
}) {
  const cores = useCores();
  if (!itens) {
    return consulta.isError ? (
      <Falha erro={consulta.error} tentarDeNovo={() => consulta.refetch()} />
    ) : (
      <Carregando rotulo="Carregando atividade" />
    );
  }
  if (!itens.length) return <Vazio mensagem={vazio} />;
  return (
    <FlatList
      accessibilityLabel="Atividade"
      data={itens}
      keyExtractor={(e) => e.id_atividade}
      renderItem={({ item }) => renderizar(item)}
      ItemSeparatorComponent={() => <View className="h-px bg-borda" />}
      contentContainerClassName="px-4 pb-10"
      ListFooterComponent={
        consulta.isFetchingNextPage ? (
          <ActivityIndicator color={cores['marca-texto']} />
        ) : consulta.isFetchNextPageError ? (
          <FalhaParcial erro={consulta.error} tentarDeNovo={() => consulta.fetchNextPage()} />
        ) : consulta.hasNextPage ? (
          <Botao titulo="Carregar mais" variante="secundario" onPress={() => consulta.fetchNextPage()} />
        ) : undefined
      }
    />
  );
}

function SoEu() {
  const historico = useHistorico();
  return (
    <Paginas
      consulta={historico}
      itens={historico.data}
      vazio="Nenhuma atividade ainda. Suas próximas mudanças na Lista aparecem aqui."
      renderizar={(e) => <Entrada entrada={e} />}
    />
  );
}

function Todos() {
  const todos = useAtividadeAutorizada();
  return (
    <Paginas
      consulta={todos}
      itens={todos.data}
      vazio={TEXTOS_DA_ATIVIDADE.vazioTodos}
      renderizar={(e) => <LinhaDaAtividade entrada={e} />}
    />
  );
}

function Atividade() {
  const router = useRouter();
  const { escopo } = useLocalSearchParams<{ escopo?: string }>();
  const todos = escopo === 'todos';
  const voltar = () => (router.canGoBack() ? router.back() : router.replace('/perfil'));

  return (
    <SafeAreaView edges={['top']} className="flex-1 bg-fundo">
      <Voltar aoVoltar={voltar} />
      <View className="gap-2 border-b border-borda px-4 pb-3">
        <Text accessibilityRole="header" className="text-titulo-secao font-bold text-texto-forte">
          {TEXTOS_DA_ATIVIDADE.titulo}
        </Text>
        <View className="flex-row gap-2">
          {([[true, TEXTOS_DA_ATIVIDADE.todos], [false, TEXTOS_DA_ATIVIDADE.soEu]] as const).map(([deTodos, rotulo]) => (
            <Toque
              key={rotulo}
              accessibilityRole="tab"
              accessibilityLabel={rotulo}
              accessibilityState={{ selected: deTodos === todos }}
              onPress={() => router.setParams({ escopo: deTodos ? 'todos' : undefined })}
              className={`min-h-[44px] justify-center rounded-full px-4 ${deTodos === todos ? 'bg-marca' : 'bg-superficie-alta'}`}
            >
              <Text className={`text-legenda font-bold ${deTodos === todos ? 'text-sobre-marca' : 'text-texto-forte'}`}>
                {rotulo}
              </Text>
            </Toque>
          ))}
        </View>
        <Text className="text-legenda text-texto-suave">
          {todos
            ? 'Suas mudanças e as de quem você segue, pela hora em que foram registradas.'
            : 'Mudanças que você confirmou na Lista, pela hora em que foram registradas.'}
        </Text>
      </View>
      {todos ? <Todos /> : <SoEu />}
    </SafeAreaView>
  );
}
