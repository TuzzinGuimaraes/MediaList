"""Identidade social e as leituras do visitante (spec `perfil-social`, ticket 01).

As consultas daqui são do visitante: projeção explícita, sem reaproveitar a leitura do dono
(`itens_lista.listar`), e o filtro de privado no SQL. Conta desativada é como conta sem identidade.
"""
from __future__ import annotations

from typing import Any

import banco
from dominio.seguimento import ACEITO, ESPERA_DA_RECUSA, PENDENTE, RECUSADO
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


def renomear(id_usuario: str, nome_exibicao: str, executor=banco) -> dict[str, Any] | None:
    return executor.consultar_um(
        f'UPDATE identidades_sociais i SET nome_exibicao = %s WHERE i.id_usuario = %s RETURNING {_IDENTIDADE}',
        (nome_exibicao, id_usuario),
    )


def bloqueio_entre(a: str, b: str) -> str:
    """O fragmento SQL "há bloqueio, em qualquer sentido, entre `a` e `b`" (ticket 04). `a` e `b` são
    expressões SQL (coluna ou placeholder), nunca valor do usuário."""
    return f"""EXISTS (SELECT 1 FROM bloqueios b
                       WHERE (b.id_autor = {a} AND b.id_bloqueado = {b})
                          OR (b.id_autor = {b} AND b.id_bloqueado = {a}))"""


