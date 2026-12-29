// Perfil de visitante (spec perfil-social, tickets 01, 03 e 04): identidade mínima e a ação contextual sempre;
// a Lista visível só quando o servidor a manda, e depois dela a atividade (ticket 05). O @ próprio abre o Perfil próprio. Bloquear (com confirmação)
// troca a tela pelo aviso: o perfil bloqueado responde como inexistente.
import { Image } from 'expo-image';
import { Redirect, useLocalSearchParams, useRouter } from 'expo-router';
import { useState } from 'react';
import { Pressable, ScrollView, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { ErroApi, mensagemDeErro } from '@/api/erros';
import { useBloquear, usePerfilVisitado, useRelacao } from '@/api/social';
import type { ItemVisivel, RespostaPerfilVisitado } from '@/api/tipos';
import { useSessao } from '@/auth/SessaoContext';
import { AtividadeDoPerfil } from '@/components/AtividadeAutorizada';
import { BottomSheet } from '@/components/BottomSheet';
import { Botao } from '@/components/Botao';
import { Carregando, Falha, Vazio } from '@/components/EstadoTela';
import { Secao } from '@/components/Secao';
import { Voltar } from '@/components/TopoDetalhe';
import { rotaDaMidia } from '@/rotas';
import { nomeDoTipo } from '@dominio/estadoConsumo';
import {
  acaoDoPerfil,
  caminhoDoPerfil,
  resumoDoItemVisivel,
  rotuloDaVisibilidade,
  TEXTOS_SOCIAIS,
  textoDoBloqueado,
  tituloDoBloqueio,
} from '@dominio/social';

/** Fora das abas, a tela precisa do próprio guard: o link abre sem sessão, e o login volta para cá. */
export default function TelaPerfilVisitante() {
  const { sessao } = useSessao();
  const { arroba } = useLocalSearchParams<{ arroba: string }>();
  if (sessao.estado === 'carregando') return <Carregando />;
  if (sessao.estado === 'anonima') {
    return <Redirect href={{ pathname: '/login', params: { voltar: caminhoDoPerfil(arroba) } }} />;
  }
  if (sessao.estado === 'troca_de_senha') return <Redirect href="/definir-senha" />;
  return <PerfilVisitante arroba={arroba} />;
}

function PerfilVisitante({ arroba }: { arroba: string }) {
  const router = useRouter();
  const [bloqueado, setBloqueado] = useState<string | null>(null);
  const consulta = usePerfilVisitado(arroba, bloqueado !== arroba);
  const voltar = () => (router.canGoBack() ? router.back() : router.replace('/'));

  let corpo;
  if (bloqueado === arroba) {
    corpo = (
      <Text accessibilityLiveRegion="polite" className="p-6 text-corpo text-texto-forte">
        {textoDoBloqueado(arroba)}
      </Text>
    );
  } else if (consulta.isError) {
    corpo =
      consulta.error instanceof ErroApi && consulta.error.status === 404 ? (
        <View className="gap-2 p-6">
          <Text accessibilityRole="header" className="text-titulo-tela font-bold text-texto-forte">
            {TEXTOS_SOCIAIS.naoEncontrado}
          </Text>
          <Text className="text-corpo text-texto-suave">{TEXTOS_SOCIAIS.naoEncontradoTexto}</Text>
        </View>
      ) : (
        <Falha erro={consulta.error} tentarDeNovo={() => consulta.refetch()} />
      );
  } else if (!consulta.data) {
    corpo = <Carregando />;
  } else if (consulta.data.perfil.proprio) {
    return <Redirect href="/perfil" />;
  } else {
    const { perfil, lista } = consulta.data;
    corpo = (
      <ScrollView contentContainerClassName="gap-6 p-6">
        <View className="gap-1">
          <Text accessibilityRole="header" className="text-titulo-tela font-bold text-texto-forte">
            {perfil.nome_exibicao}
          </Text>
          <Text className="text-corpo text-texto-suave">
            @{perfil.arroba} · {rotuloDaVisibilidade(perfil.visibilidade)}
          </Text>
          <AcaoDoPerfil perfil={perfil} aoBloquear={() => setBloqueado(perfil.arroba)} />
        </View>
        {lista === null ? (
          <Secao titulo={TEXTOS_SOCIAIS.privado}>
            <Text className="text-corpo text-texto-suave">{TEXTOS_SOCIAIS.privadoTexto}</Text>
          </Secao>
        ) : (
          <Secao titulo={TEXTOS_SOCIAIS.lista}>
            {lista.length ? lista.map((item) => <LinhaVisivel key={item.id_midia} item={item} />) : <Vazio mensagem={TEXTOS_SOCIAIS.listaVazia} />}
          </Secao>
        )}
        {lista === null ? null : <AtividadeDoPerfil arroba={perfil.arroba} />}
      </ScrollView>
    );
  }

  return (
    <SafeAreaView edges={['top']} className="flex-1 bg-fundo">
      <Voltar aoVoltar={voltar} />
      {corpo}
    </SafeAreaView>
  );
}

/** Seguir (público) ou Solicitar (privado); Solicitado com Cancelar pedido; Seguindo com Deixar de seguir.
 *  Bloquear sempre, com confirmação. */
function AcaoDoPerfil({ perfil, aoBloquear }: { perfil: RespostaPerfilVisitado['perfil']; aoBloquear(): void }) {
  const { seguir, cancelar, deixar } = useRelacao(perfil.arroba);
  const bloquear = useBloquear(perfil.arroba);
  const [confirmarBloqueio, setConfirmarBloqueio] = useState(false);
  const falha = seguir.error ?? cancelar.error ?? deixar.error;
  const texto = acaoDoPerfil(perfil.relacao, perfil.visibilidade);
  return (
    <View className="mt-2 gap-2">
      {perfil.relacao === 'nenhuma' ? (
        <Botao
          titulo={texto}
          carregando={seguir.isPending}
          onPress={() => {
            cancelar.reset();
            seguir.mutate();
          }}
        />
      ) : (
        <Text accessibilityLiveRegion="polite" className="text-corpo font-semibold text-texto-forte">
          {texto}
        </Text>
      )}
      {perfil.relacao === 'solicitado' ? (
        <Botao
          titulo={TEXTOS_SOCIAIS.cancelarPedido}
          variante="secundario"
          carregando={cancelar.isPending}
          onPress={() => {
            seguir.reset();
            cancelar.mutate();
          }}
        />
      ) : null}
      {perfil.relacao === 'seguindo' ? (
        <Botao
          titulo={TEXTOS_SOCIAIS.deixarDeSeguir}
          variante="secundario"
          carregando={deixar.isPending}
          onPress={() => deixar.mutate()}
        />
      ) : null}
      <Botao titulo={TEXTOS_SOCIAIS.bloquear} variante="secundario" onPress={() => setConfirmarBloqueio(true)} />
      {confirmarBloqueio ? (
        <BottomSheet
          rotulo={tituloDoBloqueio(perfil.arroba)}
          aoFechar={() => setConfirmarBloqueio(false)}
          cabecalho={
            <Text accessibilityRole="header" className="text-titulo-secao font-bold text-texto-forte">
              {tituloDoBloqueio(perfil.arroba)}
            </Text>
          }
          rodape={
            <View className="gap-2">
              <Botao
                titulo={TEXTOS_SOCIAIS.bloquear}
                rotulo={`${TEXTOS_SOCIAIS.bloquear} @${perfil.arroba}`}
                carregando={bloquear.isPending}
                onPress={() => bloquear.mutate(undefined, { onSuccess: aoBloquear })}
              />
              <Botao titulo={TEXTOS_SOCIAIS.cancelar} variante="secundario" onPress={() => setConfirmarBloqueio(false)} />
            </View>
          }
        >
          <Text className="text-corpo text-texto-suave">{TEXTOS_SOCIAIS.bloquearTexto}</Text>
          {bloquear.isError ? (
            <Text accessibilityRole="alert" className="text-corpo text-erro">
              {mensagemDeErro(bloquear.error)}
            </Text>
          ) : null}
        </BottomSheet>
      ) : null}
      {falha ? (
        <Text accessibilityRole="alert" className="text-corpo text-erro">
          {mensagemDeErro(falha)}
        </Text>
      ) : null}
    </View>
  );
}

function LinhaVisivel({ item }: { item: ItemVisivel }) {
  const router = useRouter();
  const resumo = `${nomeDoTipo(item.tipo)} · ${resumoDoItemVisivel(item)}${item.favorito ? ` · ${TEXTOS_SOCIAIS.favorito}` : ''}`;
  return (
    <Pressable
      accessibilityRole="link"
      accessibilityLabel={`${item.titulo}, ${resumo}`}
      onPress={() => router.push(rotaDaMidia(item.id_midia))}
      className="min-h-[44px] flex-row items-center gap-3"
    >
      {item.capa ? (
        <Image source={item.capa} accessibilityIgnoresInvertColors style={{ width: 44, height: 64, borderRadius: 4 }} />
      ) : (
        <View className="h-16 w-11 rounded bg-borda" />
      )}
      <View className="flex-1">
        <Text numberOfLines={1} className="text-corpo font-semibold text-texto-forte">
          {item.titulo}
        </Text>
        <Text className="text-legenda text-texto-suave">{resumo}</Text>
      </View>
    </Pressable>
  );
}
