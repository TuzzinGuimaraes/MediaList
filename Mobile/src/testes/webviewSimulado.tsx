// WebView de mentira: um View com as props recebidas para os testes conferirem URI e headers.
import { View, type ViewProps } from 'react-native';

type Props = ViewProps & {
  source?: { uri?: string; headers?: Record<string, string> };
};

export function WebView(props: Props) {
  return <View testID="webview-simulado" {...props} />;
}

export default WebView;
