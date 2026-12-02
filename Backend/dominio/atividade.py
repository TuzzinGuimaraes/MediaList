"""
Atividade: o histórico próprio das mudanças confirmadas na Lista (spec `perfil-social`, ticket 02).

Não é a Lista nem um histórico de passagens (ADR-0003): a Lista continua decidindo Estado e
Progresso, e a Atividade só anota, de cada confirmação manual (`ListaPessoal.adicionar`/`atualizar`
na rota da Lista), no máximo uma entrada por obra:

- **adição**, com o estado inicial (adicionar já concluído é uma adição, não uma conclusão);
- **conclusão**, ao entrar em Concluído (prevalece sobre o avanço da mesma confirmação);
- **avanço** de Progresso, de→para; jogo não tem Progresso na Lista (horas são da Steam);
- **mudança de estado**, quando o Rótulo muda sem conclusão nem avanço.

Nota, datas, favorito, comentário e privado não geram entrada. Integrações e importações usam
`ListaPessoal` sem `atividade` e não registram nada; a única exceção é o delta de horas da Steam com
consentimento (`HORAS`, `integracoes.atividade_steam`, ticket 06), que nunca agrupa com outra entrada.

Agrupamento: um avanço da mesma obra, até 10 min do primeiro avanço do grupo e sem outra entrada
do autor no meio, atualiza o `para` da entrada aberta. Entrada oculta nunca é reaberta.

Passagem: o Item só guarda a mais recente (Recontagem, ADR-0003), e é a conclusão que a fecha. A
passagem atual são as entradas do Item depois da última conclusão dele. Voltar o Progresso de um
Item concluído **no mesmo dia** da conclusão é desfazer um toque errado, como na Recontagem
(`_registrar_conclusao`): aí a conclusão de hoje ainda é da passagem atual.

Correção para baixo (7→6): as entradas da passagem atual que passaram do novo valor descem até
ele; a que fica sem avanço (`para <= de`) sai. Nunca há entrada de regressão; passagens
anteriores ficam como estão.

Falha e repetição, verificáveis em `tests/test_atividade_pg.py`:

- O registro roda na transação da escrita do Item, num savepoint (`Transacao.bloco()`). Rollback
  da Lista desfaz a entrada junto. Falha do registro desfaz só o savepoint: a Lista confirma, o
  erro vai para o log e a entrada se perde (sem fila nem reconstrução, como "sem backfill").
- O antes vem do Item lido com `SELECT ... FOR UPDATE` na mesma transação: confirmações
  concorrentes do mesmo Item serializam, e repetir uma confirmação já aplicada não muda o Item,
  então não gera entrada. Nada de rede.
- Registrar trava o autor (`pg_advisory_xact_lock`) até o fim da transação: obras diferentes
  confirmadas ao mesmo tempo também serializam, e o agrupamento vê a outra entrada.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date
from typing import Any

from dominio.lista_pessoal import TIPOS_SEM_PROGRESSO
from schemas.estado_consumo import CONCLUIDO, estado_de

logger = logging.getLogger(__name__)

ADICAO = 'adicao'
ESTADO = 'estado'
AVANCO = 'avanco'
CONCLUSAO = 'conclusao'
#: Delta de horas entre duas leituras da Steam (`integracoes.atividade_steam`), nunca de uma escrita manual.
HORAS = 'horas'


@dataclass(frozen=True)
class Entrada:
    tipo: str
    status_consumo: str
    de: int | None = None
    para: int | None = None


def _concluido(item: dict[str, Any], tipo: str | None) -> bool:
    return estado_de(item.get('status_consumo'), tipo) == CONCLUIDO


def da_adicao(item: dict[str, Any], tipo: str | None) -> Entrada:
    progresso = None if tipo in TIPOS_SEM_PROGRESSO else item.get('progresso_atual') or 0
    return Entrada(ADICAO, item['status_consumo'], para=progresso)


def da_edicao(antes: dict[str, Any], depois: dict[str, Any], tipo: str | None,
              hoje: date) -> tuple[Entrada | None, int | None, bool]:
    """(entrada nova, valor da correção para baixo, se a correção desfaz a conclusão de hoje)."""
    rotulo, mudou = depois['status_consumo'], depois['status_consumo'] != antes['status_consumo']
    if tipo in TIPOS_SEM_PROGRESSO:
        return (Entrada(ESTADO, rotulo) if mudou else None), None, False

    de, para = antes.get('progresso_atual') or 0, depois.get('progresso_atual') or 0
    if _concluido(depois, tipo) and not _concluido(antes, tipo):
        return Entrada(CONCLUSAO, rotulo, de, para), None, False
    if para > de:
        return Entrada(AVANCO, rotulo, de, para), None, False
    if para < de:
        desfaz = _concluido(antes, tipo) and str(antes.get('data_conclusao'))[:10] == hoje.isoformat()
        return (Entrada(ESTADO, rotulo) if mudou and not desfaz else None), para, desfaz
    return (Entrada(ESTADO, rotulo) if mudou else None), None, False


class Atividade:
    """Registra as entradas de uma escrita da Lista, no savepoint da transação dela.

    `atividades` é o repositório (`repositories.atividades.Atividades`) na transação da escrita.
    """

    def __init__(self, atividades):
        self._atividades = atividades

    def adicao(self, id_usuario: str, id_lista: str, item: dict[str, Any], tipo: str | None) -> None:
        self._gravar(id_usuario, id_lista, da_adicao(item, tipo), None, False)

    def edicao(self, id_usuario: str, id_lista: str, antes: dict[str, Any], depois: dict[str, Any],
               tipo: str | None, hoje: date) -> None:
        self._gravar(id_usuario, id_lista, *da_edicao(antes, depois, tipo, hoje))

    def _gravar(self, id_usuario, id_lista, entrada, correcao, desfaz) -> None:
        if entrada is None and correcao is None:
            return
        try:
            with self._atividades.bloco():
                if correcao is not None:
                    self._atividades.corrigir(id_lista, correcao, desfaz_conclusao=desfaz)
                if entrada is not None:
                    self._atividades.registrar(id_usuario, id_lista, entrada)
        except Exception:
            # A Lista confirma sem a entrada: o histórico não pode impedir salvar.
            logger.exception('Atividade não registrada (Item %s)', id_lista)
