"""Atividade Steam autorizada: o SQL do consentimento (`atividade_steam`) e das referências
(`atividade_steam_referencias`). As regras ficam em `integracoes.atividade_steam`.

`db` é onde a consulta roda: o módulo `banco` ou uma `banco.Transacao` aberta pela regra.
Apagar o consentimento leva as referências (FK em cascata).
"""
from __future__ import annotations

from typing import Any

import banco


def ativa(id_usuario: str) -> bool:
    """Há consentimento e ele é da conta Steam conectada agora."""
    return banco.consultar_um(
        "SELECT 1 FROM atividade_steam s JOIN integracoes ig ON ig.id_usuario = s.id_usuario "
        "AND ig.plataforma = 'steam' AND ig.identificador = s.steamid WHERE s.id_usuario = %s",
        (id_usuario,),
    ) is not None


def conta_conectada(db, id_usuario: str) -> str | None:
    """O `steamid` da conta Steam conectada, ou None."""
    conta = db.consultar_um("SELECT identificador FROM integracoes WHERE id_usuario = %s AND plataforma = 'steam'",
                            (id_usuario,))
    return conta and conta['identificador']


def consentir(db, id_usuario: str, steamid: str) -> None:
    """Grava o consentimento para `steamid`; o de outra conta sai antes, o da mesma fica como está."""
    apagar_de_outra_conta(db, id_usuario, steamid)
    db.executar('INSERT INTO atividade_steam (id_usuario, steamid) VALUES (%s, %s) ON CONFLICT DO NOTHING',
                (id_usuario, steamid))


def apagar_de_outra_conta(db, id_usuario: str, steamid: str) -> None:
    db.executar('DELETE FROM atividade_steam WHERE id_usuario = %s AND steamid <> %s', (id_usuario, steamid))


def apagar(db, id_usuario: str) -> None:
    db.executar('DELETE FROM atividade_steam WHERE id_usuario = %s', (id_usuario,))


def consentimento_travado(db, id_usuario: str) -> str | None:
    """O `steamid` consentido, travado (`FOR SHARE`) até o fim da transação `db`; None sem consentimento."""
    linha = db.consultar_um('SELECT steamid FROM atividade_steam WHERE id_usuario = %s FOR SHARE', (id_usuario,))
    return linha and linha['steamid']


def itens(db, id_usuario: str, id_midias: list[str]) -> list[dict[str, Any]]:
    """Os Itens do Usuário nessas Mídias (`id_lista`, `id_midia` em texto, `status_consumo`)."""
    return db.consultar(
        'SELECT id_lista, id_midia::text AS id_midia, status_consumo FROM lista_usuarios '
        'WHERE id_usuario = %s AND id_midia = ANY(%s::uuid[])',
        (id_usuario, id_midias),
    )


def criar_referencia(db, id_lista: str, id_usuario: str, horas: int) -> bool:
    """Grava a primeira referência do Item; False se ele já tinha uma."""
    return db.executar('INSERT INTO atividade_steam_referencias (id_lista, id_usuario, horas) '
                       'VALUES (%s, %s, %s) ON CONFLICT DO NOTHING', (id_lista, id_usuario, horas)) > 0


def referencia_travada(db, id_lista: str) -> int:
    """As horas da referência do Item, travada (`FOR UPDATE`) até o fim da transação `db`."""
    return db.consultar_um('SELECT horas FROM atividade_steam_referencias WHERE id_lista = %s FOR UPDATE',
                           (id_lista,))['horas']


def subir_referencia(db, id_lista: str, horas: int) -> None:
    db.executar('UPDATE atividade_steam_referencias SET horas = %s, lido_em = clock_timestamp() WHERE id_lista = %s',
                (horas, id_lista))
