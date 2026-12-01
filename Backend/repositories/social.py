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



# ============================================
# Vínculos (ticket 03): uma linha por par em `vinculos`
# ============================================

#: Do estado da linha para a relação que o visitante vê. Recusado vira `nenhuma`: a recusa não é anunciada.
RELACAO = {'aceito': 'seguindo', 'pendente': 'solicitado'}


def relacao(id_visitante: str, id_dono: str) -> str:
    linha = banco.consultar_um('SELECT estado FROM vinculos WHERE id_seguidor = %s AND id_seguido = %s',
                               (id_visitante, id_dono))
    return RELACAO.get(linha and linha['estado'], 'nenhuma')


def acesso(id_visitante: str, id_dono: str, visibilidade: str) -> tuple[str, bool]:
    """A regra de acesso à Lista do perfil: (relação do visitante, se vê a Lista atual não privada).

    Vê o dono, qualquer um no público e, no privado, só quem tem o pedido aceito.
    """
    rel = relacao(id_visitante, id_dono)
    return rel, id_visitante == id_dono or visibilidade == 'publico' or rel == 'seguindo'


def seguir(id_seguidor: str, id_seguido: str, publico: bool) -> str | None:
    """Seguir (público, aceito na hora) ou solicitar (privado, pendente). Devolve o estado da linha.

    O par é a chave: pedidos repetidos ou concorrentes caem numa linha só. Uma recusa só é refeita depois
    de sete dias, reaproveitando a linha; antes, devolve `recusado`. Seguir a si mesmo: `banco.Integridade`.
    """
    estado = 'aceito' if publico else 'pendente'
    linha = banco.consultar_um(
        """
        INSERT INTO vinculos AS v (id_seguidor, id_seguido, estado, aceito_em)
        VALUES (%(seguidor)s, %(seguido)s, %(estado)s, CASE WHEN %(estado)s = 'aceito' THEN now() END)
        ON CONFLICT ON CONSTRAINT pk_vinculos DO UPDATE
            SET estado = EXCLUDED.estado, pedido_em = now(), aceito_em = EXCLUDED.aceito_em, recusado_em = NULL
            WHERE v.estado = 'recusado' AND v.recusado_em <= now() - interval '7 days'
        RETURNING estado
        """,
        {'seguidor': id_seguidor, 'seguido': id_seguido, 'estado': estado},
    )
    if linha:
        return linha['estado']
    # Conflito sem atualização: a linha já existia (ou um pedido concorrente acabou de gravá-la). Consulta
    # separada para ver a linha confirmada pelo outro.
    existente = banco.consultar_um('SELECT estado FROM vinculos WHERE id_seguidor = %s AND id_seguido = %s',
                                   (id_seguidor, id_seguido))
    return existente and existente['estado']


def cancelar(id_seguidor: str, id_seguido: str) -> bool:
    """Apaga o pedido ainda pendente (sem espera para um novo). False se não havia."""
    return banco.executar("DELETE FROM vinculos WHERE id_seguidor = %s AND id_seguido = %s AND estado = 'pendente'",
                          (id_seguidor, id_seguido)) > 0


def pedidos_recebidos(id_seguido: str) -> list[dict[str, Any]]:
    """Os pedidos pendentes para o perfil, de contas ativas, do mais recente ao mais antigo."""
    return banco.consultar(
        f"""
        SELECT i.arroba, i.nome_exibicao, v.pedido_em
        FROM vinculos v JOIN identidades_sociais i ON i.id_usuario = v.id_seguidor {_ATIVA}
        WHERE v.id_seguido = %s AND v.estado = 'pendente'
        ORDER BY v.pedido_em DESC, i.arroba
        """,
        (id_seguido,),
    )


def decidir(id_seguido: str, arroba_seguidor: str, aceitar: bool) -> bool:
    """Aceitar (o acesso começa agora) ou recusar o pedido pendente. Só o destinatário: o `id_seguido`
    é de quem está logado. False se o pedido não está mais pendente."""
    return banco.executar(
        """
        UPDATE vinculos v
        SET estado = CASE WHEN %(aceitar)s THEN 'aceito' ELSE 'recusado' END,
            aceito_em = CASE WHEN %(aceitar)s THEN now() END,
            recusado_em = CASE WHEN %(aceitar)s THEN NULL ELSE now() END
        FROM identidades_sociais i
        WHERE i.id_usuario = v.id_seguidor AND i.arroba = %(arroba)s
          AND v.id_seguido = %(seguido)s AND v.estado = 'pendente'
        """,
        {'aceitar': aceitar, 'arroba': arroba_seguidor, 'seguido': id_seguido},
    ) > 0
