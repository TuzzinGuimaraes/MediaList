import { type Href, useLocalSearchParams, useRouter } from 'expo-router';
import { FlatList, Pressable, RefreshControl, Text, View } from 'react-native';

import { ErroApi, mensagemDeErro } from '@/api/erros';
import { useMarcarTodasLidas, useNoticias, useNotificacoes } from '@/api/noticias';
import { useDecidirPedido, usePedidos } from '@/api/social';
import type { Notificacao, Pedido } from '@/api/tipos';
import { Botao } from '@/components/Botao';
import { CartaoNoticia } from '@/components/CartaoNoticia';
import { Carregando, Falha, Vazio } from '@/components/EstadoTela';
import { useAtualizar } from '@/components/useAtualizar';
import { rotaDaMidia, rotaDaNoticia } from '@/rotas';
import { formatarData } from '@dominio/datas';
import { TEXTOS_SOCIAIS } from '@dominio/social';

type SubAba = 'noticias' | 'notificacoes';

const subAbas: { chave: SubAba; titulo: string }[] = [
  { chave: 'noticias', titulo: 'Notícias' },
  { chave: 'notificacoes', titulo: 'Notificações' },
];

function ListaNoticias() {
  const noticias = useNoticias();
  const atualizar = useAtualizar(noticias);
  if (noticias.isError && !noticias.data) {
    return <Falha erro={noticias.error} tentarDeNovo={() => noticias.refetch()} />;
  }
  if (!noticias.data) return <Carregando />;
  return (
    <FlatList
      data={noticias.data}
      keyExtractor={(n) => n.id_noticia}
      renderItem={({ item }) => <CartaoNoticia noticia={item} />}
      contentContainerClassName="flex-grow gap-4 p-4"
      refreshControl={<RefreshControl {...atualizar} />}
      ListEmptyComponent={<Vazio mensagem="Nenhuma notícia disponível no momento." />}
    />
  );
}

function ItemNotificacao({ notificacao }: { notificacao: Notificacao }) {
  const router = useRouter();
  const { id_noticia, id_midia } = notificacao;
  const classe = `flex-row gap-3 rounded-md p-4 ${notificacao.lida ? 'bg-superficie' : 'bg-superficie-alta'}`;
  const conteudo = (
    <>
      {notificacao.lida ? (
        <View className="mt-[6px] h-2 w-2" />
      ) : (
        <View accessible accessibilityLabel="Não lida" className="mt-[6px] h-2 w-2 rounded-full bg-marca" />
      )}
      <View className="flex-1 gap-1">
        <Text className="text-legenda text-texto-suave">
          {notificacao.origem === 'noticia' ? 'Notícia' : notificacao.midia_nome} ·{' '}
          {formatarData(notificacao.data_criacao)}
        </Text>
        <Text className="text-corpo font-semibold text-texto-forte">{notificacao.titulo}</Text>
        <Text className="text-corpo text-texto">{notificacao.mensagem}</Text>
      </View>
    </>
  );
  // A de Notícia abre a Notícia; a de Atualização abre a Mídia.
  const destino: Href | null = id_noticia ? rotaDaNoticia(id_noticia) : id_midia ? rotaDaMidia(id_midia) : null;
  if (destino) {
    return (
      <Pressable
        accessibilityRole="link"
        accessibilityLabel={`${notificacao.titulo}, ${id_noticia ? 'Notícia' : notificacao.midia_nome}${notificacao.lida ? '' : ', não lida'}`}
        onPress={() => router.push(destino)}
        className={classe}
      >
        {conteudo}
      </Pressable>
    );
  }
  return <View className={classe}>{conteudo}</View>;
}

/** Um pedido para seguir (ticket 03): quem pediu e Aceitar/Recusar, pendentes durante a ação. O que já
 *  não está pendente troca os botões pelo aviso. Não é Notificação: marcar lidas não o toca. */
