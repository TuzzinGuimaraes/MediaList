"""Modelos do contrato das rotas do blueprint `social` (spec `perfil-social`, ticket 01).

O visitante só recebe o que está aqui: identidade mínima e, no perfil público, a projeção do Item.
Nunca e-mail, nome de cadastro, notas, comentários, datas, Recontagem, integrações, conquistas ou totais.
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field

from contrato import Id, Instante, TipoDeMidia

Visibilidade = Literal['publico', 'privado']

#: O @ como o banco guarda (`ck_identidades_sociais_arroba`).
PADRAO_ARROBA = r'^[a-z0-9_]{3,20}$'


def normalizar_arroba(valor):
    """Sem espaços nas pontas, sem o `@` da frente e em minúsculas."""
    return valor.strip().removeprefix('@').lower() if isinstance(valor, str) else valor


Arroba = Annotated[str, BeforeValidator(normalizar_arroba), Field(pattern=PADRAO_ARROBA)]
NomeExibicao = Annotated[
    str, BeforeValidator(lambda v: v.strip() if isinstance(v, str) else v), Field(min_length=1, max_length=50),
]


class NovaIdentidade(BaseModel):
    arroba: Arroba = Field(description='Único e estável: 3 a 20 letras minúsculas, dígitos ou `_`')
    nome_exibicao: NomeExibicao
    visibilidade: Visibilidade


class EdicaoIdentidade(BaseModel):
    """Só o nome muda; o @ é estável."""

    nome_exibicao: NomeExibicao


class ConsultaBusca(BaseModel):
    busca: str = Field(min_length=1, max_length=21, description='Começo do @, com ou sem `@`')


class Identidade(BaseModel):
    arroba: str
    nome_exibicao: str
    visibilidade: Visibilidade


class RespostaIdentidade(BaseModel):
    identidade: Identidade | None = Field(description='Nula enquanto a conta não aderiu: privada e fora da busca')


class RespostaBusca(BaseModel):
    usuarios: list[Identidade] = Field(description='Até 10, em ordem do @')


#: A relação de quem visita com o perfil (ticket 03). O recusado aparece como `nenhuma`: a recusa não é anunciada.
Relacao = Literal['nenhuma', 'solicitado', 'seguindo']


class PerfilVisitado(Identidade):
    proprio: bool = Field(description='O @ é de quem está logado: o cliente abre o Perfil próprio')
    relacao: Relacao = Field(description='Do visitante com o perfil; `nenhuma` também depois de uma recusa')


class RespostaRelacao(BaseModel):
    relacao: Relacao


class Pedido(BaseModel):
    """Pedido pendente para seguir o perfil privado de quem está logado."""

    arroba: str
    nome_exibicao: str
    pedido_em: Instante


class RespostaPedidos(BaseModel):
    pedidos: list[Pedido] = Field(
        description='Todos os pendentes, do mais recente ao mais antigo; não são Notificações',
    )


class Decisao(BaseModel):
    decisao: Literal['aceitar', 'recusar']


class ItemVisivel(BaseModel):
    """Item não privado da Lista de um perfil público."""

    id_midia: Id
    titulo: str
    tipo: TipoDeMidia
    capa: str | None
    total: int | None = Field(description='Episódios ou capítulos da Mídia; nulo no jogo')
    status_consumo: str
    progresso_atual: int
    favorito: bool


class RespostaPerfilVisitado(BaseModel):
    perfil: PerfilVisitado
    lista: list[ItemVisivel] | None = Field(
        description='Nula no perfil privado sem aprovação; senão, só os Itens não privados',
    )
