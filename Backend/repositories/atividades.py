"""
Atividade: gravação e leitura das entradas do histórico próprio (`atividades`).

As regras (o que vira entrada, passagem, agrupamento) estão em `dominio.atividade`; aqui fica o
SQL delas. `registrado_em`/`atualizado_em` usam `clock_timestamp()`, não `now()`: a hora é a da
gravação, depois da trava do Item, então confirmações serializadas do mesmo Item saem em ordem.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

import banco
from repositories.titulos import titulo_exibido

#: Entradas por página de `listar`.
POR_PAGINA = 20

#: Entrada aberta para agrupamento: avanço da mesma obra, até 10 min do primeiro avanço do grupo.
JANELA = "interval '10 minutes'"

#: A passagem atual do Item `%(id_lista)s`: entradas depois da última conclusão dele; com
#: `%(pular)s = 1`, a conclusão de hoje, desfeita, também é da passagem atual.
ULTIMA_CONCLUSAO = """
    SELECT c.registrado_em, c.id_atividade FROM atividades c
    WHERE c.id_lista = %(id_lista)s AND c.tipo = 'conclusao'
    ORDER BY c.registrado_em DESC, c.id_atividade DESC LIMIT 1 OFFSET %(pular)s
"""
PASSAGEM_ATUAL = f"""
    id_lista = %(id_lista)s
    AND (NOT EXISTS ({ULTIMA_CONCLUSAO}) OR (registrado_em, id_atividade) > ({ULTIMA_CONCLUSAO}))
"""


class Atividades:
    """`executor` é uma `banco.Transacao` (a da escrita do Item) ou o módulo `banco`, para leitura."""

    def __init__(self, executor=None):
        self._db = executor or banco

    def bloco(self):
        return self._db.bloco()

    def registrar(self, id_usuario: str, id_lista: str, entrada) -> None:
        """Grava a entrada; um avanço na entrada aberta só atualiza o `para` dela."""
        valores = {'id_usuario': id_usuario, 'id_lista': id_lista, 'tipo': entrada.tipo,
                   'status': entrada.status_consumo, 'de': entrada.de, 'para': entrada.para}
        if entrada.tipo == 'avanco' and self._db.executar(
            f"""
            UPDATE atividades SET progresso_para = %(para)s, status_consumo = %(status)s,
                                  atualizado_em = clock_timestamp()
            WHERE id_atividade = (
                SELECT id_atividade FROM atividades WHERE id_usuario = %(id_usuario)s
                ORDER BY registrado_em DESC, id_atividade DESC LIMIT 1
            ) AND tipo = 'avanco' AND id_lista = %(id_lista)s AND NOT oculta
              AND registrado_em > clock_timestamp() - {JANELA}
            """,
            valores,
        ):
            return
        self._db.executar(
            """
            INSERT INTO atividades (id_usuario, id_lista, tipo, status_consumo, progresso_de, progresso_para)
            VALUES (%(id_usuario)s, %(id_lista)s, %(tipo)s, %(status)s, %(de)s, %(para)s)
            """,
            valores,
        )

    def corrigir(self, id_lista: str, valor: int, *, desfaz_conclusao: bool) -> None:
        """Correção para baixo: a passagem atual desce até `valor`; o que fica sem avanço sai."""
        params = {'id_lista': id_lista, 'valor': valor, 'pular': int(desfaz_conclusao)}
        self._db.executar(
            f"""
            DELETE FROM atividades
            WHERE {PASSAGEM_ATUAL} AND tipo IN ('avanco', 'conclusao') AND progresso_de >= %(valor)s
            """,
            params,
        )
        self._db.executar(
            f"""
            UPDATE atividades SET progresso_para = %(valor)s, atualizado_em = clock_timestamp(),
                                  tipo = CASE WHEN tipo = 'conclusao' THEN 'avanco' ELSE tipo END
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

    def ocultar(self, id_usuario: str, id_atividade: str, oculta: bool) -> bool:
        """Oculta ou reexibe uma entrada do autor; False se ela não é dele ou não existe."""
        return self._db.executar(
            'UPDATE atividades SET oculta = %s WHERE id_atividade = %s AND id_usuario = %s',
            (oculta, id_atividade, id_usuario),
        ) > 0
