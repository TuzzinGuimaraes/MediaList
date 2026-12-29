// Histórico próprio de Atividade (GET /atividade?escopo=eu): a frase de cada entrada e quando
// ela foi registrada. O horário é o do registro, não o do consumo (spec perfil-social).

import { nomeDoRotulo } from './estadoConsumo';
import type { EntradaAtividade, EntradaHistorico } from './tipos';

const UNIDADE: Record<string, { nome: string; no: string; do: string; ao: string }> = {
  anime: { nome: 'episódio', no: 'no', do: 'do', ao: 'ao' },
  serie: { nome: 'episódio', no: 'no', do: 'do', ao: 'ao' },
  manga: { nome: 'capítulo', no: 'no', do: 'do', ao: 'ao' },
  livro: { nome: 'página', no: 'na', do: 'da', ao: 'à' },
};

type Frase = Pick<EntradaHistorico, 'tipo' | 'status_consumo' | 'progresso_de' | 'progresso_para' | 'tipo_midia'>;

/** "Adicionou como Em progresso", "Mudou para Pausado", "Avançou do episódio 3 ao 6", "Concluiu" e, da Steam
 * autorizada (ticket 06), "Steam registrou +3 h desde a última sincronização" (um delta, não uma sessão; o título já está na linha). */
export function fraseDaAtividade(e: Frase): string {
  const rotulo = nomeDoRotulo(e.status_consumo, e.tipo_midia);
  const unidade = UNIDADE[e.tipo_midia];
  switch (e.tipo) {
    case 'adicao':
      return unidade && e.progresso_para
        ? `Adicionou como ${rotulo}, ${unidade.no} ${unidade.nome} ${e.progresso_para}`
        : `Adicionou como ${rotulo}`;
    case 'avanco':
      return unidade
        ? `Avançou ${unidade.do} ${unidade.nome} ${e.progresso_de ?? 0} ${unidade.ao} ${e.progresso_para ?? 0}`
        : `Avançou de ${e.progresso_de ?? 0} para ${e.progresso_para ?? 0}`;
    case 'conclusao':
      return 'Concluiu';
    case 'horas':
      return `Steam registrou +${(e.progresso_para ?? 0) - (e.progresso_de ?? 0)} h desde a última sincronização`;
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


// Atividade de quem a pessoa segue (spec perfil-social, ticket 05): o Início mostra as primeiras, a tela
// de Atividade ganha Todos/Só eu. O servidor já filtrou a audiência; aqui só o texto.

/** Quantas entradas o Início mostra abaixo de Continuar. */
export const ENTRADAS_NO_INICIO = 5;

export const TEXTOS_DA_ATIVIDADE = {
  titulo: 'Atividade',
  verTudo: 'Ver toda a atividade',
  todos: 'Todos',
  soEu: 'Só eu',
  soVoce: 'Só você',
  voce: 'Você',
  vazioTodos: 'Nenhuma atividade ainda. Suas mudanças na Lista e as de quem você segue aparecem aqui.',
  vazioPerfil: 'Nenhuma atividade para mostrar.',
  falhaNoInicio: 'Não foi possível carregar a atividade.',
} as const;

/** Quem fez: "Você" na própria, o nome de exibição na de outra pessoa. */
export function autorDaEntrada(e: Pick<EntradaAtividade, 'proprio' | 'autor'>): string {
  return e.proprio ? TEXTOS_DA_ATIVIDADE.voce : (e.autor?.nome_exibicao ?? '');
}