function LinhaPedido({ pedido }: { pedido: Pedido }) {
  const router = useRouter();
  const decidir = useDecidirPedido(pedido.arroba);
  const naoPendente = decidir.error instanceof ErroApi && decidir.error.status === 404;
  const decidirSeLivre = (decisao: 'aceitar' | 'recusar') => {
    if (!decidir.isPending) decidir.mutate(decisao);
  };
  return (
    <View className="gap-3 rounded-md bg-superficie-alta p-4">
      <Pressable
        accessibilityRole="link"
        accessibilityLabel={`${pedido.nome_exibicao}, @${pedido.arroba}`}
        onPress={() => router.push({ pathname: '/u/[arroba]', params: { arroba: pedido.arroba } })}
        className="min-h-[44px] justify-center"
      >
        <Text className="text-corpo font-semibold text-texto-forte">{pedido.nome_exibicao}</Text>
        <Text className="text-legenda text-texto-suave">@{pedido.arroba}</Text>
      </Pressable>
      {naoPendente ? (
        <Text accessibilityRole="alert" className="text-corpo text-texto-suave">
          {TEXTOS_SOCIAIS.naoPendente}
        </Text>
      ) : (
        <View className="flex-row gap-2">
          <View className="flex-1">
            <Botao
              titulo={TEXTOS_SOCIAIS.aceitar}
              rotulo={`${TEXTOS_SOCIAIS.aceitar} ${pedido.nome_exibicao}`}
              carregando={decidir.isPending && decidir.variables === 'aceitar'}
              onPress={() => decidirSeLivre('aceitar')}
            />
          </View>
          <View className="flex-1">
            <Botao
              titulo={TEXTOS_SOCIAIS.recusar}
              rotulo={`${TEXTOS_SOCIAIS.recusar} ${pedido.nome_exibicao}`}
              variante="secundario"
              carregando={decidir.isPending && decidir.variables === 'recusar'}
              onPress={() => decidirSeLivre('recusar')}
            />
          </View>
        </View>
      )}
      {decidir.isError && !naoPendente ? (
        <Text accessibilityRole="alert" className="text-corpo text-erro">
          {mensagemDeErro(decidir.error)}
        </Text>
      ) : null}
    </View>
  );
}

function ListaNotificacoes() {
  const notificacoes = useNotificacoes();
  const pedidos = usePedidos().data ?? [];
  const marcar = useMarcarTodasLidas();
  const atualizar = useAtualizar(notificacoes);
  if (notificacoes.isError && !notificacoes.data) {
    return <Falha erro={notificacoes.error} tentarDeNovo={() => notificacoes.refetch()} />;
  }
  if (!notificacoes.data) return <Carregando />;
  const temNaoLidas = notificacoes.data.some((n) => !n.lida);
  return (
    <FlatList
      data={notificacoes.data}
      testID="lista-notificacoes"
      keyExtractor={(n, i) => `${n.id_noticia ?? n.id_midia}-${n.data_criacao}-${i}`}
      renderItem={({ item }) => <ItemNotificacao notificacao={item} />}
      contentContainerClassName="flex-grow gap-3 p-4"
      refreshControl={<RefreshControl {...atualizar} />}
      ListHeaderComponent={
        pedidos.length || temNaoLidas ? (
          <View className="gap-3">
            {pedidos.length ? (
              <View className="gap-2">
                <Text accessibilityRole="header" className="text-corpo font-semibold text-texto-suave">
                  {TEXTOS_SOCIAIS.pedidos}
                </Text>
                {pedidos.map((p) => (
                  <LinhaPedido key={p.arroba} pedido={p} />
                ))}
              </View>
            ) : null}
            {temNaoLidas ? (
              <Botao
                titulo="Marcar todas como lidas"
                variante="secundario"
                carregando={marcar.isPending}
                onPress={() => marcar.mutate()}
              />
            ) : null}
            {marcar.isError ? (
              <Text accessibilityRole="alert" className="text-center text-corpo text-texto-suave">
                Não deu para marcar como lidas. Tente de novo.
              </Text>
            ) : null}
          </View>
        ) : undefined
      }
      ListEmptyComponent={<Vazio mensagem="Nenhuma notificação por aqui." />}
    />
  );
}

export default function Noticias() {
  // A sub-aba vem da rota, para o aviso de vários episódios abrir direto as Notificações.
  const { aba: param } = useLocalSearchParams<{ aba?: string }>();
  const router = useRouter();
  const atual: SubAba = param === 'notificacoes' ? 'notificacoes' : 'noticias';
  return (
    <View className="flex-1 bg-fundo">
      <View accessibilityRole="tablist" className="flex-row border-b border-borda">
        {subAbas.map((aba) => {
          const selecionada = aba.chave === atual;
          return (
            <Pressable
              key={aba.chave}
              accessibilityRole="tab"
              accessibilityLabel={aba.titulo}
              accessibilityState={{ selected: selecionada }}
              onPress={() => router.setParams({ aba: aba.chave })}
              className={`flex-1 items-center border-b-2 py-3 ${
                selecionada ? 'border-marca-texto' : 'border-transparent'
              }`}
            >
              <Text className={`text-corpo ${selecionada ? 'font-semibold text-texto-forte' : 'text-texto-suave'}`}>
                {aba.titulo}
              </Text>
            </Pressable>
          );
        })}
      </View>
      {atual === 'noticias' ? <ListaNoticias /> : <ListaNotificacoes />}
    </View>
  );
}
