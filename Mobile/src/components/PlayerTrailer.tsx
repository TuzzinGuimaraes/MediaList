import { View } from 'react-native';
import { WebView } from 'react-native-webview';

import { urlEmbedTrailer } from '@dominio/midia';
import { Secao } from './Secao';

/** Identificador do app enviado no Referer para evitar o erro 153 do embed do YouTube no WebView. */
const REFERER_DO_APP = 'https://dev.medialist.app';

export function PlayerTrailer({ url, titulo }: { url: string | null | undefined; titulo: string }) {
  const embed = urlEmbedTrailer(url);
  if (!embed) return null;
  return (
    <Secao titulo="Trailer">
      <View className="aspect-video w-full overflow-hidden rounded-md border border-borda bg-superficie">
        <WebView
          accessibilityLabel={`Trailer de ${titulo}`}
          source={{ uri: embed, headers: { Referer: REFERER_DO_APP } }}
          originWhitelist={['https://*']}
          allowsFullscreenVideo
          allowsInlineMediaPlayback
          javaScriptEnabled
          domStorageEnabled
          mediaPlaybackRequiresUserAction
          scrollEnabled={false}
          setSupportMultipleWindows={false}
          style={{ flex: 1, backgroundColor: 'transparent' }}
        />
      </View>
    </Secao>
  );
}
