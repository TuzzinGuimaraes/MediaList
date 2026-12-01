// Privacidade no Perfil próprio (spec perfil-social, ticket 04): a audiência do perfil (fechar e publicar,
// cada um com a confirmação que explica quem passa a ver) e os contatos do dono: Seguidores, Seguindo e
// Bloqueados, só dele. Toda ação relê do servidor; nada é presumido no app.
import { Link } from 'expo-router';
import { useState } from 'react';
import { Pressable, Text, View } from 'react-native';

import { ErroApi, mensagemDeErro } from '@/api/erros';
import { type Contatos, useDesfazerContato, useMudarAudiencia, usePessoas, usePreviaDaPublicacao } from '@/api/social';
import type { Identidade } from '@/api/tipos';
import { rotuloDaVisibilidade, TEXTOS_SOCIAIS, textoDaPublicacao } from '@dominio/social';

import { BottomSheet } from './BottomSheet';
import { Botao } from './Botao';
import { Carregando, FalhaParcial } from './EstadoTela';

function Alerta({ texto }: { texto: string | null }) {
  return texto ? (
    <Text accessibilityRole="alert" className="text-corpo text-erro">
      {texto}
    </Text>
  ) : null;
}

export function Privacidade({ identidade }: { identidade: Identidade }) {
  return (
    <View className="gap-4 border-t border-borda pt-4">
      <Text accessibilityRole="header" className="text-corpo font-bold text-texto-forte">
        {TEXTOS_SOCIAIS.privacidade}
      </Text>
      <Text className="text-legenda text-texto-suave">{TEXTOS_SOCIAIS.privacidadeTexto}</Text>
      <Audiencia identidade={identidade} />
      <ListaDeContatos qual="seguidores" />
      <ListaDeContatos qual="seguindo" />
      <ListaDeContatos qual="bloqueios" />
    </View>
  );
}

function Audiencia({ identidade }: { identidade: Identidade }) {
  const [aberto, setAberto] = useState(false);
  const publico = identidade.visibilidade === 'publico';
  return (
    <View className="gap-2">
      <Text className="text-corpo text-texto-forte">
        {`${TEXTOS_SOCIAIS.audiencia}: ${rotuloDaVisibilidade(identidade.visibilidade)}`}
      </Text>
      <Botao
        titulo={publico ? TEXTOS_SOCIAIS.tornarPrivado : TEXTOS_SOCIAIS.tornarPublico}
        variante="secundario"
        onPress={() => setAberto(true)}
      />
      {aberto ? (
        publico ? (
          <ConfirmarFechar fechar={() => setAberto(false)} />
        ) : (
          <ConfirmarPublicar fechar={() => setAberto(false)} />
        )
      ) : null}
    </View>
  );
}

function Cabecalho({ titulo }: { titulo: string }) {
  return (
    <Text accessibilityRole="header" className="text-titulo-secao font-bold text-texto-forte">
      {titulo}
    </Text>
  );
}

/** Fechar: o dono marca quem mantém o acesso; ninguém vem marcado (na dúvida, negar). */
function ConfirmarFechar({ fechar }: { fechar(): void }) {
  const seguidores = usePessoas('seguidores');
  const mudar = useMudarAudiencia();
  const [manter, setManter] = useState<string[]>([]);
  const alternar = (arroba: string) =>
    setManter((atual) => (atual.includes(arroba) ? atual.filter((a) => a !== arroba) : [...atual, arroba]));

  return (
    <BottomSheet
      rotulo={TEXTOS_SOCIAIS.fecharTitulo}
      aoFechar={fechar}
      cabecalho={<Cabecalho titulo={TEXTOS_SOCIAIS.fecharTitulo} />}
      rodape={
        <View className="gap-2">
          <Botao
            titulo={TEXTOS_SOCIAIS.tornarPrivado}
            carregando={mudar.isPending || !seguidores.data}
            onPress={() => mudar.mutate({ visibilidade: 'privado', manter }, { onSuccess: fechar })}
          />
          <Botao titulo={TEXTOS_SOCIAIS.cancelar} variante="secundario" onPress={fechar} />
        </View>
      }
    >
      <Text className="text-corpo text-texto-suave">{TEXTOS_SOCIAIS.fecharTexto}</Text>
      {seguidores.isError ? (
        <FalhaParcial erro={seguidores.error} tentarDeNovo={() => seguidores.refetch()} />
      ) : !seguidores.data ? (
        <Carregando />
      ) : seguidores.data.length ? (
        <View className="gap-1">
          <Text className="text-legenda font-semibold text-texto-forte">{TEXTOS_SOCIAIS.manterAcesso}</Text>
          {seguidores.data.map((p) => {
            const marcado = manter.includes(p.arroba);
            return (
              <Pressable
                key={p.arroba}
                accessibilityRole="checkbox"
                accessibilityLabel={`${p.nome_exibicao}, @${p.arroba}`}
                accessibilityState={{ checked: marcado }}
                onPress={() => alternar(p.arroba)}
                className="min-h-[44px] flex-row items-center gap-3"
              >
                <View className={`h-5 w-5 rounded border ${marcado ? 'border-marca-texto bg-marca' : 'border-borda'}`} />
                <Text className="text-corpo text-texto-forte">{`${p.nome_exibicao}  @${p.arroba}`}</Text>
              </Pressable>
            );
          })}
        </View>
      ) : (
        <Text className="text-corpo text-texto-suave">{TEXTOS_SOCIAIS.fecharSemSeguidores}</Text>
      )}
      <Alerta texto={mudar.isError ? mensagemDeErro(mudar.error) : null} />
    </BottomSheet>
  );
}