def buscar(prefixo: str, id_visitante: str) -> list[dict[str, Any]]:
    """As identidades ativas cujo @ começa por `prefixo` (sem curingas: `starts_with`), sem quem tem
    bloqueio com o visitante."""
    return banco.consultar(
        f"""
        SELECT {_IDENTIDADE} FROM identidades_sociais i {_ATIVA}
        WHERE starts_with(i.arroba, %(prefixo)s) AND NOT {bloqueio_entre('%(a)s', 'i.id_usuario')}
        ORDER BY i.arroba LIMIT {LIMITE_DA_BUSCA}
        """,
        {'prefixo': prefixo, 'a': id_visitante},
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
# Seguimentos (ticket 03): uma linha por par em `seguimentos` (`dominio.seguimento`)
# ============================================

#: Do estado da linha para a relação que o visitante vê. Recusado vira `nenhuma`: a recusa não é anunciada.
RELACAO = {ACEITO: 'seguindo', PENDENTE: 'solicitado'}

#: O marco do aceite (ADR-0016): o seguidor vê a Atividade aberta depois dele.
_MARCO = "nextval('marcos_sociais')"
#: Bloqueio entre os parâmetros `%(a)s` e `%(b)s`.
_BLOQUEIO_AB = bloqueio_entre('%(a)s', '%(b)s')


def acesso(id_visitante: str, id_dono: str, visibilidade: str) -> tuple[str, bool] | None:
    """A regra de acesso ao perfil: (relação do visitante, se vê a Lista atual não privada), ou None
    quando há bloqueio em qualquer sentido (o perfil é como inexistente: sem leitura, busca nem seguir).

    Vê o dono, qualquer um no público e, no privado, só quem tem o pedido aceito.
    """
    linha = banco.consultar_um(
        f"""
        SELECT {_BLOQUEIO_AB} AS bloqueio,
               (SELECT estado FROM seguimentos WHERE id_seguidor = %(a)s AND id_seguido = %(b)s) AS estado
        """,
        {'a': id_visitante, 'b': id_dono},
    )
    if linha['bloqueio']:
        return None
    rel = RELACAO.get(linha['estado'], 'nenhuma')
    return rel, id_visitante == id_dono or visibilidade == 'publico' or rel == 'seguindo'


def _travar_perfis(t, *ids: str, modo: str = 'UPDATE') -> dict[str, str]:
    """Trava as identidades (visibilidade por id). Toda escrita de seguimento passa por aqui: seguir trava a do
    seguido (`SHARE`); fechar, publicar e bloquear, para escrever (`UPDATE`). Nenhum seguir entra no meio
    deles com a visibilidade velha, e os comandos seguintes da transação já veem o que o outro confirmou."""
    linhas = t.consultar('SELECT id_usuario, visibilidade FROM identidades_sociais WHERE id_usuario = ANY(%s::uuid[]) '
                         f'ORDER BY id_usuario FOR {modo}', (list(ids),))
    return {str(linha['id_usuario']): linha['visibilidade'] for linha in linhas}


def seguir(id_seguidor: str, id_seguido: str) -> str | None:
    """Seguir (público, aceito na hora) ou solicitar (privado, pendente). Devolve o estado da linha, ou None
    se há bloqueio entre os dois.

    A visibilidade é a de agora, lida com a identidade travada. O par é a chave: pedidos repetidos ou
    concorrentes caem numa linha só. Uma recusa reaproveita a linha: seguir o público vale na hora; um novo
    pedido ao privado, só depois de `ESPERA_DA_RECUSA` (antes, devolve `recusado`). Seguir de novo depois de
    sair cria a linha com o aceite de agora. Seguir a si mesmo: `banco.Integridade`.
    """
    with banco.transacao() as t:
        visibilidade = _travar_perfis(t, id_seguido, modo='SHARE').get(str(id_seguido))
        bloqueio = t.consultar_um(f'SELECT {_BLOQUEIO_AB} AS b', {'a': id_seguidor, 'b': id_seguido})['b']
        if visibilidade is None or bloqueio:
            return None
        estado = ACEITO if visibilidade == 'publico' else PENDENTE
        linha = t.consultar_um(
            f"""
            INSERT INTO seguimentos AS v (id_seguidor, id_seguido, estado, aceito_em, aceito_marco)
            VALUES (%(seguidor)s, %(seguido)s, %(estado)s, CASE WHEN %(estado)s = '{ACEITO}' THEN now() END,
                    CASE WHEN %(estado)s = '{ACEITO}' THEN {_MARCO} END)
            ON CONFLICT ON CONSTRAINT pk_seguimentos DO UPDATE
                SET estado = EXCLUDED.estado, pedido_em = now(), aceito_em = EXCLUDED.aceito_em,
                    aceito_marco = EXCLUDED.aceito_marco, recusado_em = NULL
                WHERE v.estado = '{RECUSADO}'
                  AND (EXCLUDED.estado = '{ACEITO}' OR v.recusado_em <= now() - {ESPERA_DA_RECUSA})
            RETURNING estado
            """,
            {'seguidor': id_seguidor, 'seguido': id_seguido, 'estado': estado},
        )
        if linha:
            return linha['estado']
        # Conflito sem atualização: a linha já existia (a trava serializa os pedidos do mesmo perfil).
        existente = t.consultar_um('SELECT estado FROM seguimentos WHERE id_seguidor = %s AND id_seguido = %s',
                                   (id_seguidor, id_seguido))
        return existente and existente['estado']


def cancelar(id_seguidor: str, id_seguido: str) -> bool:
    """Apaga o pedido ainda pendente (sem espera para um novo). False se não havia."""
    return banco.executar(f"DELETE FROM seguimentos WHERE id_seguidor = %s AND id_seguido = %s "
                          f"AND estado = '{PENDENTE}'", (id_seguidor, id_seguido)) > 0


def pedidos_recebidos(id_seguido: str) -> list[dict[str, Any]]:
    """Os pedidos pendentes para o perfil, de contas ativas, do mais recente ao mais antigo."""
    return banco.consultar(
        f"""
        SELECT i.arroba, i.nome_exibicao, v.pedido_em
        FROM seguimentos v JOIN identidades_sociais i ON i.id_usuario = v.id_seguidor {_ATIVA}
        WHERE v.id_seguido = %s AND v.estado = '{PENDENTE}'
        ORDER BY v.pedido_em DESC, i.arroba
        """,
        (id_seguido,),
    )


def decidir(id_seguido: str, arroba_seguidor: str, aceitar: bool) -> bool:
    """Aceitar (o acesso começa agora) ou recusar o pedido pendente. Só o destinatário: o `id_seguido`
    é de quem está logado. False se o pedido não está mais pendente."""
    return banco.executar(
        f"""
        UPDATE seguimentos v
        SET estado = CASE WHEN %(aceitar)s THEN '{ACEITO}' ELSE '{RECUSADO}' END,
            aceito_em = CASE WHEN %(aceitar)s THEN now() END,
            aceito_marco = CASE WHEN %(aceitar)s THEN {_MARCO} END,
            recusado_em = CASE WHEN %(aceitar)s THEN NULL ELSE now() END
        FROM identidades_sociais i
        WHERE i.id_usuario = v.id_seguidor AND i.arroba = %(arroba)s
          AND v.id_seguido = %(seguido)s AND v.estado = '{PENDENTE}'
        """,
        {'aceitar': aceitar, 'arroba': arroba_seguidor, 'seguido': id_seguido},
    ) > 0



# ============================================
# Revogação e audiência (ticket 04). A linha apagada não volta: seguir de novo cria o aceite de agora.
# ============================================

def deixar_de_seguir(id_seguidor: str, id_seguido: str) -> bool:
    """O seguidor apaga o seguimento aceito ou o pedido pendente. A recusa fica (a espera de sete dias vale)."""
    return banco.executar("DELETE FROM seguimentos WHERE id_seguidor = %s AND id_seguido = %s "
                          f"AND estado IN ('{ACEITO}', '{PENDENTE}')", (id_seguidor, id_seguido)) > 0


def remover_seguidor(id_seguido: str, arroba_seguidor: str) -> bool:
    """O dono apaga o seguimento aceito de `arroba_seguidor`. False se não é seguidor."""
    return banco.executar(
        f"""
        DELETE FROM seguimentos v USING identidades_sociais i
        WHERE i.id_usuario = v.id_seguidor AND i.arroba = %s AND v.id_seguido = %s AND v.estado = '{ACEITO}'
        """,
        (arroba_seguidor, id_seguido),
    ) > 0


def bloquear(id_autor: str, id_bloqueado: str) -> bool:
    """Numa transação: apaga seguimentos e pedidos nos dois sentidos e cria o bloqueio (repetir não duplica).
    A recusa fica, para a espera de sete dias continuar depois do desbloqueio. False, sem mudar nada, se o
    outro já bloqueou o autor (não se revela o bloqueio). A si mesmo: `banco.Integridade`."""
    with banco.transacao() as t:
        _travar_perfis(t, id_autor, id_bloqueado)
        if t.consultar_um('SELECT 1 FROM bloqueios WHERE id_autor = %s AND id_bloqueado = %s',
                          (id_bloqueado, id_autor)):
            return False
        t.executar(
            f"""
            DELETE FROM seguimentos WHERE estado IN ('{ACEITO}', '{PENDENTE}')
              AND ((id_seguidor = %(a)s AND id_seguido = %(b)s) OR (id_seguidor = %(b)s AND id_seguido = %(a)s))
            """,
            {'a': id_autor, 'b': id_bloqueado},
        )
        t.executar('INSERT INTO bloqueios (id_autor, id_bloqueado) VALUES (%s, %s) ON CONFLICT DO NOTHING',
                   (id_autor, id_bloqueado))
        return True


def desbloquear(id_autor: str, arroba_bloqueado: str) -> bool:
    """Apaga o bloqueio; nada é restaurado. False se não havia."""
    return banco.executar(
        'DELETE FROM bloqueios b USING identidades_sociais i '
        'WHERE i.id_usuario = b.id_bloqueado AND i.arroba = %s AND b.id_autor = %s',
        (arroba_bloqueado, id_autor),
    ) > 0


#: As listas do dono: (tabela, condição do dono, coluna da outra pessoa, ordem).
_LISTAS = {
    'seguidores': ('seguimentos', f"x.id_seguido = %s AND x.estado = '{ACEITO}'", 'x.id_seguidor', 'x.aceito_em'),
    'seguindo': ('seguimentos', f"x.id_seguidor = %s AND x.estado = '{ACEITO}'", 'x.id_seguido', 'x.aceito_em'),
    'bloqueios': ('bloqueios', 'x.id_autor = %s', 'x.id_bloqueado', 'x.criado_em'),
}


def pessoas(id_dono: str, qual: str) -> list[dict[str, Any]]:
    """Seguidores, seguindo ou bloqueados de quem está logado (nome e @), do mais recente ao mais antigo."""
    tabela, condicao, outra, ordem = _LISTAS[qual]
    return banco.consultar(
        f"""
        SELECT i.arroba, i.nome_exibicao FROM {tabela} x
        JOIN identidades_sociais i ON i.id_usuario = {outra} {_ATIVA}
        WHERE {condicao} ORDER BY {ordem} DESC, i.arroba
        """,
        (id_dono,),
    )


def pendentes(id_seguido: str, executor=banco) -> int:
    """Quantos pedidos pendentes viram seguidores se o perfil for publicado agora (a prévia)."""
    return executor.consultar_um(
        f"SELECT count(*) AS n FROM seguimentos WHERE id_seguido = %s AND estado = '{PENDENTE}'", (id_seguido,),
    )['n']


class PendentesMudaram(Exception):
    """Publicar com uma contagem de pendentes que não é mais a de agora: o cliente confirma de novo."""


def editar(id_usuario: str, nome_exibicao: str | None, visibilidade: str | None, manter: list[str],
           pendentes_vistos: int | None) -> dict[str, Any] | None:
    """Audiência (`mudar_visibilidade`) e nome numa transação só: nada muda pela metade. None sem identidade;
    `PendentesMudaram` como em `mudar_visibilidade`."""
    with banco.transacao() as t:
        if visibilidade and not mudar_visibilidade(id_usuario, visibilidade, manter, pendentes_vistos, t):
            return None
        if nome_exibicao:
            return renomear(id_usuario, nome_exibicao, t)
        return t.consultar_um(f'SELECT {_IDENTIDADE} FROM identidades_sociais i WHERE i.id_usuario = %s',
                              (id_usuario,))


def mudar_visibilidade(id_usuario: str, visibilidade: str, manter: list[str], pendentes_vistos: int | None, t):
    """Fechar ou publicar o perfil, na transação `t`, com a identidade travada. Mesma visibilidade: nada muda.

    Fechar apaga todo seguimento aceito de quem não está em `manter` (inclusive quem seguiu depois de o
    diálogo abrir). Publicar exige `pendentes_vistos` igual aos pendentes de agora (senão `PendentesMudaram`)
    e converte os pendentes em aceitos a partir de agora; recusas e bloqueios ficam.
    False se a conta não tem identidade.
    """
    atual = _travar_perfis(t, id_usuario).get(str(id_usuario))
    if atual is None:
        return False
    if atual == visibilidade:
        return True
    if visibilidade == 'privado':
        t.executar(
            f"""
            DELETE FROM seguimentos v WHERE v.id_seguido = %s AND v.estado = '{ACEITO}' AND NOT EXISTS (
                SELECT 1 FROM identidades_sociais i WHERE i.id_usuario = v.id_seguidor AND i.arroba = ANY(%s))
            """,
            (id_usuario, manter),
        )
    else:
        agora = pendentes(id_usuario, t)
        if agora != pendentes_vistos:
            raise PendentesMudaram(agora)
        t.executar(f"UPDATE seguimentos SET estado = '{ACEITO}', aceito_em = now(), aceito_marco = {_MARCO} "
                   f"WHERE id_seguido = %s AND estado = '{PENDENTE}'", (id_usuario,))
    t.executar('UPDATE identidades_sociais SET visibilidade = %s WHERE id_usuario = %s', (visibilidade, id_usuario))
    return True
