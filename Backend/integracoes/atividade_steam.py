"""Atividade Steam autorizada (spec `perfil-social`, ticket 06, Q254/Q264): o delta de horas entre leituras.

Desligada por padrão. Consentir grava o `steamid` da conta Steam conectada e `desde`; nenhuma referência
ainda. Desligar apaga o consentimento e as referências (FK em cascata); religar é um consentimento novo.
Desconectar a Steam nas Integrações também apaga os dois (`repositorio.remover_conta`), e trocar a conta
conectada por outro `steamid` também (`repositorio.gravar_conta`, na mesma transação): voltar à conta antiga
exige consentir de novo. Nunca se subtraem horas entre contas.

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
from repositories import atividade_steam as repo
from repositories.atividades import Atividades

logger = logging.getLogger(__name__)


class SemSteam(LookupError):
    """Consentir sem a Steam conectada."""


def ativa(id_usuario: str) -> bool:
    """O consentimento vale para a conta Steam conectada agora."""
    return repo.ativa(id_usuario)


def consentir(id_usuario: str) -> None:
    """Liga para a conta conectada; já ligada para ela, nada muda. De outra conta, recomeça. Sem Steam, SemSteam."""
    with banco.transacao() as t:
        steamid = repo.conta_conectada(t, id_usuario)
        if steamid is None:
            raise SemSteam
        repo.consentir(t, id_usuario, steamid)


def desligar(id_usuario: str) -> None:
    repo.apagar(banco, id_usuario)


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
    consentido = repo.consentimento_travado(t, id_usuario)
    if consentido is None or not horas_por_midia:
        return
    if consentido != steamid:
        repo.apagar(t, id_usuario)
        return
    atividades = Atividades(t)
    for item in repo.itens(t, id_usuario, list(horas_por_midia)):
        horas = horas_por_midia[item['id_midia']]
        try:
            with t.bloco():
                if repo.criar_referencia(t, item['id_lista'], id_usuario, horas):
                    continue
                anterior = repo.referencia_travada(t, item['id_lista'])
                if horas <= anterior:
                    continue
                entrada = Entrada(HORAS, item['status_consumo'], anterior, horas)
                atividades.registrar(id_usuario, item['id_lista'], entrada)
                repo.subir_referencia(t, item['id_lista'], horas)
        except Exception:
            logger.exception('Atividade Steam não registrada (Item %s)', item['id_lista'])
