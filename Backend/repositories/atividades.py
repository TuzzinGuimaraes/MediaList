"""
Atividade: gravação e leitura das entradas do histórico próprio (`atividades`).

As regras (o que vira entrada, passagem, agrupamento) estão em `dominio.atividade`; aqui fica o
SQL delas. `registrado_em`/`atualizado_em` usam `clock_timestamp()`, não `now()`: a hora é a da
gravação, depois da trava do Item. A hora ordena as páginas e o cursor; a ordem dos fatos (passagem,
agrupamento, janelas de audiência) é o `marco`, da sequência `marcos_sociais` (ADR-0016), que nunca volta.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

import banco
from dominio.atividade import AVANCO, CONCLUSAO, HORAS
from dominio.seguimento import ACEITO
from repositories.social import bloqueio_entre
from repositories.titulos import titulo_exibido

#: Entradas por página de `listar`.
POR_PAGINA = 20

#: Entrada aberta para agrupamento: avanço da mesma obra, até 10 min do primeiro avanço do grupo.
JANELA = "interval '10 minutes'"

#: A passagem atual do Item `%(id_lista)s`: entradas depois da última conclusão dele; com
#: `%(pular)s = 1`, a conclusão de hoje, desfeita, também é da passagem atual.
ULTIMA_CONCLUSAO = f"""
    SELECT c.marco FROM atividades c
    WHERE c.id_lista = %(id_lista)s AND c.tipo = '{CONCLUSAO}'
    ORDER BY c.marco DESC LIMIT 1 OFFSET %(pular)s
"""
PASSAGEM_ATUAL = f"""
    id_lista = %(id_lista)s AND marco > COALESCE(({ULTIMA_CONCLUSAO}), 0)
"""

#: Os carimbos de audiência de uma entrada aberta agora (ticket 05), nunca recalculados para cima:
#: o autor tem identidade e está Público; o Item não está privado. Privar o Item os apaga
#: (`ItensLista.atualizar_campos`): reabrir só vale para o que vier depois.
AUDIENCIA_DE_AGORA = """
    SELECT EXISTS (SELECT 1 FROM identidades_sociais
                   WHERE id_usuario = %(id_usuario)s AND visibilidade = 'publico') AS perfil_publico,
           NOT privado AS item_compartilhavel
    FROM lista_usuarios WHERE id_lista = %(id_lista)s
"""

#: Seguimento aceito do leitor com o autor, de antes da entrada ser aberta (marcos, não relógio).
_DESDE_O_SEGUIMENTO = 'v.aceito_marco IS NOT NULL AND a.marco > v.aceito_marco'

#: Entrada Steam (`horas`, ticket 06) de quem tem consentimento válido hoje (para a conta Steam conectada
#: agora) e registrada desde ele: desligar ou trocar de conta esconde as antigas de quem não é o autor.
STEAM_AUTORIZADA = f"""(a.tipo <> '{HORAS}' OR EXISTS (
    SELECT 1 FROM atividade_steam s
    JOIN integracoes ig ON ig.id_usuario = s.id_usuario AND ig.plataforma = 'steam' AND ig.identificador = s.steamid
    WHERE s.id_usuario = a.id_usuario AND a.marco > s.desde_marco
))"""

#: A regra de audiência de quem lê sem ser o autor, para Perfil e Início. A entrada não está oculta, era
#: compartilhável e o Item continua não privado; o autor tem identidade, conta ativa e nenhum bloqueio com
#: o leitor; entrada Steam, só com `STEAM_AUTORIZADA`; e a janela: no Perfil, o autor hoje Público com a
#: entrada registrada Pública, ou o seguimento anterior a ela; no Início, só o seguimento. Vai no WHERE, antes do
#: LIMIT e do cursor.
_TERCEIRO = f"""
    NOT a.oculta AND a.item_compartilhavel AND NOT lu.privado AND i.id_usuario IS NOT NULL AND u.ativo
    AND {STEAM_AUTORIZADA} AND NOT {bloqueio_entre('%(a)s', 'a.id_usuario')}
