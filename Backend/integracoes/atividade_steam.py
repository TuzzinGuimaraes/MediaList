"""Atividade Steam autorizada (spec `perfil-social`, ticket 06, Q254/Q264): o delta de horas entre leituras.

Desligada por padrão. Consentir grava o `steamid` da conta Steam conectada e `desde`; nenhuma referência
ainda. Desligar apaga o consentimento e as referências (FK em cascata); religar é um consentimento novo.
Desconectar a Steam nas Integrações também apaga os dois (`repositorio.remover_conta`).
Vínculo com outro `steamid` invalida o consentimento: a leitura de terceiros já não o aceita
(`repositories.atividades.STEAM_AUTORIZADA`) e a próxima sincronização o apaga. Nunca se subtraem horas entre contas.

Na sincronização (job diário e "Sincronizar agora", o mesmo `sincronizacao_steam.sincronizar`), depois de
gravar as horas da Lista e só com `SOCIAL_ATIVO`, `registrar` compara cada leitura com a referência do Item:
sem referência, grava a referência e nenhuma entrada; horas maiores, uma entrada `horas` (de→para) e a
referência sobe; igual, menor ou jogo ausente da resposta, nada (menor não rebaixa). A referência é criada
com `ON CONFLICT DO NOTHING` e lida com `FOR UPDATE`, cada jogo num savepoint: job e manual simultâneos com a
mesma leitura serializam e só um registra. Qualquer falha aqui só vai para o log: a Lista já foi gravada.
"""
from __future__ import annotations

import logging
from typing import Iterable

import banco
import config
from dominio.atividade import HORAS, Entrada
from repositories.atividades import Atividades

logger = logging.getLogger(__name__)


class SemSteam(LookupError):
    """Consentir sem a Steam conectada."""


def ativa(id_usuario: str) -> bool:
    """O consentimento vale para a conta Steam conectada agora."""
    return banco.consultar_um(
        "SELECT 1 FROM atividade_steam s JOIN integracoes ig ON ig.id_usuario = s.id_usuario "
        "AND ig.plataforma = 'steam' AND ig.identificador = s.steamid WHERE s.id_usuario = %s",
        (id_usuario,),
    ) is not None


def consentir(id_usuario: str) -> None:
    """Liga para a conta conectada; já ligada para ela, nada muda. De outra conta, recomeça. Sem Steam, SemSteam."""
    with banco.transacao() as t:
        conta = t.consultar_um(
            "SELECT identificador FROM integracoes WHERE id_usuario = %s AND plataforma = 'steam'", (id_usuario,))
        if conta is None:
            raise SemSteam
        t.executar('DELETE FROM atividade_steam WHERE id_usuario = %s AND steamid <> %s',
                   (id_usuario, conta['identificador']))
        t.executar('INSERT INTO atividade_steam (id_usuario, steamid) VALUES (%s, %s) ON CONFLICT DO NOTHING',
                   (id_usuario, conta['identificador']))


def desligar(id_usuario: str) -> None:
    banco.executar('DELETE FROM atividade_steam WHERE id_usuario = %s', (id_usuario,))


def registrar(id_usuario: str, steamid: str, leituras: Iterable[tuple[str, int | None]]) -> None:
    """Compara as leituras (id_midia, horas da Steam) com as referências; nunca levanta."""
    if not config.SOCIAL_ATIVO:
        return
    try:
        with banco.transacao() as t:
            _registrar(t, id_usuario, steamid, {m: h for m, h in leituras if h is not None})
    except Exception:
        logger.exception('Atividade Steam não registrada (Usuário %s)', id_usuario)


def _registrar(t, id_usuario: str, steamid: str, horas_por_midia: dict[str, int]) -> None:
    consentimento = t.consultar_um('SELECT steamid FROM atividade_steam WHERE id_usuario = %s FOR SHARE',
                                   (id_usuario,))
    if consentimento is None or not horas_por_midia:
        return
    if consentimento['steamid'] != steamid:
        t.executar('DELETE FROM atividade_steam WHERE id_usuario = %s', (id_usuario,))
        return
    itens = t.consultar(
        'SELECT id_lista, id_midia::text AS id_midia, status_consumo FROM lista_usuarios '
        'WHERE id_usuario = %s AND id_midia = ANY(%s::uuid[])',
        (id_usuario, list(horas_por_midia)),
    )
    atividades = Atividades(t)
    for item in itens:
        horas = horas_por_midia[item['id_midia']]
        try:
            with t.bloco():
                if t.executar('INSERT INTO atividade_steam_referencias (id_lista, id_usuario, horas) '
                              'VALUES (%s, %s, %s) ON CONFLICT DO NOTHING', (item['id_lista'], id_usuario, horas)):
                    continue
                referencia = t.consultar_um(
                    'SELECT horas FROM atividade_steam_referencias WHERE id_lista = %s FOR UPDATE', (item['id_lista'],))
                if horas <= referencia['horas']:
                    continue
                atividades.registrar(id_usuario, item['id_lista'],
                                     Entrada(HORAS, item['status_consumo'], referencia['horas'], horas))
                t.executar('UPDATE atividade_steam_referencias SET horas = %s, lido_em = clock_timestamp() '
                           'WHERE id_lista = %s', (horas, item['id_lista']))
        except Exception:
            logger.exception('Atividade Steam não registrada (Item %s)', item['id_lista'])
