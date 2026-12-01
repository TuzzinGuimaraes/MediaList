"""Identidade social e as leituras do visitante (spec `perfil-social`, ticket 01).

As consultas daqui são do visitante: projeção explícita, sem reaproveitar a leitura do dono
(`itens_lista.listar`), e o filtro de privado no SQL. Conta desativada é como conta sem identidade.
"""
from __future__ import annotations

from typing import Any

import banco
from tipos_midia import joins_das_filhas

from .itens_lista import TOTAL_DA_MIDIA
from .titulos import titulo_exibido

LIMITE_DA_BUSCA = 10

_IDENTIDADE = 'i.arroba, i.nome_exibicao, i.visibilidade'
_ATIVA = 'JOIN usuarios u ON u.id_usuario = i.id_usuario AND u.ativo'


def da_conta(id_usuario: str) -> dict[str, Any] | None:
    return banco.consultar_um(f'SELECT {_IDENTIDADE} FROM identidades_sociais i WHERE i.id_usuario = %s',
                              (id_usuario,))


def criar(id_usuario: str, arroba: str, nome_exibicao: str, visibilidade: str, executor=banco) -> dict[str, Any]:
    """Levanta `banco.Conflito` com o @ em uso (`uq_identidades_sociais_arroba`) ou com a conta já aderida."""
    return executor.consultar_um(
        f"""
        INSERT INTO identidades_sociais AS i (id_usuario, arroba, nome_exibicao, visibilidade)
        VALUES (%s, %s, %s, %s) RETURNING {_IDENTIDADE}
        """,
        (id_usuario, arroba, nome_exibicao, visibilidade),
    )


def renomear(id_usuario: str, nome_exibicao: str) -> dict[str, Any] | None:
    return banco.consultar_um(
        f'UPDATE identidades_sociais i SET nome_exibicao = %s WHERE i.id_usuario = %s RETURNING {_IDENTIDADE}',
        (nome_exibicao, id_usuario),
    )


def buscar(prefixo: str) -> list[dict[str, Any]]:
    """As identidades ativas cujo @ começa por `prefixo` (sem curingas: `starts_with`)."""
    return banco.consultar(
        f"""
        SELECT {_IDENTIDADE} FROM identidades_sociais i {_ATIVA}
        WHERE starts_with(i.arroba, %s) ORDER BY i.arroba LIMIT {LIMITE_DA_BUSCA}
        """,
        (prefixo,),
    )


def por_arroba(arroba: str) -> dict[str, Any] | None:
    """A identidade ativa do @, com o id do dono (só para a rota; não vai na resposta)."""
    return banco.consultar_um(
        f'SELECT i.id_usuario, {_IDENTIDADE} FROM identidades_sociais i {_ATIVA} WHERE i.arroba = %s', (arroba,),
    )


def lista_visivel(id_usuario: str) -> list[dict[str, Any]]:
    """Os Itens não privados do Usuário, só com os campos do visitante, em ordem do título exibido."""
    linhas = banco.consultar(
        f"""
        SELECT m.id_midia, {titulo_exibido('m')} AS titulo, tm.nome_tipo AS tipo, m.poster_url AS capa,
               {TOTAL_DA_MIDIA} AS total,
               lu.status_consumo, COALESCE(lu.progresso_atual, 0) AS progresso_atual, lu.favorito
        FROM lista_usuarios lu
        JOIN midias m ON m.id_midia = lu.id_midia
        JOIN tipo_midia tm ON tm.id_tipo = m.id_tipo
        {joins_das_filhas('m')}
        WHERE lu.id_usuario = %s AND NOT lu.privado
        """,
        (id_usuario,),
    )
    return sorted(linhas, key=lambda linha: (linha['titulo'].casefold(), linha['id_midia']))
