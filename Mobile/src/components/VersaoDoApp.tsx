import Constants from 'expo-constants';
import * as Updates from 'expo-updates';
import { useState } from 'react';
import { Linking, Text, View } from 'react-native';

import { AUTORIA, FONTES_DE_DADOS, URL_PORTFOLIO } from '@dominio/autoria';

import { Botao } from './Botao';

const textos = {
  versao: 'Versão do app',
  embutido: 'embutido',
  update: 'update',
  atualizar: 'Atualizar agora',
  fontes: 'Fontes dos dados',
};

const resumoFontes = FONTES_DE_DADOS.map((f) => `${f.nome} (${f.uso})`).join(' · ');

/** O id do update é um UUID; os 8 primeiros caracteres bastam para reconhecê-lo. */
function idCurto(updateId: string): string {
  return updateId.slice(0, 8);
}

/**
 * Versão do app e o que está rodando: o JS embutido no APK ou um update do EAS Update.
 * Fora de build (dev, Expo Go) o expo-updates fica desligado e só a versão aparece.
 * Com um update já baixado, "Atualizar agora" aplica na hora em vez de esperar a próxima abertura.
 */
export function VersaoDoApp() {
  const { currentlyRunning, isUpdatePending } = Updates.useUpdates();
  const [recarregando, setRecarregando] = useState(false);
  const versao = Constants.expoConfig?.version ?? '—';

  let valor = versao;
  if (Updates.isEnabled) {
    const { updateId, isEmbeddedLaunch } = currentlyRunning;
    valor =
      isEmbeddedLaunch || !updateId
        ? `${versao} · ${textos.embutido}`
        : `${versao} · ${textos.update} ${idCurto(updateId)}`;
  }

  return (
    <View className="gap-4">
      <View className="gap-2.5 rounded-lg border border-borda bg-superficie-alta p-4">
        <Text className="text-corpo font-semibold text-texto-forte">{AUTORIA.convite}</Text>
        <Text className="text-legenda text-texto-suave">{AUTORIA.descricao}</Text>
        <Botao
          titulo={AUTORIA.cta}
          icone="open-outline"
          onPress={() => {
            void Linking.openURL(URL_PORTFOLIO).catch(() => {});
          }}
        />
      </View>
      <View className="gap-1">
        <Text className="text-legenda text-texto-suave">{textos.versao}</Text>
        <Text className="text-corpo text-texto-forte">{valor}</Text>
      </View>
      <View className="gap-1 border-t border-borda pt-3">
        <Text className="text-legenda font-semibold text-texto-forte">{textos.fontes}</Text>
        <Text className="text-legenda text-texto-suave">{resumoFontes}</Text>
      </View>
      <View className="gap-1.5 border-t border-borda pt-3">
        <View className="self-start rounded px-2 py-0.5" style={{ backgroundColor: '#0d253f' }}>
          <Text className="text-legenda font-bold" style={{ color: '#01b4e4' }}>
            TMDB
          </Text>
        </View>
        <Text className="text-legenda text-texto-suave">
          This application uses TMDB and the TMDB APIs but is not endorsed, certified, or otherwise approved by TMDB.
        </Text>
      </View>
      {Updates.isEnabled && isUpdatePending ? (
        <Botao
          titulo={textos.atualizar}
          icone="refresh"
          carregando={recarregando}
          onPress={() => {
            setRecarregando(true);
            Updates.reloadAsync().catch(() => setRecarregando(false));
          }}
        />
      ) : null}
    </View>
  );
}