/** Publicar: confirma a quantidade da prévia. Se mudou no servidor (409), relê e pede nova confirmação. */
function ConfirmarPublicar({ fechar }: { fechar(): void }) {
  const previa = usePreviaDaPublicacao();
  const mudar = useMudarAudiencia();
  const mudou = mudar.error instanceof ErroApi && mudar.error.status === 409;

  return (
    <BottomSheet
      rotulo={TEXTOS_SOCIAIS.publicarTitulo}
      aoFechar={fechar}
      cabecalho={<Cabecalho titulo={TEXTOS_SOCIAIS.publicarTitulo} />}
      rodape={
        <View className="gap-2">
          <Botao
            titulo={TEXTOS_SOCIAIS.tornarPublico}
            carregando={mudar.isPending || previa.data === undefined || previa.isFetching}
            onPress={() =>
              mudar.mutate(
                { visibilidade: 'publico', pendentes_vistos: previa.data },
                { onSuccess: fechar, onError: (e) => void (e instanceof ErroApi && e.status === 409 && previa.refetch()) },
              )
            }
          />
          <Botao titulo={TEXTOS_SOCIAIS.cancelar} variante="secundario" onPress={fechar} />
        </View>
      }
    >
      {previa.isError ? (
        <FalhaParcial erro={previa.error} tentarDeNovo={() => previa.refetch()} />
      ) : previa.data === undefined ? (
        <Carregando />
      ) : (
        <Text accessibilityLiveRegion="polite" className="text-corpo text-texto-forte">
          {textoDaPublicacao(previa.data)}
        </Text>
      )}
      <Alerta texto={mudar.isError ? (mudou ? TEXTOS_SOCIAIS.pendentesMudaram : mensagemDeErro(mudar.error)) : null} />
    </BottomSheet>
  );
}

const CONTATOS = {
  seguidores: { titulo: TEXTOS_SOCIAIS.seguidores, vazio: TEXTOS_SOCIAIS.semSeguidores, acao: TEXTOS_SOCIAIS.remover },
  seguindo: { titulo: TEXTOS_SOCIAIS.seguindo, vazio: TEXTOS_SOCIAIS.semSeguindo, acao: TEXTOS_SOCIAIS.deixarDeSeguir },
  bloqueios: { titulo: TEXTOS_SOCIAIS.bloqueados, vazio: TEXTOS_SOCIAIS.semBloqueados, acao: TEXTOS_SOCIAIS.desbloquear },
} as const;

function ListaDeContatos({ qual }: { qual: Contatos }) {
  const pessoas = usePessoas(qual);
  const desfazer = useDesfazerContato(qual);
  const { titulo, vazio, acao } = CONTATOS[qual];

  return (
    <View className="gap-2">
      <Text accessibilityRole="header" className="text-corpo font-semibold text-texto-forte">
        {titulo}
      </Text>
      {pessoas.isError ? (
        <FalhaParcial erro={pessoas.error} tentarDeNovo={() => pessoas.refetch()} />
      ) : !pessoas.data ? (
        <Carregando />
      ) : pessoas.data.length ? (
        pessoas.data.map((p) => (
          <View key={p.arroba} className="min-h-[44px] flex-row items-center gap-3">
            {qual === 'bloqueios' ? (
              <Text className="flex-1 text-corpo text-texto-forte">{`${p.nome_exibicao}  @${p.arroba}`}</Text>
            ) : (
              <Link
                href={{ pathname: '/u/[arroba]', params: { arroba: p.arroba } }}
                className="flex-1 text-corpo text-texto-forte"
              >
                {`${p.nome_exibicao}  @${p.arroba}`}
              </Link>
            )}
            <Botao
              titulo={acao}
              rotulo={`${acao} @${p.arroba}`}
              variante="secundario"
              carregando={desfazer.isPending && desfazer.variables === p.arroba}
              onPress={() => desfazer.mutate(p.arroba)}
            />
          </View>
        ))
      ) : (
        <Text className="text-legenda text-texto-suave">{vazio}</Text>
      )}
      <Alerta texto={desfazer.isError ? mensagemDeErro(desfazer.error) : null} />
    </View>
  );
}
