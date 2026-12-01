// Histórico próprio de Atividade (GET /atividade?escopo=eu): a frase de cada entrada e quando
// ela foi registrada. O horário é o do registro, não o do consumo (spec perfil-social).

import { nomeDoRotulo } from './estadoConsumo';
import type { EntradaHistorico } from './tipos';

const UNIDADE: Record<string, string> = { anime: 'episódio', manga: 'capítulo' };

/** "Adicionou como Em progresso", "Mudou para Pausado", "Avançou do episódio 3 ao 6", "Concluiu". */
export function fraseDaAtividade(e: EntradaHistorico): string {
  const rotulo = nomeDoRotulo(e.status_consumo, e.tipo_midia);
  const unidade = UNIDADE[e.tipo_midia];
  switch (e.tipo) {
    case 'adicao':
      return unidade && e.progresso_para ? `Adicionou como ${rotulo}, no ${unidade} ${e.progresso_para}` : `Adicionou como ${rotulo}`;
    case 'avanco':
      return `Avançou do ${unidade} ${e.progresso_de ?? 0} ao ${e.progresso_para ?? 0}`;
    case 'conclusao':
      return 'Concluiu';
    default:
      return `Mudou para ${rotulo}`;
  }
}

const dois = (n: number) => String(n).padStart(2, '0');

/** "01/12/2026 às 14:05", no relógio do aparelho. */
export function quandoRegistrou(instante: string): string {
  const d = new Date(instante);
  return `${dois(d.getDate())}/${dois(d.getMonth() + 1)}/${d.getFullYear()} às ${dois(d.getHours())}:${dois(d.getMinutes())}`;
}
