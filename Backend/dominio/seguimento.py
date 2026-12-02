"""Seguimento: seguir um perfil social (spec `perfil-social`, ticket 03; glossário em `CONTEXT.md`).

Uma linha por par (seguidor, seguido) em `seguimentos`, num destes estados:

- **pendente**: o Pedido a um perfil Privado, até o dono decidir;
- **aceito**: seguindo. No Público, na hora; no Privado, quando o dono aceita. O aceite tem um marco
  (`aceito_marco`, ADR-0016): o seguidor vê a Atividade aberta depois dele;
- **recusado**: o dono recusou. Por `ESPERA_DA_RECUSA`, não há novo Pedido; seguir um perfil que ficou
  Público não é Pedido e vale na hora.

Cancelar o Pedido, deixar de seguir, remover o seguidor e bloquear apagam a linha.
"""
PENDENTE = 'pendente'
ACEITO = 'aceito'
RECUSADO = 'recusado'

#: Depois de uma recusa, sem novo Pedido por este intervalo (SQL).
ESPERA_DA_RECUSA = "interval '7 days'"