"""
_JANELA_DO_PERFIL = f"(i.visibilidade = 'publico' AND a.perfil_publico) OR ({_DESDE_O_SEGUIMENTO})"


class Atividades:
    """`executor` é uma `banco.Transacao` (a da escrita do Item) ou o módulo `banco`, para leitura."""

    def __init__(self, executor=None):
        self._db = executor or banco

    def bloco(self):
        return self._db.bloco()

    def registrar(self, id_usuario: str, id_lista: str, entrada) -> None:
        """Grava a entrada com a audiência de agora; um avanço na entrada aberta com a mesma audiência só
        atualiza o `para` dela. Abre outra se mudou o perfil ou o Item, ou se alguém passou a seguir o autor
        (ou ele consentiu a Atividade Steam) depois do marco dela: nenhum trecho cruza a mudança, e o avanço
        novo cai dentro da janela de quem acabou de chegar.

        Trava o autor até o fim da transação: escritas simultâneas em obras diferentes (ou o +1 e a Steam)
        se enxergam, e o agrupamento nunca estica uma entrada por cima de outra ainda não confirmada."""
        self._db.executar('SELECT pg_advisory_xact_lock(hashtextextended(%s::text, 0))', (id_usuario,))
        valores = {'id_usuario': id_usuario, 'id_lista': id_lista, 'tipo': entrada.tipo,
                   'status': entrada.status_consumo, 'de': entrada.de, 'para': entrada.para,
                   **self._db.consultar_um(AUDIENCIA_DE_AGORA, {'id_usuario': id_usuario, 'id_lista': id_lista})}
        if entrada.tipo == AVANCO and self._db.executar(
            f"""
            UPDATE atividades a SET progresso_para = %(para)s, status_consumo = %(status)s,
                                    atualizado_em = clock_timestamp()
            WHERE id_atividade = (
                SELECT id_atividade FROM atividades WHERE id_usuario = %(id_usuario)s ORDER BY marco DESC LIMIT 1
            ) AND tipo = '{AVANCO}' AND id_lista = %(id_lista)s AND NOT oculta
              AND registrado_em > clock_timestamp() - {JANELA}
              AND perfil_publico = %(perfil_publico)s AND item_compartilhavel = %(item_compartilhavel)s
              AND NOT EXISTS (SELECT 1 FROM seguimentos v WHERE v.id_seguido = a.id_usuario
                              AND v.aceito_marco > a.marco)
              AND NOT EXISTS (SELECT 1 FROM atividade_steam s WHERE s.id_usuario = a.id_usuario
                              AND s.desde_marco > a.marco)
            """,
            valores,
        ):
            return
        self._db.executar(
            """
            INSERT INTO atividades (id_usuario, id_lista, tipo, status_consumo, progresso_de, progresso_para,
                                    perfil_publico, item_compartilhavel)
            VALUES (%(id_usuario)s, %(id_lista)s, %(tipo)s, %(status)s, %(de)s, %(para)s,
                    %(perfil_publico)s, %(item_compartilhavel)s)
            """,
            valores,
        )

    def corrigir(self, id_lista: str, valor: int, *, desfaz_conclusao: bool) -> None:
        """Correção para baixo: a passagem atual desce até `valor`; o que fica sem avanço sai."""
        params = {'id_lista': id_lista, 'valor': valor, 'pular': int(desfaz_conclusao)}
        self._db.executar(
            f"""
            DELETE FROM atividades
            WHERE {PASSAGEM_ATUAL} AND tipo IN ('{AVANCO}', '{CONCLUSAO}') AND progresso_de >= %(valor)s
            """,
            params,
        )
        self._db.executar(
            f"""
            UPDATE atividades SET progresso_para = %(valor)s, atualizado_em = clock_timestamp(),
                                  tipo = CASE WHEN tipo = '{CONCLUSAO}' THEN '{AVANCO}' ELSE tipo END
            WHERE {PASSAGEM_ATUAL} AND progresso_para > %(valor)s
            """,
            params,
        )

    def listar(self, id_usuario: str, depois_de: tuple[datetime, str] | None = None) -> list[dict[str, Any]]:
        """Até `POR_PAGINA + 1` entradas do autor, da mais recente; `depois_de` é o cursor (registro, id)."""
        filtro, params = '', [id_usuario]
        if depois_de:
            filtro = 'AND (a.registrado_em, a.id_atividade) < (%s, %s::uuid)'
            params += list(depois_de)
        return self._db.consultar(
            f"""
            SELECT a.id_atividade, a.tipo, a.status_consumo, a.progresso_de, a.progresso_para, a.oculta,
                   a.registrado_em, a.atualizado_em, a.id_lista, m.id_midia, tm.nome_tipo AS tipo_midia,
                   {titulo_exibido('m')} AS titulo, m.poster_url
            FROM atividades a
            JOIN lista_usuarios lu ON lu.id_lista = a.id_lista
            JOIN midias m ON m.id_midia = lu.id_midia
            JOIN tipo_midia tm ON tm.id_tipo = m.id_tipo
            WHERE a.id_usuario = %s {filtro}
            ORDER BY a.registrado_em DESC, a.id_atividade DESC
            LIMIT {POR_PAGINA + 1}
            """,
            params,
        )

    def autorizadas(self, id_leitor: str, depois_de: tuple[datetime, str] | None = None, *,
                    id_autor: str | None = None) -> list[dict[str, Any]]:
        """Até `POR_PAGINA + 1` entradas que o leitor pode ver, da mais recente, com a projeção de terceiro.

        Com `id_autor`, as do Perfil dele; sem, as do Início (Todos): as do leitor, todas, e as de quem ele
        segue. As do próprio leitor vêm todas, `so_voce` quando ninguém mais as vê.
        """
        if id_autor:
            escopo, janela = 'a.id_usuario = %(autor)s', _JANELA_DO_PERFIL
        else:
            escopo, janela = '(a.id_usuario = %(a)s OR v.id_seguidor IS NOT NULL)', _DESDE_O_SEGUIMENTO
        filtro = 'AND (a.registrado_em, a.id_atividade) < (%(instante)s, %(id)s::uuid)' if depois_de else ''
        instante, id_cursor = depois_de or (None, None)
        return self._db.consultar(
            f"""
            SELECT a.id_atividade, a.tipo, a.status_consumo, a.progresso_de, a.progresso_para,
                   a.registrado_em, a.atualizado_em, m.id_midia, tm.nome_tipo AS tipo_midia,
                   {titulo_exibido('m')} AS titulo,
                   CASE WHEN i.id_usuario IS NOT NULL
                        THEN json_build_object('arroba', i.arroba, 'nome_exibicao', i.nome_exibicao) END AS autor,
                   a.id_usuario = %(a)s AS proprio,
                   a.id_usuario = %(a)s AND (a.oculta OR NOT a.item_compartilhavel OR lu.privado
                                             OR NOT {STEAM_AUTORIZADA}) AS so_voce
            FROM atividades a
            JOIN lista_usuarios lu ON lu.id_lista = a.id_lista
            JOIN midias m ON m.id_midia = lu.id_midia
            JOIN tipo_midia tm ON tm.id_tipo = m.id_tipo
            JOIN usuarios u ON u.id_usuario = a.id_usuario
            LEFT JOIN identidades_sociais i ON i.id_usuario = a.id_usuario
            LEFT JOIN seguimentos v ON v.id_seguidor = %(a)s AND v.id_seguido = a.id_usuario
                                      AND v.estado = '{ACEITO}'
            WHERE {escopo} AND (a.id_usuario = %(a)s OR ({_TERCEIRO} AND ({janela}))) {filtro}
            ORDER BY a.registrado_em DESC, a.id_atividade DESC
            LIMIT {POR_PAGINA + 1}
            """,
            {'a': id_leitor, 'autor': id_autor, 'instante': instante, 'id': id_cursor},
        )

    def ocultar(self, id_usuario: str, id_atividade: str, oculta: bool) -> bool:
        """Oculta ou reexibe uma entrada do autor; False se ela não é dele ou não existe."""
        return self._db.executar(
            'UPDATE atividades SET oculta = %s WHERE id_atividade = %s AND id_usuario = %s',
            (oculta, id_atividade, id_usuario),
        ) > 0
